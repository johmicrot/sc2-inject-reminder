#!/usr/bin/env python3
"""
SC2 Queen Inject Reminder (window app)

A small window with an ON/OFF toggle. While ON it plays a sound every time your
Spawn Larva comes off cooldown (default 29s, the LotV duration) so you remember
to inject with the Queen.

  ON / OFF   start or stop the reminder
  "="        global hotkey — toggles on/off from anywhere, even while SC2 has
             focus (Linux: via evdev, needs 'input' group; Windows: Win32 hotkey)
  Sound      choose a built-in tone, a file from the sounds/ folder, or browse
             for your own (Test previews it). Drop .wav files into sounds/ and
             they show up in the dropdown automatically.
  Interval   seconds between beeps (29 = Spawn Larva duration)

Your sound/interval choices are remembered between launches. No external Python
packages: GUI is tkinter; audio is paplay/pw-play/ffplay/aplay on Linux,
winsound on Windows. Built-in tones are generated on first run.
"""

import json
import math
import os
import queue
import struct
import subprocess
import sys
import tempfile
import threading
import time
import wave
import tkinter as tk
from tkinter import ttk, filedialog

DEFAULT_INTERVAL = 29
SAMPLE_RATE = 44100
IS_WINDOWS = sys.platform.startswith("win")
TMP = tempfile.gettempdir()

if getattr(sys, "frozen", False):           # running inside a PyInstaller .exe
    BASE_DIR = sys._MEIPASS                  # bundled data (sounds/) is extracted here
    EXE_DIR = os.path.dirname(sys.executable)
else:
    BASE_DIR = os.path.dirname(os.path.abspath(__file__))
    EXE_DIR = BASE_DIR
# Sound folders scanned for user files. The bundled one ships inside the .exe;
# the one next to the .exe lets people drop in their own .wav files.
SOUND_DIRS = [os.path.join(BASE_DIR, "sounds"), os.path.join(EXE_DIR, "sounds")]

# Built-in sounds, each a list of (frequency_Hz, seconds) segments. freq 0 = silence.
PRESETS = {
    "Double beep":     [(880, 0.10), (0, 0.04), (1320, 0.13)],
    "Single beep":     [(1000, 0.15)],
    "Low buzz":        [(440, 0.28)],
    "Triple tick":     [(1568, 0.05), (0, 0.06), (1568, 0.05), (0, 0.06), (1568, 0.05)],
    "Two-tone chime":  [(660, 0.12), (988, 0.20)],
}
DEFAULT_SOUND = "Double beep"
CUSTOM_LABEL = "Custom file…"


