# PocketMic Receiver (Windows, Linux, macOS)

Plays your Android phone's microphone into a virtual audio device (**VB-Audio Virtual Cable** on
Windows, **PipeWire / PulseAudio** on Linux, or **BlackHole** on macOS), so any app can use your
phone as a microphone over Wi-Fi or USB. Phone and PC find each other automatically and reconnect on
their own; no Windows Firewall rule is needed (the PC always sends first, see `../PROTOCOL.md`).

## One-time setup

- **Windows:**
  1. Install [VB-Audio Virtual Cable](https://vb-audio.com/Cable/) (free) and reboot if asked.
     *(Tip: Windows may switch your default speakers/headphones to **CABLE Input** after installing VB-Cable — switch your default Output back to your speakers/headphones in Windows Sound settings if PC audio goes silent.)*
  2. In Discord / Zoom / OBS / Windows Sound settings, choose **CABLE Output (VB-Audio Virtual Cable)** as the microphone.
- **Linux:**
  1. Install PortAudio headers if running from source (`sudo apt install portaudio19-dev` on Debian/Ubuntu).
  2. Start PocketMic and click **Create Virtual Mic** (creates a PipeWire/PulseAudio sink + `PocketMic Microphone` source via `pactl`).
- **macOS:**
  1. Install [BlackHole 2ch](https://existential.audio/blackhole/) and `brew install portaudio`.
  2. In Discord / Zoom / OBS / macOS Sound settings, choose **BlackHole 2ch** as the microphone.

## Run

- **From source:**
  Needs Python 3.10–3.13. Install dependencies with `pip install -r requirements.txt` (or
  `pip install -r requirements-dev.txt` for tests and building the Windows `.exe`).
  Then run `python -m pocketmic` (or double-click `PocketMic.pyw` / `run_pocketmic.bat` on Windows).
- **Windows prebuilt:** install with `PocketMicReceiver-vX.Y.Z-windows-setup.exe`, or run
  `dist\PocketMicReceiver\PocketMicReceiver.exe`.

Turn PocketMic on in the phone app; the receiver connects within a second or two. Closing the window
keeps the mic running in the system tray (click the tray icon to open the window again; right-click
for Mute / Disconnect / Quit).

### Features

- **Latency:** **Low** 40 ms, **Normal** 70 ms (default), **High** 150 ms.
- **Voice processing (WebRTC APM, off by default):** optional Noise Suppression (`Low 6 dB` to
  `Very High 21 dB`), `80 Hz` Rumble / High-Pass Filter, and Auto Gain Control (`pywebrtc-audio`).
- **USB mode:** USB tethering auto-discovers automatically; click **Connect USB** (or pass `--usb`)
  to connect over ADB (`adb forward`) with sub-millisecond latency.
- **Global mute hotkey (Windows, optional):** off by default; uses native `RegisterHotKey` (no
  keyboard hooks).
- **Copy Diagnostics:** copies version, audio/network state, stats, and recent redacted log lines to
  the clipboard for bug reports.

### Command line (`python -m pocketmic --help`)

| Option | Description |
|---|---|
| `--nogui` | console mode, one status line per second |
| `--list-devices` | list output devices and exit |
| `--device NAME` | output device (substring; `null` discards audio) |
| `--phone-ip IP` | connect to this phone directly (when discovery is blocked) |
| `--usb` | connect to a USB-attached Android phone via ADB |
| `--port N` | phone port (default 50505) |
| `--latency low\|normal\|high` | jitter buffer target |
| `--noise-suppression LEVEL` | `off`, `low`, `moderate`, `high`, `very_high` |
| `--high-pass` | enable WebRTC 80 Hz high-pass rumble filter |
| `--auto-gain` | enable WebRTC automatic gain control |
| `--minimized` | start hidden in the system tray |
| `--stats-file PATH` | write JSON status every second |
| `--duration S` | quit after S seconds (sends BYE) |

Settings and logs (`pocketmic.log`) live in:
- Windows: `%APPDATA%\PocketMic\`
- macOS: `~/Library/Application Support/PocketMic/`
- Linux: `~/.config/pocketmic/` (or `$XDG_CONFIG_HOME/pocketmic/`)
(Override with `POCKETMIC_SETTINGS`.)

## Build the Windows `.exe`, Installer & winget Manifests

```powershell
# 1. PyInstaller bundle -> pc\dist\PocketMicReceiver\
.\build_exe.bat

# 2. Inno Setup installer -> release\PocketMicReceiver-vX.Y.Z-windows-setup.exe
iscc /DAppVersion=1.1.0 .\installer\PocketMicReceiver.iss

# 3. Generate winget 1.6 manifests with SHA-256
.\installer\generate_winget.ps1 -Version 1.1.0 -InstallerPath ..\release\PocketMicReceiver-v1.1.0-windows-setup.exe
```

## Tests

```bash
python -m pytest -q tests       # uses only 127.0.0.1 and a null audio output (set QT_QPA_PLATFORM=offscreen if headless)
python tools/e2e_cable_test.py  # Windows real devices: 5 s of a quiet 1 kHz tone through VB-Cable
python tools/fake_phone.py      # simulated phone for trying the receiver without an Android device
```
