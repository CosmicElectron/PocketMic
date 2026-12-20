"""USB connection helper via Android Debug Bridge (ADB) port forwarding.

When a phone is connected via USB with USB Debugging enabled, `adb forward tcp:<local> tcp:<remote>`
tunnels framed PocketMic packets straight to the phone's loopback TCP listener (127.0.0.1:<port>)
with sub-millisecond latency and zero Wi-Fi dependency.
"""

from __future__ import annotations

import logging
import os
import shutil
import socket
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

log = logging.getLogger(__name__)


@dataclass(frozen=True)
class AdbDevice:
    serial: str
    state: str
    model: str = ""

    @property
    def label(self) -> str:
        return f"{self.model} ({self.serial})" if self.model else self.serial


def find_adb() -> Optional[str]:
    """Locate adb on PATH or in standard Android SDK platform-tools directories."""
    on_path = shutil.which("adb")
    if on_path:
        return on_path
    exe = "adb.exe" if sys.platform == "win32" else "adb"
    candidates: list[Path] = []
    for env_var in ("ANDROID_HOME", "ANDROID_SDK_ROOT"):
        val = os.environ.get(env_var)
        if val:
            candidates.append(Path(val) / "platform-tools" / exe)
    if sys.platform == "win32":
        local = os.environ.get("LOCALAPPDATA")
        if local:
            candidates.append(Path(local) / "Android" / "Sdk" / "platform-tools" / exe)
    elif sys.platform == "darwin":
        candidates.append(Path.home() / "Library" / "Android" / "sdk" / "platform-tools" / exe)
    else:
        candidates.append(Path.home() / "Android" / "Sdk" / "platform-tools" / exe)
    for path in candidates:
        if path.is_file():
            return str(path)
    return None


def _run_adb(adb: str, args: list[str], timeout: float = 5.0) -> subprocess.CompletedProcess:
    kwargs: dict = dict(capture_output=True, text=True, timeout=timeout)
    if sys.platform == "win32":
        kwargs["creationflags"] = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    return subprocess.run([adb, *args], **kwargs)


def parse_devices_output(output: str) -> list[AdbDevice]:
    devices: list[AdbDevice] = []
    for raw in output.splitlines():
        line = raw.strip()
        if not line or line.startswith("List of devices") or line.startswith("*"):
            continue
        parts = line.split()
        if len(parts) < 2:
            continue
        serial, state = parts[0], parts[1]
        model = ""
        for token in parts[2:]:
            if token.startswith("model:"):
                model = token[len("model:"):].replace("_", " ")
                break
        devices.append(AdbDevice(serial=serial, state=state, model=model))
    return devices


def list_devices(adb: Optional[str] = None) -> list[AdbDevice]:
    adb = adb or find_adb()
    if not adb:
        return []
    try:
        proc = _run_adb(adb, ["devices", "-l"])
    except (OSError, subprocess.SubprocessError) as exc:
        log.debug("adb devices failed: %s", exc)
        return []
    if proc.returncode != 0:
        return []
    return parse_devices_output(proc.stdout)


def _pick_free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def setup_forward(remote_port: int, serial: Optional[str] = None, adb: Optional[str] = None) -> tuple[AdbDevice, int]:
    """Forward a local loopback TCP port to `remote_port` on an attached Android phone."""
    adb = adb or find_adb()
    if not adb:
        raise RuntimeError(
            "ADB (Android platform-tools) was not found. To stream over USB without ADB, enable "
            "USB Tethering on your phone — PocketMic finds USB tethering automatically."
        )
    devices = list_devices(adb)
    ready = [d for d in devices if d.state == "device"]
    if serial:
        chosen = next((d for d in ready if d.serial == serial), None)
        if chosen is None:
            raise RuntimeError(f"USB device {serial} is not ready.")
    elif ready:
        chosen = ready[0]
    elif any(d.state == "unauthorized" for d in devices):
        raise RuntimeError("Phone found on USB, but USB debugging is unauthorized. Tap Allow on your phone.")
    else:
        raise RuntimeError(
            "No USB debugging phone detected. Enable USB Debugging on your phone, or turn on "
            "USB Tethering (PocketMic connects over USB tethering automatically without ADB)."
        )

    local_port = _pick_free_port()
    proc = _run_adb(adb, ["-s", chosen.serial, "forward", f"tcp:{local_port}", f"tcp:{remote_port}"])
    if proc.returncode != 0:
        detail = (proc.stderr or proc.stdout).strip()
        raise RuntimeError(f"adb forward failed: {detail or 'unknown error'}")
    log.info("ADB USB forward established: 127.0.0.1:%d -> %s:%d", local_port, chosen.serial, remote_port)
    return chosen, local_port


def remove_forward(serial: str, local_port: int, adb: Optional[str] = None) -> None:
    adb = adb or find_adb()
    if not adb or not serial or not local_port:
        return
    try:
        _run_adb(adb, ["-s", serial, "forward", "--remove", f"tcp:{local_port}"], timeout=3.0)
    except (OSError, subprocess.SubprocessError):
        pass