def generate_tone(path, segments):
    """Write a WAV built from (freq, duration) segments, with short attack/release
    envelopes so there are no clicks."""
    frames = bytearray()
    for freq, dur in segments:
        n = int(SAMPLE_RATE * dur)
        for i in range(n):
            if freq == 0:
                sample = 0.0
            else:
                env = min(1.0, i / 220.0, (n - i) / 220.0)
                sample = math.sin(2 * math.pi * freq * i / SAMPLE_RATE) * env * 0.6
            frames += struct.pack("<h", int(sample * 32767))
    with wave.open(path, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(SAMPLE_RATE)
        w.writeframes(bytes(frames))


def preset_path(name):
    """Path to a preset's generated WAV, creating it on first use."""
    slug = "".join(c if c.isalnum() else "_" for c in name.lower())
    path = os.path.join(TMP, f"sc2_inject_{slug}.wav")
    if not os.path.exists(path):
        generate_tone(path, PRESETS[name])
    return path


def config_path():
    """User-writable config file (survives across launches and works in an .exe)."""
    if IS_WINDOWS:
        base = os.environ.get("APPDATA", os.path.expanduser("~"))
    else:
        base = os.environ.get("XDG_CONFIG_HOME", os.path.expanduser("~/.config"))
    return os.path.join(base, "sc2-inject-reminder", "config.json")


def load_config():
    try:
        with open(config_path()) as f:
            return json.load(f)
    except Exception:
        return {}


def save_config(data):
    try:
        os.makedirs(os.path.dirname(config_path()), exist_ok=True)
        with open(config_path(), "w") as f:
            json.dump(data, f, indent=2)
    except Exception:
        pass


LOG = os.path.join(TMP, "sc2_inject_debug.log")  # writable even when run from an .exe


def log(msg):
    """Append a timestamped line to debug.log (best effort)."""
    try:
        with open(LOG, "a") as f:
            f.write(f"{time.strftime('%H:%M:%S')} pid={os.getpid()} {msg}\n")
    except Exception:
        pass


def find_exe(name):
    """Locate an executable by name, robust to a stripped-down PATH (file
    managers often launch with a minimal environment). Returns abs path or None."""
    # common locations even if PATH is empty
    for d in ("/usr/bin", "/bin", "/usr/local/bin", "/opt/homebrew/bin"):
        p = os.path.join(d, name)
        if os.path.exists(p):
            return p
    # then whatever PATH we do have
    for d in os.environ.get("PATH", "").split(os.pathsep):
        p = os.path.join(d, name)
        if d and os.path.exists(p):
            return p
    return None


def pick_player():
    """Return a player command list for Linux/macOS, or None on Windows
    (Windows uses winsound, handled separately in beep())."""
    if IS_WINDOWS:
        return None
    candidates = (("paplay", ["paplay"]),
                  ("pw-play", ["pw-play"]),
                  ("ffplay", ["ffplay", "-nodisp", "-autoexit", "-loglevel", "quiet"]),
                  ("aplay", ["aplay", "-q"]),
                  ("afplay", ["afplay"]))  # afplay = macOS
    for name, cmd in candidates:
        exe = find_exe(name)
        if exe:
            return [exe] + cmd[1:]
    return None


class InjectReminder:
    def __init__(self, root):
        self.root = root
        self.player = pick_player()
        self.cfg = load_config()
        log(f"APP START  player={self.player}  PATH={os.environ.get('PATH')!r}")

        self.player_name = os.path.basename(self.player[0]) if self.player else None
        self.running = False
        self.next_at = 0.0
        self.interval = tk.IntVar(value=self.cfg.get("interval", DEFAULT_INTERVAL))
        self.volume = tk.IntVar(value=self.cfg.get("volume", 80))  # percent
        self.muted = tk.BooleanVar(value=False)
        self.topmost = tk.BooleanVar(value=False)

        # --- sounds: built-in presets + any files in the sounds/ folder ---
        self.sounds = self.discover_sounds()  # name -> path
        self.custom_path = self.cfg.get("custom_path")  # last browsed file, if any
        saved = self.cfg.get("sound")
        if saved == CUSTOM_LABEL and self.custom_path and os.path.exists(self.custom_path):
            choice = CUSTOM_LABEL
            self.sound_path = self.custom_path
        elif saved in self.sounds:
            choice = saved
            self.sound_path = self.sounds[saved]
        else:
            # first run / unknown: prefer a user file named "inject", else default beep
            choice = ("inject" if "inject" in self.sounds
                      else DEFAULT_SOUND if DEFAULT_SOUND in self.sounds
                      else next(iter(self.sounds)))
            self.sound_path = self.sounds[choice]
        self.sound_choice = tk.StringVar(value=choice)

        root.title("SC2 Inject Reminder")
        root.minsize(290, 430)
        root.configure(bg="#1e1e2e")

        pad = {"padx": 12, "pady": 6}

        # --- big ON/OFF toggle ---
        self.toggle = tk.Button(root, text="OFF", width=12, height=2,
                                font=("Sans", 20, "bold"),
                                bg="#8a3030", fg="white", activebackground="#a03838",
                                relief="raised", bd=3, command=self.toggle_running)
        self.toggle.grid(row=0, column=0, columnspan=2, **pad)

        # --- countdown ---
        self.count_lbl = tk.Label(root, text="--", font=("Sans", 32, "bold"),
                                  bg="#1e1e2e", fg="#cdd6f4")
        self.count_lbl.grid(row=1, column=0, columnspan=2, pady=(0, 0))
        tk.Label(root, text="seconds to next inject", font=("Sans", 9),
                 bg="#1e1e2e", fg="#9399b2").grid(row=2, column=0, columnspan=2)

        self.bar = ttk.Progressbar(root, length=240, maximum=1000)
        self.bar.grid(row=3, column=0, columnspan=2, padx=12, pady=8)

        # --- sound picker ---
        srow = tk.Frame(root, bg="#1e1e2e")
        srow.grid(row=4, column=0, columnspan=2, padx=12, pady=4, sticky="ew")
        tk.Label(srow, text="Sound", bg="#1e1e2e", fg="#cdd6f4").pack(side="left")
        self.sound_box = ttk.Combobox(srow, textvariable=self.sound_choice,
                                      state="readonly", width=16,
                                      values=list(self.sounds) + [CUSTOM_LABEL])
        self.sound_box.pack(side="left", padx=6)
        self.sound_box.bind("<<ComboboxSelected>>", self.on_sound_change)
        tk.Button(srow, text="Test", font=("Sans", 9), bg="#45475a", fg="white",
                  activebackground="#585b70", command=self.play_sound).pack(side="left")

        # --- volume ---
        vrow = tk.Frame(root, bg="#1e1e2e")
        vrow.grid(row=5, column=0, columnspan=2, padx=12, pady=2, sticky="ew")
        tk.Label(vrow, text="Volume", bg="#1e1e2e", fg="#cdd6f4").pack(side="left")
        tk.Scale(vrow, from_=0, to=100, orient="horizontal", variable=self.volume,
                 length=170, bg="#1e1e2e", fg="#cdd6f4", troughcolor="#45475a",
                 highlightthickness=0, showvalue=True).pack(side="left", padx=6)

        # --- interval + mute ---
        row = tk.Frame(root, bg="#1e1e2e")
        row.grid(row=6, column=0, columnspan=2, pady=(4, 12))
        tk.Label(row, text="Interval", bg="#1e1e2e", fg="#cdd6f4").pack(side="left")
        tk.Spinbox(row, from_=1, to=120, width=4, textvariable=self.interval,
                   font=("Sans", 11)).pack(side="left", padx=6)
        tk.Label(row, text="s", bg="#1e1e2e", fg="#cdd6f4").pack(side="left")
        tk.Checkbutton(row, text="Mute", variable=self.muted, bg="#1e1e2e",
                       fg="#cdd6f4", selectcolor="#1e1e2e",
                       activebackground="#1e1e2e", activeforeground="#cdd6f4").pack(
                       side="left", padx=(16, 0))
        tk.Checkbutton(row, text="On top", variable=self.topmost,
                       command=self.apply_topmost, bg="#1e1e2e",
                       fg="#cdd6f4", selectcolor="#1e1e2e",
                       activebackground="#1e1e2e", activeforeground="#cdd6f4").pack(
                       side="left", padx=(12, 0))

        # --- audio status line ---
        if self.player:
            audio_txt = f"Audio: {os.path.basename(self.player[0])}"
            audio_fg = "#a6e3a1"
        else:
            audio_txt = "Audio: NONE FOUND (no sound)"
            audio_fg = "#f38ba8"
        tk.Label(root, text=audio_txt, font=("Sans", 8), bg="#1e1e2e",
                 fg=audio_fg).grid(row=7, column=0, columnspan=2, pady=(0, 2))

        # --- global hotkey: press "=" anywhere (even in-game) to toggle ---
        self.hotkey_queue = queue.Queue()
        self.hotkey_lbl = tk.Label(root, text="Hotkey “=”: starting…", font=("Sans", 8),
                                   bg="#1e1e2e", fg="#9399b2")
        self.hotkey_lbl.grid(row=8, column=0, columnspan=2, pady=(0, 8))
        self.start_hotkey_listener()

        self.tick()

    def discover_sounds(self):
        """Built-in presets first, then any audio files in the sounds/ folder(s)."""
        sounds = {name: preset_path(name) for name in PRESETS}
        exts = (".wav",) if IS_WINDOWS else (".wav", ".flac", ".ogg", ".mp3")
        seen = set()
        for d in SOUND_DIRS:
            if d in seen or not os.path.isdir(d):
                continue
            seen.add(d)
            for fn in sorted(os.listdir(d)):
                if fn.lower().endswith(exts):
                    sounds[os.path.splitext(fn)[0]] = os.path.join(d, fn)
        return sounds

    def volume_args(self):
        """Volume flags for the chosen player (vol 0..100). aplay/winsound have no
        per-sound volume, so the slider has no effect there."""
        vol = max(0, min(100, self.volume.get()))
        n = self.player_name
        if n == "paplay":
            return [f"--volume={int(vol / 100 * 65536)}"]      # 65536 = 100%
        if n == "pw-play":
            return [f"--volume={vol / 100:.3f}"]               # 0.0 .. 1.0
        if n == "ffplay":
            return ["-volume", str(vol)]                        # 0 .. 100
        if n == "afplay":
            return ["-v", f"{vol / 100:.3f}"]                   # macOS, 0.0 .. 1.0
        return []

    def play_sound(self):
        """Play the currently selected sound (used for the beep and the Test button)."""
        path = self.sound_path
        if not path or not os.path.exists(path):
            return
        try:
            if IS_WINDOWS:
                import winsound
                winsound.PlaySound(path, winsound.SND_FILENAME | winsound.SND_ASYNC)
            elif self.player:
                subprocess.Popen(self.player + self.volume_args() + [path],
                                 stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except Exception:
            pass

    def beep(self):
        if not self.muted.get():
            self.play_sound()

    def on_sound_change(self, _event=None):
        choice = self.sound_choice.get()
        if choice == CUSTOM_LABEL:
            filetypes = [("WAV audio", "*.wav")] if IS_WINDOWS else \
                        [("Audio", "*.wav *.flac *.ogg *.mp3"), ("All files", "*")]
            path = filedialog.askopenfilename(title="Choose a sound", filetypes=filetypes)
            if path:
                self.custom_path = path
                self.sound_path = path
            else:  # cancelled — revert to whatever was active
                self.sound_choice.set(self._active_name())
                return
        else:
            self.sound_path = self.sounds[choice]
        self.play_sound()  # preview the new choice
        self.save_settings()

    def _active_name(self):
        """The dropdown label matching the currently active sound."""
        for name, p in self.sounds.items():
            if p == self.sound_path:
                return name
        return CUSTOM_LABEL

    def get_interval(self):
        """Interval in seconds, tolerant of a blank/invalid spinbox."""
        try:
            return max(1, int(self.interval.get()))
        except (tk.TclError, ValueError):
            return DEFAULT_INTERVAL

    def save_settings(self):
        save_config({"sound": self.sound_choice.get(),
                     "custom_path": self.custom_path,
                     "interval": self.get_interval(),
                     "volume": self.volume.get()})

    def toggle_running(self):
        self.running = not self.running
        log(f"TOGGLE -> {'ON' if self.running else 'OFF'}")
        if self.running:
            self.next_at = time.monotonic() + self.get_interval()
            self.toggle.config(text="ON", bg="#3a8a3a", activebackground="#45a045")
            self.beep()  # instant feedback that it started and audio works
        else:
            self.toggle.config(text="OFF", bg="#8a3030", activebackground="#a03838")
            self.count_lbl.config(text="--")
            self.bar["value"] = 0

    def apply_topmost(self):
        self.root.attributes("-topmost", self.topmost.get())

    # ------------------------------------------------------------------ #
    #  Global "=" hotkey: works even while SC2 has keyboard focus.        #
    #  A background thread watches the key and drops a token on a queue;  #
    #  tick() drains it on the main thread (Tk isn't thread-safe).        #
    # ------------------------------------------------------------------ #
    def start_hotkey_listener(self):
        target = self._hotkey_loop_windows if IS_WINDOWS else self._hotkey_loop_linux
        threading.Thread(target=target, daemon=True).start()

    def _set_hotkey_status(self, text, color):
        self.hotkey_queue.put(("status", text, color))

    def _hotkey_loop_linux(self):
        """Read the '=' key straight from the input devices via evdev. Needs read
        access to /dev/input (i.e. membership in the 'input' group)."""
        try:
            import evdev
            from evdev import ecodes
            import selectors
        except Exception:
            self._set_hotkey_status("Hotkey “=”: evdev unavailable", "#f38ba8")
            return
        devices = []
        for path in evdev.list_devices():
            try:
                d = evdev.InputDevice(path)
            except Exception:
                continue  # no permission for this device — skip it
            caps = d.capabilities()
            if ecodes.EV_KEY in caps and ecodes.KEY_EQUAL in caps[ecodes.EV_KEY]:
                devices.append(d)
        if not devices:
            self._set_hotkey_status("Hotkey “=”: no access (add user to 'input' group)",
                                    "#f38ba8")
            log("hotkey: no readable keyboard devices (input group + re-login needed)")
            return
        self._set_hotkey_status("Hotkey “=”: active (toggles anywhere)", "#a6e3a1")
        log(f"hotkey: listening on {[d.path for d in devices]}")
        sel = selectors.DefaultSelector()
        for d in devices:
            sel.register(d, selectors.EVENT_READ)
        while True:
            for key, _ in sel.select():
                try:
                    for ev in key.fileobj.read():
                        # value 1 = key down (ignore key-up=0 and auto-repeat=2)
                        if (ev.type == ecodes.EV_KEY and ev.code == ecodes.KEY_EQUAL
                                and ev.value == 1):
                            self.hotkey_queue.put(("toggle",))
                except OSError:
                    try:
                        sel.unregister(key.fileobj)
                    except Exception:
                        pass

    def _hotkey_loop_windows(self):
        """Register '=' as a Win32 global hotkey (Windows 10/11)."""
        try:
            import ctypes
            from ctypes import wintypes
            user32 = ctypes.windll.user32
            MOD_NOREPEAT, VK_OEM_PLUS, WM_HOTKEY = 0x4000, 0xBB, 0x0312
            if not user32.RegisterHotKey(None, 1, MOD_NOREPEAT, VK_OEM_PLUS):
                self._set_hotkey_status("Hotkey “=”: already in use by another app",
                                        "#f38ba8")
                return
            self._set_hotkey_status("Hotkey “=”: active (toggles anywhere)", "#a6e3a1")
            msg = wintypes.MSG()
            while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) != 0:
                if msg.message == WM_HOTKEY:
                    self.hotkey_queue.put(("toggle",))
        except Exception as e:
            self._set_hotkey_status("Hotkey “=”: unavailable", "#f38ba8")
            log(f"hotkey(win): {e}")

    def _drain_hotkey_queue(self):
        try:
            while True:
                item = self.hotkey_queue.get_nowait()
                if item[0] == "toggle":
                    self.toggle_running()
                elif item[0] == "status":
                    self.hotkey_lbl.config(text=item[1], fg=item[2])
        except queue.Empty:
            pass

    def tick(self):
        self._drain_hotkey_queue()
        if self.running:
            now = time.monotonic()
            interval = self.get_interval()
            if now >= self.next_at:
                self.beep()
                self.next_at = now + interval
                now = time.monotonic()
            remaining = max(0.0, self.next_at - now)
            self.count_lbl.config(text=f"{remaining:.0f}")
            self.bar["value"] = 1000 * (1 - remaining / interval)
            # color warning in the last 4 seconds
            self.count_lbl.config(fg="#f38ba8" if remaining <= 4 else "#cdd6f4")
        self.root.after(50, self.tick)


if __name__ == "__main__":
    root = tk.Tk()
    app = InjectReminder(root)

    def on_close():
        app.save_settings()
        root.destroy()

    root.protocol("WM_DELETE_WINDOW", on_close)
    root.mainloop()
