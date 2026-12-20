"""Start-at-login support across Windows, Linux (XDG autostart), and macOS (LaunchAgent).

Nothing here writes OS startup entries on import; entries are only modified when the user toggles
the setting.
"""

from __future__ import annotations

import os
import plistlib
import shlex
import sys
from enum import Enum
from pathlib import Path
from typing import Optional

RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
# Task Manager > Startup records "disabled" here without touching the Run value itself.
STARTUP_APPROVED_KEY = r"Software\Microsoft\Windows\CurrentVersion\Explorer\StartupApproved\Run"
VALUE_NAME = "PocketMic"
LAUNCHER = Path(__file__).resolve().parent.parent / "PocketMic.pyw"
MACOS_LABEL = "com.pocketmic.receiver"


class Autostart(Enum):
    OFF = "off"
    ON = "on"
    STALE = "stale"          # the entry starts another copy of PocketMic (moved or rebuilt elsewhere)
    DISABLED = "disabled"    # the entry is ours, but switched off by the OS (Task Manager / desktop)


def platform_label(platform: str = sys.platform) -> str:
    if platform == "win32":
        return "Start with Windows"
    if platform == "darwin":
        return "Start at login (macOS)"
    return "Start at login"


def launch_args() -> list[str]:
    """Argv list to launch this copy minimized to the tray."""
    if getattr(sys, "frozen", False):
        return [sys.executable, "--minimized"]
    interpreter = Path(sys.executable)
    if sys.platform == "win32":
        pythonw = interpreter.with_name("pythonw.exe")
        if pythonw.exists():
            interpreter = pythonw
    return [str(interpreter), str(LAUNCHER), "--minimized"]


def launch_command() -> str:
    """Command line for Windows Registry Run (or display), quoted so paths with spaces work."""
    args = launch_args()
    if len(args) == 2:
        return f'"{args[0]}" {args[1]}'
    return f'"{args[0]}" "{args[1]}" {args[2]}'


# -- Windows ---------------------------------------------------------------------------------

def evaluate(command: Optional[str], approved: Optional[bytes], expected: str) -> Autostart:
    """The state, from the Run value, Task Manager's flag for it and the command this copy needs."""
    if not isinstance(command, str):
        return Autostart.OFF
    if os.path.normcase(command.strip()) != os.path.normcase(expected):
        return Autostart.STALE
    # Task Manager sets the low bit of the first byte when disabled (03 ...), clears it when enabled (02 ...).
    if isinstance(approved, bytes) and approved and approved[0] & 1:
        return Autostart.DISABLED
    return Autostart.ON


def _read_value(key_path: str):
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key_path) as key:
            return winreg.QueryValueEx(key, VALUE_NAME)[0]
    except OSError:
        return None


def _set_enabled_windows(enabled: bool) -> None:
    import winreg
    with winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE) as key:
        if enabled:
            winreg.SetValueEx(key, VALUE_NAME, 0, winreg.REG_SZ, launch_command())
        else:
            try:
                winreg.DeleteValue(key, VALUE_NAME)
            except FileNotFoundError:
                pass


# -- Linux (XDG autostart) -------------------------------------------------------------------

def linux_desktop_path() -> Path:
    xdg = os.environ.get("XDG_CONFIG_HOME")
    base = Path(xdg) if xdg else Path.home() / ".config"
    return base / "autostart" / "pocketmic.desktop"


def render_linux_desktop(args: list[str]) -> str:
    exec_line = " ".join(shlex.quote(a) for a in args)
    return (
        "[Desktop Entry]\n"
        "Type=Application\n"
        "Name=PocketMic Receiver\n"
        "Comment=Use your Android phone as a wireless microphone\n"
        f"Exec={exec_line}\n"
        "Terminal=false\n"
        "X-GNOME-Autostart-enabled=true\n"
    )


def evaluate_linux(content: Optional[str], expected_args: list[str]) -> Autostart:
    if content is None:
        return Autostart.OFF
    exec_val = None
    hidden = False
    gnome_enabled = True
    for raw in content.splitlines():
        line = raw.strip()
        if line.startswith("Exec="):
            exec_val = line[len("Exec="):].strip()
        elif line.startswith("Hidden="):
            hidden = line[len("Hidden="):].strip().lower() == "true"
        elif line.startswith("X-GNOME-Autostart-enabled="):
            gnome_enabled = line[len("X-GNOME-Autostart-enabled="):].strip().lower() != "false"
    if not exec_val:
        return Autostart.STALE
    try:
        parsed = shlex.split(exec_val)
    except ValueError:
        return Autostart.STALE
    if parsed != expected_args:
        return Autostart.STALE
    if hidden or not gnome_enabled:
        return Autostart.DISABLED
    return Autostart.ON


def _state_linux() -> Autostart:
    path = linux_desktop_path()
    try:
        content = path.read_text(encoding="utf-8")
    except OSError:
        return Autostart.OFF
    return evaluate_linux(content, launch_args())


def _set_enabled_linux(enabled: bool) -> None:
    path = linux_desktop_path()
    if enabled:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(render_linux_desktop(launch_args()), encoding="utf-8")
    else:
        try:
            path.unlink()
        except FileNotFoundError:
            pass


# -- macOS (LaunchAgent) ---------------------------------------------------------------------

def macos_plist_path() -> Path:
    return Path.home() / "Library" / "LaunchAgents" / f"{MACOS_LABEL}.plist"


def build_macos_plist(args: list[str]) -> dict:
    return {
        "Label": MACOS_LABEL,
        "ProgramArguments": list(args),
        "RunAtLoad": True,
        "KeepAlive": False,
    }


def evaluate_macos(data: Optional[dict], expected_args: list[str]) -> Autostart:
    if not isinstance(data, dict):
        return Autostart.OFF
    args = data.get("ProgramArguments")
    if args != expected_args:
        return Autostart.STALE
    if data.get("Disabled") is True or data.get("RunAtLoad") is False:
        return Autostart.DISABLED
    return Autostart.ON


def _state_macos() -> Autostart:
    path = macos_plist_path()
    try:
        with path.open("rb") as fh:
            data = plistlib.load(fh)
    except (OSError, ValueError):
        return Autostart.OFF
    return evaluate_macos(data, launch_args())


def _set_enabled_macos(enabled: bool) -> None:
    path = macos_plist_path()
    if enabled:
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("wb") as fh:
            plistlib.dump(build_macos_plist(launch_args()), fh)
    else:
        try:
            path.unlink()
        except FileNotFoundError:
            pass


# -- Public API ------------------------------------------------------------------------------

def state() -> Autostart:
    if sys.platform == "win32":
        return evaluate(_read_value(RUN_KEY), _read_value(STARTUP_APPROVED_KEY), launch_command())
    if sys.platform == "darwin":
        return _state_macos()
    return _state_linux()


def set_enabled(enabled: bool) -> None:
    if sys.platform == "win32":
        _set_enabled_windows(enabled)
    elif sys.platform == "darwin":
        _set_enabled_macos(enabled)
    else:
        _set_enabled_linux(enabled)
