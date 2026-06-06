# SC2 Queen Inject Reminder

A small window that plays a sound every time your **Spawn Larva** comes off cooldown
(default **29 s**, the Legacy of the Void duration) so you remember to inject with the
Queen. Click **ON**, and it beeps on a steady rhythm until you turn it **OFF**.

## Run it on Windows

Download the latest **`SC2 Inject Reminder.exe`** from the
[Releases page](https://github.com/johmicrot/sc2-inject-reminder/releases) and
double-click it. Nothing to install — Python, the sounds, and the icon are all
bundled in.

> The first launch may show a SmartScreen warning because the app isn't code-signed.
> Click **More info → Run anyway**.

## Run it on Linux

Requires Python 3 (with tkinter) and any one of `paplay`, `pw-play`, `ffplay`, or
`aplay` for audio — all standard on most desktops.

```bash
python3 inject_reminder_gui.py
```

For a clickable launcher, install the desktop entry:

```bash
cp "SC2 Inject Reminder.desktop" ~/.local/share/applications/
```

Then start it from your application menu.

## Controls

- **ON / OFF** — start or stop the reminder. It beeps once immediately on ON so you
  know it's working.
- **`=` hotkey** — toggles on/off from anywhere, even while SC2 has keyboard focus,
  so you don't have to alt-tab. The status line at the bottom shows whether it's
  active. (`=` still reaches the game too, so pick a key SC2 doesn't use — `=` is
  unbound by default.)
- **Sound** — pick a built-in tone or one of the bundled clips, or choose
  **Custom file…** to browse for your own. **Test** previews the current choice.
- **Volume** — playback volume for the beep.
- **Interval** — seconds between beeps. 29 = Spawn Larva duration; lower it a couple
  seconds if you want a head start to react.
- **Mute** — keep the visual countdown but silence the sound.
- **On top** — float the window above other windows.

Your sound, volume, and interval are saved between launches. SC2 in true fullscreen
covers the window, so use **Windowed Fullscreen** (Options → Graphics) if you want to
see the countdown — otherwise just listen for the beep.

### Enabling the `=` hotkey on Linux

Reading the keyboard while the game is focused needs access to the input devices.
On **Windows** this works out of the box. On **Linux**, add yourself to the `input`
group once, then log out and back in:

```bash
sudo usermod -aG input "$USER"
```

Without this the app runs fine — the bottom status line just shows the hotkey as
inactive and you toggle from the window instead.

## Adding your own sounds

Drop audio files into the **`sounds/`** folder next to the app and they show up in the
Sound dropdown by filename. Use `.wav` for cross-platform compatibility (Windows only
plays WAV); on Linux `.flac`, `.ogg`, and `.mp3` also work.

## Building the Windows .exe

Every push to `main` builds the `.exe` automatically via GitHub Actions (see
`.github/workflows/build-windows.yml`); it's uploaded as a build **Artifact** under the
*Actions* tab. Pushing a version tag also publishes it to **Releases**:

```bash
git tag v1.1 && git push origin v1.1
```

To build locally on a Windows machine instead:

```bat
pip install pyinstaller
pyinstaller --onefile --windowed --name "SC2 Inject Reminder" --icon icon.ico --add-data "sounds;sounds" inject_reminder_gui.py
```

The `.exe` lands in `dist\`.
