# SC2 Queen Inject Reminder

A small always-on-top window that beeps every time your **Spawn Larva** comes off
cooldown (default **29 s**, the LotV duration) so you remember to inject with the Queen.

## Run it (Linux)

```bash
python3 ~/sc2-inject-reminder/inject_reminder_gui.py
```

Or double-click **`SC2 Inject Reminder.desktop`** in your file manager. To get it in
your app launcher, copy it to `~/.local/share/applications/`.

## Using it

- **ON / OFF** — start or stop the reminder. Click ON when your game starts; it
  beeps once immediately so you know it's working.
- **Sound** — pick a built-in tone, one of your own files, or **Custom file…** to
  browse. **Test** previews the current choice. Your pick is remembered next launch.
- **Interval** — seconds between beeps. 29 = Spawn Larva duration. Lower it a couple
  seconds (e.g. 27) if you want a head start to react.
- **Mute** — keep the visual countdown but silence the beep.
- **On top** — float the window over other windows.

### Adding your own sounds

Drop `.wav` files into the **`sounds/`** folder next to the app — they appear in
the Sound dropdown by filename automatically. (On Linux `.flac`/`.ogg`/`.mp3` also
work; for the Windows `.exe`, use `.wav` since Windows only plays WAV.) Your
`inject.wav` is already there as the default.

The window stays on top. SC2 in fullscreen will cover it, so run SC2 in
**Windowed Fullscreen** (Options → Graphics) if you want to glance at the countdown;
otherwise just listen for the beep.

## No dependencies

Pure standard library: tkinter for the window, the OS audio player for sound
(`paplay`/`pw-play`/`ffplay`/`aplay` on Linux, `winsound` on Windows). The beep WAV
is generated on first run.

## Windows (.exe) for a friend

The app is cross-platform (on Windows it uses `winsound`). A standalone
double-click `.exe` is **built automatically by GitHub Actions** on a Windows
runner — no Windows machine of your own needed.

**To get the .exe:**

- **Easiest — tag a release.** From this repo: `git tag v1.0 && git push --tags`.
  The workflow builds the `.exe` and attaches it to a GitHub **Release**. Your
  friend downloads `SC2 Inject Reminder.exe` from the repo's *Releases* page,
  double-clicks it — no Python needed. The sounds and icon are bundled in.
- **Any commit.** Every push also uploads the `.exe` as a build **Artifact** under
  the repo's *Actions* tab (open the latest run → *Artifacts*).

Your friend can drop extra `.wav` files into a `sounds\` folder next to the `.exe`
to add their own sounds, or use **Custom file…** in the app.

### Building it locally on Windows (optional)

```
pip install pyinstaller
pyinstaller --onefile --windowed --name "SC2 Inject Reminder" --icon icon.ico --add-data "sounds;sounds" inject_reminder_gui.py
```
The `.exe` lands in `dist\`.
