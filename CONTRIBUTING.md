# Contributing to PocketMic

Thanks for your interest in improving PocketMic! Bug reports, documentation fixes, tests, and pull requests are all welcome.

## Questions vs. Issues

- **Have a setup question or an idea to discuss?** Use [GitHub Discussions](https://github.com/CosmicElectron/PocketMic/discussions).
- **Found a bug or want to request a feature?** Open an [Issue](https://github.com/CosmicElectron/PocketMic/issues/new/choose).

## Repository Layout

| Path | Description |
|---|---|
| [`android/`](android/) | Android phone app (Kotlin, Android SDK 36, minSdk 26) |
| [`pc/`](pc/) | Cross-platform desktop receiver (Python 3.10–3.13, PySide6, PyAudio, numpy, WebRTC APM, PyInstaller, Inno Setup) |
| [`PROTOCOL.md`](PROTOCOL.md) | PocketMic wire protocol v1 specification and test vectors |
| [`release.ps1`](release.ps1) | Maintainer release script (version bump, tests, signed APK, Windows zip, GitHub release) |

## Development Setup

### Windows PC Receiver (`pc/`)

Requires Python 3.10–3.13 on Windows (PyAudio provides prebuilt Windows wheels for those versions).

```powershell
cd pc
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements-dev.txt
```

Run tests (uses loopback `127.0.0.1` and a null audio device — no VB-Cable required):

```powershell
python -m pytest -q tests
```

Run from source:

```powershell
python -m pocketmic
```

Simulate a phone locally without an Android device:

```powershell
python tools\fake_phone.py
```

Build the standalone `.exe` bundle (`pc\dist\PocketMicReceiver\`):

```powershell
.\build_exe.bat
```

See [`pc/README.md`](pc/README.md) for CLI flags and hardware audio tests (`tools\e2e_cable_test.py`).

### Android App (`android/`)

Requires JDK 17+ and the Android SDK (platform 36, build-tools 36.0.0). Set `ANDROID_HOME` or create `android/local.properties` with `sdk.dir=...`.

```powershell
cd android
.\gradlew.bat testDebugUnitTest lintDebug assembleDebug
```

On Linux/macOS:

```bash
cd android
./gradlew testDebugUnitTest lintDebug assembleDebug
```

> **Note:** Debug builds (`app-debug.apk`) are signed with the local debug key, not the official release key. Android will refuse to install a debug APK over an Obtainium/release install — uninstall first when switching between debug and release builds.

### Cross-Platform Interop Test (Real Kotlin Engine vs. Real Python Receiver)

On Windows, with the Python dependencies installed and `ANDROID_HOME` / `JAVA_HOME` configured:

```powershell
cd android
$env:POCKETMIC_INTEROP = "1"
.\gradlew.bat testDebugUnitTest --tests "com.pocketmic.app.interop.*" --rerun
```

See [`android/README.md`](android/README.md) for details (including `POCKETMIC_PYTHON`, `POCKETMIC_PC_DIR`, and broadcast testing).

## Protocol Changes

The Android app and Windows receiver share the binary UDP protocol specified in [`PROTOCOL.md`](PROTOCOL.md).

- Keep protocol changes backward-compatible when possible, or bump the protocol version explicitly.
- Update [`PROTOCOL.md`](PROTOCOL.md) and both implementations' protocol tests (including all hex test vectors) together.

## Pull Request Checklist

Before opening a pull request:

1. Run the relevant test suites (`pytest` for `pc/`, `testDebugUnitTest` + `lintDebug` for `android/`, and interop tests if networking/protocol code changed).
2. Keep changes focused and well-scoped.
3. Update documentation (`README.md`, `android/README.md`, `pc/README.md`, or `PROTOCOL.md`) if user-facing behavior changed.
4. Do not commit personal paths, keystores, `android/local.properties`, or build artifacts.

## Maintainer Releases

Releases are published from a clean `main` tree with the release signing key stored outside the repository at `%USERPROFILE%\.pocketmic\keystore.properties` (or `POCKETMIC_KEYSTORE_PROPERTIES`):

```powershell
.\release.ps1 1.0.1
```

`release.ps1` updates `VERSION` and `pc/pocketmic/__init__.py`, runs both test suites, builds and verifies the signed release APK, packages the Windows receiver zip, tags and pushes `vX.Y.Z`, and publishes the GitHub release (which Obtainium picks up automatically).
