# Security Policy

## Scope & Threat Model

PocketMic is designed for **trusted local networks** (such as a home or private office LAN):

- **Local-only:** Neither the Android app nor the Windows receiver phones home, collects telemetry, or connects to external servers.
- **Unencrypted UDP (Protocol v1):** Audio and control packets are sent as raw PCM over LAN UDP (`PROTOCOL.md`). Do **not** use PocketMic on untrusted public Wi-Fi networks where other devices on the same LAN could sniff or spoof UDP traffic.
- **No inbound Windows Firewall rule:** The PC receiver always initiates outbound UDP flows to the phone, so no inbound port is opened on Windows.
- **Active-only phone listener:** The Android app only opens its UDP socket and accesses the microphone while you have explicitly tapped **Start**. When stopped, the foreground service exits and the phone is silent on the network.

## Verifying Official Releases

- **Android APK:** Official release APKs are signed with the release certificate whose SHA-256 fingerprint is:
  ```text
  F8:0D:D6:C0:AF:32:11:87:41:D3:0D:FC:47:FC:88:63:AB:68:65:0B:21:EE:DB:0F:47:0A:46:E3:AF:7C:7B:F3
  ```
  You can verify an APK on Android using [AppVerifier](https://github.com/soupslurpr/AppVerifier) or on a PC with `apksigner verify --print-certs PocketMic-vX.Y.Z.apk`.
- **Windows Receiver:** Compare the SHA-256 digest shown on the [GitHub Releases](https://github.com/CosmicElectron/PocketMic/releases) page against your downloaded `.zip` (`Get-FileHash PocketMicReceiver-vX.Y.Z-windows.zip -Algorithm SHA256` in PowerShell). Because the `.exe` is not code-signed with a paid certificate, Windows SmartScreen will show a warning on first run; you can also run directly from source (see [`pc/README.md`](pc/README.md)).

## Supported Versions

Security fixes are applied to the latest release on the `main` branch.

## Reporting a Vulnerability

Please **do not** open a public GitHub issue for security vulnerabilities.

Instead, report vulnerabilities privately through GitHub's **Security → Advisories → Report a vulnerability** page on this repository:
<https://github.com/CosmicElectron/PocketMic/security/advisories/new>

Include a clear description of the issue, affected component (`android`, `pc`, or `PROTOCOL.md`), and steps to reproduce. You can expect an initial response as soon as a maintainer reviews the report.
