<div align="center">
  <img src="docs/icon.png" alt="PocketMic icon" width="96" height="96">
  <h1>PocketMic</h1>
  <p><strong>Use your Android phone as a wireless microphone for your Windows PC.</strong><br>Free, open-source, LAN-only — no account, no ads, no firewall setup.</p>

  <p>
    <a href="https://github.com/CosmicElectron/PocketMic/releases/latest"><img src="https://img.shields.io/github/v/release/CosmicElectron/PocketMic?sort=semver" alt="Latest release"></a>
    <a href="https://github.com/CosmicElectron/PocketMic/actions/workflows/ci.yml"><img src="https://github.com/CosmicElectron/PocketMic/actions/workflows/ci.yml/badge.svg" alt="CI"></a>
    <a href="LICENSE"><img src="https://img.shields.io/github/license/CosmicElectron/PocketMic" alt="License: MIT"></a>
    <a href="https://github.com/CosmicElectron/PocketMic/releases"><img src="https://img.shields.io/github/downloads/CosmicElectron/PocketMic/total" alt="Downloads"></a>
    <img src="https://img.shields.io/badge/Android-8.0%2B-3DDC84?logo=android&logoColor=white" alt="Android 8.0+">
    <img src="https://img.shields.io/badge/Windows-10%20%2F%2011-0078D6?logo=windows&logoColor=white" alt="Windows 10 / 11">
  </p>
</div>

## Highlights

- **Automatic connection:** the PC finds your phone on the local network and reconnects automatically after Wi-Fi hiccups, phone restarts, or PC sleep.
- **Keeps working with the screen off:** holds wake and low-latency Wi-Fi locks inside an Android microphone foreground service.
- **Low latency:** ~70 ms by default (**Low** 40 ms, **Normal** 70 ms, **High** 150 ms) with an adaptive jitter buffer and smooth clock-drift tracking.
- **No firewall setup:** the PC always initiates outbound UDP traffic to the phone, so Windows Firewall never needs an inbound allow rule — even on Public networks.
- **Private & offline:** runs entirely on your local network with no accounts, ads, cloud relay, or telemetry.

## What You Need

