<div align="center">
  <img src="docs/icon.png" alt="PocketMic icon" width="96" height="96">
  <h1>PocketMic</h1>
  <p><strong>Use your Android phone as a wireless or USB microphone for your PC.</strong><br>Free, open-source, LAN/USB-only — no account, no ads, no firewall setup.</p>

  <p>
    <a href="https://github.com/CosmicElectron/PocketMic/releases/latest"><img src="https://img.shields.io/github/v/release/CosmicElectron/PocketMic?sort=semver" alt="Latest release"></a>
    <a href="https://github.com/CosmicElectron/PocketMic/actions/workflows/ci.yml"><img src="https://github.com/CosmicElectron/PocketMic/actions/workflows/ci.yml/badge.svg" alt="CI"></a>
    <a href="LICENSE"><img src="https://img.shields.io/github/license/CosmicElectron/PocketMic" alt="License: MIT"></a>
    <a href="https://github.com/CosmicElectron/PocketMic/releases"><img src="https://img.shields.io/github/downloads/CosmicElectron/PocketMic/total" alt="Downloads"></a>
    <img src="https://img.shields.io/badge/Android-8.0%2B-3DDC84?logo=android&logoColor=white" alt="Android 8.0+">
    <img src="https://img.shields.io/badge/Desktop-Windows%20%7C%20Linux%20%7C%20macOS-00796B" alt="Windows, Linux, macOS">
  </p>

  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/screenshot-dark.png">
    <source media="(prefers-color-scheme: light)" srcset="docs/screenshot-light.png">
    <img src="docs/screenshot-dark.png" alt="PocketMic Receiver desktop app" width="560">
  </picture>
</div>

## Highlights

- **Automatic Wi-Fi & USB connection:** finds your phone on Wi-Fi or USB tethering automatically and reconnects after hiccups, restarts, or PC sleep. Also supports one-click **Direct USB (ADB)** streaming when Wi-Fi is restricted.
- **Works with the screen off:** holds wake and low-latency Wi-Fi locks inside an Android microphone foreground service, with an in-app battery optimisation shortcut for aggressive OEM savers.
- **Low latency & clean audio:** ~70 ms by default (**Low** 40 ms, **Normal** 70 ms, **High** 150 ms) with adaptive jitter buffering, Kaiser-sinc clock-drift tracking, and optional **WebRTC noise suppression, 80 Hz rumble filter, and auto gain** (off by default).
- **No Windows Firewall setup:** the PC always initiates outbound UDP flows to the phone, so Windows Firewall never needs an inbound allow rule — even on Public networks.
- **Cross-platform desktop UI:** modern dark/light Qt desktop app with native system tray on **Windows 10/11**, **Linux** (with one-click PipeWire/PulseAudio virtual mic setup), and **macOS** (with BlackHole), plus optional Windows global mute hotkeys and one-click **Copy Diagnostics**.
- **Private & offline:** MIT-licensed, zero accounts, zero ads, zero telemetry.

## What You Need

