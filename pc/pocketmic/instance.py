"""Single-instance guard: a named Windows mutex, or an advisory file lock on Linux/macOS.

Two receivers sharing one settings file would share a pc_id and keep taking the phone away from
each other, so only one may run. A run with POCKETMIC_SETTINGS pointing elsewhere is a separate
identity and gets its own lock.
"""

from __future__ import annotations

import ctypes
import hashlib
import os
import sys
import tempfile
from pathlib import Path
from typing import Optional

from .settings import is_default_path

MUTEX_NAME = "Local\\PocketMicReceiver"
ERROR_ALREADY_EXISTS = 183


def mutex_name(settings_file: Path) -> str:
    if is_default_path(settings_file):
        return MUTEX_NAME
    digest = hashlib.sha1(os.path.normcase(str(settings_file.resolve())).encode("utf-8")).hexdigest()
    return f"{MUTEX_NAME}-{digest[:12]}"


def _lock_file_path(name: str) -> Path:
    safe = hashlib.sha1(name.encode("utf-8")).hexdigest()[:16]
    return Path(tempfile.gettempdir()) / f"pocketmic-instance-{safe}.lock"


class SingleInstance:
    def __init__(self, name: str):
        self.name = name
        self._handle: Optional[int] = None
        self._lock_fd: Optional[int] = None

    def acquire(self) -> bool:
        """True if this process is now the only holder; False if another instance is running."""
        if sys.platform == "win32":
            return self._acquire_windows()
        return self._acquire_posix()

    def release(self) -> None:
        if sys.platform == "win32":
            if self._handle is not None:
                self._close_windows(self._handle)
                self._handle = None
        else:
            if self._lock_fd is not None:
                import fcntl
                try:
                    fcntl.flock(self._lock_fd, fcntl.LOCK_UN)
                except OSError:
                    pass
                try:
                    os.close(self._lock_fd)
                except OSError:
                    pass
                self._lock_fd = None

    def _acquire_windows(self) -> bool:
        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel32.CreateMutexW.restype = ctypes.c_void_p
        kernel32.CreateMutexW.argtypes = [ctypes.c_void_p, ctypes.c_bool, ctypes.c_wchar_p]
        handle = kernel32.CreateMutexW(None, False, self.name)
        if not handle:
            raise OSError(ctypes.get_last_error(), "CreateMutexW failed")
        if ctypes.get_last_error() == ERROR_ALREADY_EXISTS:
            self._close_windows(handle)
            return False
        self._handle = handle
        return True

    def _acquire_posix(self) -> bool:
        import fcntl
        path = _lock_file_path(self.name)
        fd = os.open(str(path), os.O_CREAT | os.O_RDWR, 0o600)
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            os.close(fd)
            return False
        self._lock_fd = fd
        return True

    @staticmethod
    def _close_windows(handle: int) -> None:
        kernel32 = ctypes.WinDLL("kernel32")
        kernel32.CloseHandle.argtypes = [ctypes.c_void_p]
        kernel32.CloseHandle(handle)
