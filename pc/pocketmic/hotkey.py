"""Optional Windows global mute hotkey via Win32 RegisterHotKey (no keyboard hooks, zero deps)."""

from __future__ import annotations

import ctypes
import logging
import sys
from typing import Optional

log = logging.getLogger(__name__)

WM_HOTKEY = 0x0312
HOTKEY_ID = 0x504D   # 'PM'

MOD_ALT = 0x0001
MOD_CONTROL = 0x0002
MOD_SHIFT = 0x0004
MOD_WIN = 0x0008
MOD_NOREPEAT = 0x4000

PRESET_HOTKEYS = (
    "",
    "Ctrl+Alt+M",
    "Ctrl+Shift+M",
    "Alt+M",
    "Pause",
    "Scroll Lock",
    "F9",
    "F10",
    "F11",
    "F12",
)

_MODIFIERS = {
    "ctrl": MOD_CONTROL,
    "control": MOD_CONTROL,
    "alt": MOD_ALT,
    "shift": MOD_SHIFT,
    "win": MOD_WIN,
    "super": MOD_WIN,
}

_SPECIAL_VK = {
    "pause": 0x13,
    "scroll lock": 0x91,
    "scrolllock": 0x91,
    "insert": 0x2D,
    "home": 0x24,
    "end": 0x23,
    "pageup": 0x21,
    "pagedown": 0x22,
    "space": 0x20,
    **{f"f{i}": 0x6F + i for i in range(1, 25)},
}


def supported() -> bool:
    return sys.platform == "win32"


def parse_hotkey(spec: str) -> Optional[tuple[int, int]]:
    """Parse a spec like 'Ctrl+Alt+M' or 'Pause' into Win32 (modifiers, vk). None for empty/off."""
    text = spec.strip()
    if not text:
        return None
    parts = [part.strip() for part in text.split("+") if part.strip()]
    if not parts:
        return None
    mods = 0
    key_token = None
    for part in parts:
        low = part.lower()
        if low in _MODIFIERS:
            mods |= _MODIFIERS[low]
        elif key_token is None:
            key_token = low
        else:
            raise ValueError(f"Invalid hotkey {spec!r}: multiple keys")
    if key_token is None:
        raise ValueError(f"Invalid hotkey {spec!r}: missing key")
    if key_token in _SPECIAL_VK:
        vk = _SPECIAL_VK[key_token]
    elif len(key_token) == 1 and key_token.isalnum():
        vk = ord(key_token.upper())
    else:
        raise ValueError(f"Unsupported hotkey key {key_token!r}")
    return mods | MOD_NOREPEAT, vk


class GlobalHotkey:
    """Manages a single Win32 RegisterHotKey bound to an HWND."""

    def __init__(self):
        self._hwnd: Optional[int] = None
        self._registered = False
        self._spec = ""

    @property
    def current(self) -> str:
        return self._spec

    def register(self, hwnd: int, spec: str) -> tuple[bool, str]:
        """Replace the active hotkey. Returns (ok, error_message)."""
        self.unregister()
        if not spec.strip():
            self._spec = ""
            return True, ""
        if not supported():
            return False, "Global mute hotkeys are currently supported on Windows only."
        try:
            parsed = parse_hotkey(spec)
        except ValueError as exc:
            return False, str(exc)
        if parsed is None:
            self._spec = ""
            return True, ""
        mods, vk = parsed
        user32 = ctypes.windll.user32
        ok = bool(user32.RegisterHotKey(ctypes.c_void_p(hwnd), HOTKEY_ID, mods, vk))
        if not ok:
            return False, f"Could not register {spec} — another application may already use it."
        self._hwnd = hwnd
        self._registered = True
        self._spec = spec.strip()
        log.info("Registered global mute hotkey: %s", self._spec)
        return True, ""

    def unregister(self) -> None:
        if self._registered and supported() and self._hwnd is not None:
            try:
                ctypes.windll.user32.UnregisterHotKey(ctypes.c_void_p(self._hwnd), HOTKEY_ID)
            except OSError:
                pass
        self._registered = False
        self._hwnd = None
        self._spec = ""