- An Android phone running **Android 8.0 (API 26)** or newer.
- A **Windows 10/11**, **Linux**, or **macOS** computer on the same local network (or connected via USB).
- A virtual audio cable on your PC:
  - **Windows:** [VB-Audio Virtual Cable](https://vb-audio.com/Cable/) (free)
  - **Linux:** Built in! PipeWire / PulseAudio (PocketMic can create the virtual mic in one click)
  - **macOS:** [BlackHole 2ch](https://existential.audio/blackhole/) (free, open-source)

## Setup

### 1. On Your Computer

#### Windows
1. Install **[VB-Audio Virtual Cable](https://vb-audio.com/Cable/)** and reboot if prompted.
   > [!TIP]
   > **PC speakers went silent after installing VB-Cable?** Windows often switches your default output device to *CABLE Input* right after installation. Open **Settings → System → Sound** and switch your **Output** device back to your speakers or headphones.
2. From the [latest release](https://github.com/CosmicElectron/PocketMic/releases/latest), either:
   - Run **`PocketMicReceiver-vX.Y.Z-windows-setup.exe`** (recommended per-user installer — no admin needed), **or**
   - Download **`PocketMicReceiver-vX.Y.Z-windows.zip`** (portable), **unzip the entire folder** somewhere permanent, and run `PocketMicReceiver.exe` (keep all files in that folder together).
   > [!NOTE]
   > **Windows SmartScreen:** Because the Windows binaries are not signed with a paid code-signing certificate, Windows may show *"Windows protected your PC"* on first launch. Click **More info → Run anyway**, verify the SHA-256 digest on the [Releases](https://github.com/CosmicElectron/PocketMic/releases/latest) page, or [run directly from source](pc/README.md#run).
3. In Discord, Zoom, OBS, or Windows Sound settings, choose **CABLE Output (VB-Audio Virtual Cable)** as your microphone.

#### Linux
1. From the [latest release](https://github.com/CosmicElectron/PocketMic/releases/latest), download **`PocketMicReceiver-vX.Y.Z-linux-x86_64.tar.gz`**, extract it, and run `./PocketMicReceiver/PocketMicReceiver` (or [run from source](pc/README.md#run) on ARM/other distros).
2. Click **Create Virtual Mic** inside the app (uses `pactl` on PipeWire / PulseAudio), then pick **PocketMic Microphone** in Discord, OBS, or Zoom.

#### macOS
1. Install **[BlackHole 2ch](https://existential.audio/blackhole/)** (free virtual audio driver).
2. From the [latest release](https://github.com/CosmicElectron/PocketMic/releases/latest), download **`PocketMicReceiver-vX.Y.Z-macos-arm64.zip`** (Apple Silicon), unzip, and drag **`PocketMicReceiver.app`** to Applications (Intel Macs can [run from source](pc/README.md#run)).
   > [!NOTE]
   > **macOS Gatekeeper:** Because the `.app` is not Apple-notarized, macOS may block it on first open. Right-click `PocketMicReceiver.app` → **Open** (or run `xattr -cr /Applications/PocketMicReceiver.app`).
3. In Discord, Zoom, OBS, or macOS Sound settings, choose **BlackHole 2ch** as your microphone.

### 2. On Your Android Phone

- **With [Obtainium](https://github.com/ImranR98/Obtainium) (recommended — automatic updates):**
  Tap **Add App**, paste `https://github.com/CosmicElectron/PocketMic`, tap **Add**, then **Install**.
- **Manual APK install:**
  Download `PocketMic-vX.Y.Z.apk` from the [latest release](https://github.com/CosmicElectron/PocketMic/releases/latest) on your phone, open it, and allow installing from your browser when Android asks.

Open PocketMic, tap **Start**, and allow **Microphone** and **Notifications**. Within a second or two the desktop app shows **Connected to** your phone.

Official release APKs are signed with this certificate (SHA-256), verifiable with [AppVerifier](https://github.com/soupslurpr/AppVerifier):

```text
F8:0D:D6:C0:AF:32:11:87:41:D3:0D:FC:47:FC:88:63:AB:68:65:0B:21:EE:DB:0F:47:0A:46:E3:AF:7C:7B:F3
```

## Everyday Use

- **Phone:** Tap **Start** in the app to turn the mic on and **Stop** to turn it off. While running, **Mute/Unmute** and **Stop** are also in the notification shade. You can pick which microphone input to use (built-in, wired headset, or USB-C mic), tap **Copy** to copy your IP:port, and use the in-app **Battery settings** card if Android restricts background running. *(Android 14+ requires starting microphone capture from the app itself.)*
- **USB Mode:** Two options:
  1. **USB Tethering** (easiest, no USB debugging needed) — plug in via USB, toggle *USB tethering* on the phone, and PocketMic auto-discovers over USB.
  2. **Direct USB (ADB)** — enable *USB debugging* on the phone, tap **Start** in PocketMic, and click **Connect USB** in the desktop app.
- **Desktop:** Lives in the system tray (**green** = connected, **grey** = searching, **red** = muted). Closing the window hides it to the tray; click the tray icon to reopen, or right-click to **Mute**, **Disconnect**, or **Quit**. On Windows you can also set an optional **Global mute hotkey** (off by default).
- **Voice Processing:** Optional **WebRTC Noise Suppression** (`Low` to `Very High`), **Rumble filter (80 Hz)**, and **Auto gain** run locally on your PC at <1% CPU — off by default so raw voice stays untouched unless you turn them on.

## Troubleshooting

- **My PC speakers/headphones went silent after installing VB-Cable.**
  Open **Windows Settings → System → Sound** and switch the default **Output** device back from *CABLE Input* to your speakers or headphones.
- **The PC never finds the phone.**
  Check that PocketMic is started on the phone and both devices are on the same router/subnet. Guest Wi-Fi networks, "AP/client isolation", and some VPNs block discovery. Enter the `IP` or `IP:port` shown in the phone app into **Phone IP** and click **Connect IP**, or switch to **USB mode**.
- **Crackles, dropouts, or robotic sound.**
  Switch **Latency** to **High (150 ms)** in the desktop app, or use USB. If streaming stops after the phone screen turns off, tap **Battery settings** in the phone app and set PocketMic to *Unrestricted* (see [dontkillmyapp.com](https://dontkillmyapp.com/)).
- **Apps hear nothing.**
  Confirm your app's microphone is **CABLE Output** (Windows), **PocketMic Microphone** (Linux), or **BlackHole 2ch** (macOS), and that **Mute** is off on both sides. If the desktop level meter moves, audio is reaching the virtual cable.
- **Windows SmartScreen or antivirus warning.**
  The Windows installer and `.exe` are unsigned PyInstaller bundles. You can verify the SHA-256 digest on GitHub or run directly from source ([`pc/README.md`](pc/README.md)).

Still stuck? Click **Copy Diagnostics** in the desktop app and share it in [GitHub Discussions](https://github.com/CosmicElectron/PocketMic/discussions) or a [bug report](https://github.com/CosmicElectron/PocketMic/issues/new/choose).

## Privacy & Security

- **100% local:** Neither app connects to the internet, phones home, or collects telemetry.
- **Unencrypted LAN audio (Protocol v1):** Wi-Fi UDP packets carry unencrypted PCM audio. Use PocketMic on trusted home/private networks (or over USB), not untrusted public Wi-Fi. See [`SECURITY.md`](SECURITY.md) for the full threat model and vulnerability reporting instructions.

<details>
<summary><strong>Android permissions explained</strong></summary>

| Permission | Why PocketMic needs it |
|---|---|
| `RECORD_AUDIO` | Captures your phone's microphone while you have PocketMic started. |
| `INTERNET` | Opens the local UDP/loopback sockets on your Wi-Fi or USB link (never connects to external servers). |
| `ACCESS_NETWORK_STATE` | Detects Wi-Fi and USB tethering availability and network changes. |
| `CHANGE_NETWORK_STATE` | Binds the socket to Wi-Fi even if mobile data or a VPN is Android's default route. |
| `ACCESS_WIFI_STATE` | Reads Wi-Fi status and displays the phone's local IPv4 address. |
| `CHANGE_WIFI_MULTICAST_STATE` | Acquires a multicast lock so local broadcast discovery works with the screen off. |
| `WAKE_LOCK` | Keeps audio capture and streaming alive while the screen is off. |
| `FOREGROUND_SERVICE` / `FOREGROUND_SERVICE_MICROPHONE` | Runs microphone streaming in a visible foreground service while active. |
| `POST_NOTIFICATIONS` | Optional (Android 13+); shows the active notification with **Mute** and **Stop** controls. |

</details>

## How It Works

While started, the Android app runs a UDP server (default port `50505`) plus a loopback-only framed TCP listener (`127.0.0.1:50505`) for ADB USB tunnels. The desktop receiver discovers it via local broadcast (or connects via IP/USB), establishes a session, and receives 48 kHz mono 16-bit PCM in 10 ms (480-sample) packets. An adaptive jitter buffer absorbs Wi-Fi bursts, optional WebRTC APM cleans background noise/rumble, and a Kaiser-windowed sinc resampler tracks clock drift smoothly.

The full wire protocol and hex test vectors are documented in [`PROTOCOL.md`](PROTOCOL.md).

| Folder | Description |
|---|---|
| [`android/`](android/) | Android phone app (Kotlin, Material 3) — see [`android/README.md`](android/README.md) |
| [`pc/`](pc/) | Cross-platform desktop receiver (Python, PySide6, PyAudio, numpy, WebRTC APM; PyInstaller + Inno Setup) — see [`pc/README.md`](pc/README.md) |
| [`PROTOCOL.md`](PROTOCOL.md) | Binary UDP & loopback USB TCP wire protocol v1 specification and test vectors |

## Contributing & License

Contributions, bug reports, and ideas are welcome — see [`CONTRIBUTING.md`](CONTRIBUTING.md) for build instructions, tests, installer/winget generation, and the release workflow.

PocketMic is released under the [MIT License](LICENSE).