- An Android phone running **Android 8.0 (API 26)** or newer.
- A **Windows 10 or 11** PC on the same local network (the PC can be wired to the same router).
- **[VB-Audio Virtual Cable](https://vb-audio.com/Cable/)** (free). PocketMic plays your voice into *CABLE Input*, and your Windows apps pick up *CABLE Output* as a microphone.

## Setup

### 1. On Your Windows PC

1. Install **[VB-Audio Virtual Cable](https://vb-audio.com/Cable/)** and reboot if prompted.
   > [!TIP]
   > **PC speakers went silent after installing VB-Cable?** Windows often switches your default output device to *CABLE Input* right after installation. Open **Settings → System → Sound** and switch your **Output** device back to your speakers or headphones.
2. From the [latest release](https://github.com/CosmicElectron/PocketMic/releases/latest), download `PocketMicReceiver-vX.Y.Z-windows.zip`.
3. **Unzip the entire folder** somewhere permanent (for example `Documents\PocketMicReceiver`) and run `PocketMicReceiver.exe`. Keep all files in that folder together — don't move `PocketMicReceiver.exe` out on its own.
   > [!NOTE]
   > **Windows SmartScreen:** Because `PocketMicReceiver.exe` is not signed with a paid code-signing certificate, Windows may show *"Windows protected your PC"* on first launch. Click **More info → Run anyway**, verify the `.zip` SHA-256 digest shown on the [Releases](https://github.com/CosmicElectron/PocketMic/releases/latest) page, or [run directly from source](pc/README.md#run).
4. Optionally tick **Start with Windows** so PocketMic stays ready in the system tray.
5. In Discord, Zoom, OBS, or Windows Sound settings, choose **CABLE Output (VB-Audio Virtual Cable)** as your microphone.

### 2. On Your Android Phone

- **With [Obtainium](https://github.com/ImranR98/Obtainium) (recommended — automatic updates):**
  Tap **Add App**, paste `https://github.com/CosmicElectron/PocketMic`, tap **Add**, then **Install**.
- **Manual APK install:**
  Download `PocketMic-vX.Y.Z.apk` from the [latest release](https://github.com/CosmicElectron/PocketMic/releases/latest) on your phone, open it, and allow installing from your browser when Android asks.

Open PocketMic, tap **Start**, and allow **Microphone** and **Notifications**. Within a second or two the PC app shows **Connected to** your phone.

Official release APKs are signed with this certificate (SHA-256), verifiable with [AppVerifier](https://github.com/soupslurpr/AppVerifier):

```text
F8:0D:D6:C0:AF:32:11:87:41:D3:0D:FC:47:FC:88:63:AB:68:65:0B:21:EE:DB:0F:47:0A:46:E3:AF:7C:7B:F3
```

## Everyday Use

- **Phone:** Tap **Start** in the app to turn the mic on and **Stop** to turn it off. While running, **Mute/Unmute** and **Stop** are also in the notification shade. When stopped, the service exits and the phone is silent on the network. *(Android 14+ requires starting microphone capture from the app itself.)*
- **PC:** Lives in the system tray (**green** = connected, **grey** = searching, **red** = muted). Closing the window keeps the mic running in the tray; click the tray icon to reopen the window, or right-click it to **Mute**, **Disconnect**, or **Quit**.
- **Updating:** Obtainium updates the Android app automatically. On Windows, download the new zip and replace the unzipped folder — your settings stay safe in `%APPDATA%\PocketMic\settings.json`.

## Troubleshooting

- **My PC speakers/headphones went silent after installing VB-Cable.**
  Open **Windows Settings → System → Sound** and switch the default **Output** device back from *CABLE Input* to your speakers or headphones.
- **The PC never finds the phone.**
  Check that PocketMic is started on the phone and both devices are on the same Wi-Fi/router. Guest networks, "AP/client isolation", and some VPNs prevent local discovery. As a fallback, enter the IP address shown in the phone app into the PC app's **Phone IP** box and click **Connect to IP**.
- **Crackles, dropouts, or robotic sound.**
  Set **Latency** to **High (150 ms)** in the PC app. If streaming stops after the phone screen turns off, exempt PocketMic from battery optimisation in Android settings (especially on Samsung, Xiaomi, OnePlus, Oppo, or Huawei devices — see [dontkillmyapp.com](https://dontkillmyapp.com/)).
- **Apps hear nothing.**
  Confirm your app's microphone is **CABLE Output (VB-Audio Virtual Cable)** and that **Mute** is not enabled on either the phone or PC. If the PC app's level meter moves, audio is reaching VB-Cable. If a phone call or another app takes the phone's microphone, PocketMic displays a notice and sends silence until the mic is free again.
- **Windows SmartScreen or antivirus warning.**
  `PocketMicReceiver.exe` is an unsigned PyInstaller bundle, which can trigger SmartScreen or heuristic AV warnings. You can verify the release SHA-256 digest on GitHub or run the Python receiver directly from source (see [`pc/README.md`](pc/README.md)).

Still stuck? Ask in [GitHub Discussions](https://github.com/CosmicElectron/PocketMic/discussions) or open a [bug report](https://github.com/CosmicElectron/PocketMic/issues/new/choose) with the PC stats line (`Buffer`, `Loss`, `Underruns`) and `%APPDATA%\PocketMic\pocketmic.log`.

## Privacy & Security

- **100% local network:** Neither app connects to the internet, phones home, or collects telemetry.
- **Unencrypted LAN audio (Protocol v1):** Audio and control packets travel as unencrypted UDP over your local network. Use PocketMic on trusted home or private Wi-Fi, not untrusted public Wi-Fi. See [`SECURITY.md`](SECURITY.md) for the full threat model and vulnerability reporting instructions.

<details>
<summary><strong>Android permissions explained</strong></summary>

| Permission | Why PocketMic needs it |
|---|---|
| `RECORD_AUDIO` | Captures your phone's microphone while you have PocketMic started. |
| `INTERNET` | Opens the local UDP socket on your Wi-Fi network (never connects to external servers). |
| `ACCESS_NETWORK_STATE` | Detects Wi-Fi availability and network changes. |
| `CHANGE_NETWORK_STATE` | Binds the socket to Wi-Fi even if mobile data or a VPN is Android's default route. |
| `ACCESS_WIFI_STATE` | Reads Wi-Fi status and displays the phone's local IPv4 address. |
| `CHANGE_WIFI_MULTICAST_STATE` | Acquires a multicast lock so local broadcast discovery works with the screen off. |
| `WAKE_LOCK` | Keeps audio capture and streaming alive while the screen is off. |
| `FOREGROUND_SERVICE` / `FOREGROUND_SERVICE_MICROPHONE` | Runs microphone streaming in a visible foreground service while active. |
| `POST_NOTIFICATIONS` | Optional (Android 13+); shows the active notification with **Mute** and **Stop** controls. |

</details>

## How It Works

While started, the Android app runs a small UDP server (default port `50505`). The Windows receiver discovers it via local broadcast (or unicast to the remembered/manual IP), establishes a session, and receives 48 kHz mono 16-bit PCM audio in 10 ms (480-sample) packets. An adaptive jitter buffer absorbs Wi-Fi bursts, and a Kaiser-windowed sinc resampler gently tracks clock drift between the phone and PC sound card.

The full wire protocol and hex test vectors are documented in [`PROTOCOL.md`](PROTOCOL.md).

| Folder | Description |
|---|---|
| [`android/`](android/) | Android phone app (Kotlin) — see [`android/README.md`](android/README.md) |
| [`pc/`](pc/) | Windows PC receiver (Python: tkinter, PyAudio, numpy; PyInstaller) — see [`pc/README.md`](pc/README.md) |
| [`PROTOCOL.md`](PROTOCOL.md) | Binary UDP wire protocol v1 specification and test vectors |

## Contributing & License

Contributions, bug reports, and ideas are welcome — see [`CONTRIBUTING.md`](CONTRIBUTING.md) for build instructions, tests, and the release workflow.

PocketMic is released under the [MIT License](LICENSE).
