"""Modern PySide6 desktop window and native system-tray icon for PocketMic Receiver.

Cross-platform across Windows, Linux, and macOS on a single Qt main-thread event loop.
Background network and audio threads never touch Qt widgets directly: Receiver's `on_event`
posts into a thread-safe queue drained on the Qt timer (also driving the 30+ fps level meter),
and slow device/USB operations run on a single worker thread.
"""

from __future__ import annotations

import concurrent.futures
import ctypes
import logging
import math
import queue
import sys
import webbrowser
from typing import Callable, Optional

from PIL import Image
from PySide6 import QtCore, QtGui, QtWidgets

from . import __version__, autostart, dsp
from .autostart import Autostart
from .diagnostics import format_diagnostics
from .hotkey import HOTKEY_ID, PRESET_HOTKEYS, WM_HOTKEY, GlobalHotkey
from .hotkey import supported as hotkey_supported
from .icons import AMBER, GREEN, GREY, RED, TEAL, make_icon
from .net import Link, NetStatus, Notice, Phone
from .output import device_choices, list_output_devices, name_matches
from .protocol import PhoneState
from .receiver import Receiver
from .settings import (
    DEFAULT_DEVICE,
    LATENCY_PRESETS_MS,
    MAX_GAIN_PERCENT,
    NOISE_SUPPRESSION_LEVELS,
    Settings,
)
from .virtual_mic import create_linux_virtual_mic, platform_virtual_mic_info

log = logging.getLogger(__name__)

TICK_MS = 33                 # ~30 fps smooth VU meter & queue drain
STATS_EVERY_TICKS = 15       # ~0.5 s stats text refresh
GAIN_SAVE_DELAY_MS = 600
METER_FLOOR_DB = -60.0

DOT_COLORS = {
    "green": GREEN,
    "amber": AMBER,
    "red": RED,
    "grey": GREY,
}

STATE_TEXT = {
    PhoneState.READY: "Ready",
    PhoneState.STREAMING: "Streaming to this PC",
    PhoneState.BUSY: "Busy (another PC)",
}

NS_LABELS = {
    "off": "Off",
    "low": "Low (6 dB)",
    "moderate": "Moderate (12 dB)",
    "high": "High (18 dB)",
    "very_high": "Very High (21 dB)",
}

SEARCH_DETAIL = {
    Notice.NONE: "Turn PocketMic on in the phone app. Phone and PC must be on the same network (or USB).",
    Notice.CONNECTION_LOST: "Connection lost — reconnecting automatically.",
    Notice.PHONE_ENDED: "The phone stopped streaming. Tap Start in the phone app to resume.",
    Notice.NO_ANSWER: "The phone did not answer. Check that PocketMic is started and the IP/port match.",
    Notice.NETWORK_ERROR: "The network changed — reconnecting.",
    Notice.BAD_VERSION: "The phone app speaks a different protocol version. Update both apps.",
    Notice.UNSUPPORTED_FORMAT: "The phone offered an audio format this receiver cannot play.",
    Notice.USER_DISCONNECTED: "Disconnected. Select a phone and click Connect to resume.",
}

AUTOSTART_HINT = {
    Autostart.STALE: "The startup entry points to another copy of PocketMic. Toggle to update it.",
    Autostart.DISABLED: "Autostart is disabled in your OS startup settings. Re-enable it there.",
}


def _to_db(x: float) -> float:
    return max(METER_FLOOR_DB, 20.0 * math.log10(x)) if x > 0.0 else METER_FLOOR_DB


def _pil_to_qicon(img: Image.Image) -> QtGui.QIcon:
    rgba = img.convert("RGBA")
    data = rgba.tobytes("raw", "RGBA")
    qimg = QtGui.QImage(data, rgba.width, rgba.height, rgba.width * 4, QtGui.QImage.Format.Format_RGBA8888)
    return QtGui.QIcon(QtGui.QPixmap.fromImage(qimg.copy()))


def _is_dark_mode(qapp: QtWidgets.QApplication) -> bool:
    hints = qapp.styleHints()
    if hasattr(hints, "colorScheme"):
        scheme = hints.colorScheme()
        if scheme == QtCore.Qt.ColorScheme.Dark:
            return True
        if scheme == QtCore.Qt.ColorScheme.Light:
            return False
    bg = qapp.palette().color(QtGui.QPalette.ColorRole.Window)
    return bg.lightness() < 128


def _apply_windows_titlebar_theme(hwnd: int, dark: bool) -> None:
    if sys.platform != "win32" or not hwnd:
        return
    try:
        dwmapi = ctypes.windll.dwmapi
        value = ctypes.c_int(1 if dark else 0)
        # 20 = DWMWA_USE_IMMERSIVE_DARK_MODE (Win11 & Win10 20H1+), 19 = older Win10
        for attr in (20, 19):
            res = dwmapi.DwmSetWindowAttribute(ctypes.c_void_p(hwnd), attr, ctypes.byref(value), ctypes.sizeof(value))
            if res == 0:
                break
    except (AttributeError, OSError):
        pass


def _apply_palette(qapp: QtWidgets.QApplication, dark: bool) -> None:
    pal = QtGui.QPalette()
    if dark:
        pal.setColor(QtGui.QPalette.ColorRole.Window, QtGui.QColor("#12151A"))
        pal.setColor(QtGui.QPalette.ColorRole.WindowText, QtGui.QColor("#F1F5F9"))
        pal.setColor(QtGui.QPalette.ColorRole.Base, QtGui.QColor("#141820"))
        pal.setColor(QtGui.QPalette.ColorRole.AlternateBase, QtGui.QColor("#1B2028"))
        pal.setColor(QtGui.QPalette.ColorRole.Text, QtGui.QColor("#F1F5F9"))
        pal.setColor(QtGui.QPalette.ColorRole.Button, QtGui.QColor("#252C37"))
        pal.setColor(QtGui.QPalette.ColorRole.ButtonText, QtGui.QColor("#F1F5F9"))
        pal.setColor(QtGui.QPalette.ColorRole.Highlight, QtGui.QColor("#14B8A6"))
        pal.setColor(QtGui.QPalette.ColorRole.HighlightedText, QtGui.QColor("#042F2E"))
        pal.setColor(QtGui.QPalette.ColorRole.PlaceholderText, QtGui.QColor("#64748B"))
    else:
        pal.setColor(QtGui.QPalette.ColorRole.Window, QtGui.QColor("#F4F6F8"))
        pal.setColor(QtGui.QPalette.ColorRole.WindowText, QtGui.QColor("#0F172A"))
        pal.setColor(QtGui.QPalette.ColorRole.Base, QtGui.QColor("#F8FAFC"))
        pal.setColor(QtGui.QPalette.ColorRole.AlternateBase, QtGui.QColor("#FFFFFF"))
        pal.setColor(QtGui.QPalette.ColorRole.Text, QtGui.QColor("#0F172A"))
        pal.setColor(QtGui.QPalette.ColorRole.Button, QtGui.QColor("#F1F5F9"))
        pal.setColor(QtGui.QPalette.ColorRole.ButtonText, QtGui.QColor("#0F172A"))
        pal.setColor(QtGui.QPalette.ColorRole.Highlight, QtGui.QColor("#00796B"))
        pal.setColor(QtGui.QPalette.ColorRole.HighlightedText, QtGui.QColor("#FFFFFF"))
        pal.setColor(QtGui.QPalette.ColorRole.PlaceholderText, QtGui.QColor("#94A3B8"))
    qapp.setPalette(pal)


def _build_stylesheet(dark: bool) -> str:
    if dark:
        bg = "#12151A"
        card = "#1B2028"
        border = "#2A313D"
        text = "#F1F5F9"
        muted = "#94A3B8"
        input_bg = "#141820"
        btn_bg = "#252C37"
        btn_hover = "#2E3746"
        accent = "#14B8A6"
        accent_hover = "#0D9488"
        accent_text = "#042F2E"
        danger = "#EF4444"
        danger_hover = "#DC2626"
        sel_bg = "#134E4A"
    else:
        bg = "#F4F6F8"
        card = "#FFFFFF"
        border = "#E2E8F0"
        text = "#0F172A"
        muted = "#475569"
        input_bg = "#F8FAFC"
        btn_bg = "#F1F5F9"
        btn_hover = "#E2E8F0"
        accent = "#00796B"
        accent_hover = "#00695C"
        accent_text = "#FFFFFF"
        danger = "#DC2626"
        danger_hover = "#B91C1C"
        sel_bg = "#CCFBF1"

    return f"""
    QWidget {{
        color: {text};
        font-family: "Segoe UI", "Inter", -apple-system, sans-serif;
        font-size: 13px;
    }}
    QMainWindow, QWidget#rootWidget {{
        background-color: {bg};
    }}
    QFrame[card="true"] {{
        background-color: {card};
        border: 1px solid {border};
        border-radius: 12px;
    }}
    QLabel[role="section"] {{
        color: {muted};
        font-size: 11px;
        font-weight: 700;
        letter-spacing: 0.8px;
    }}
    QLabel[role="title"] {{
        font-size: 16px;
        font-weight: 700;
    }}
    QLabel[role="muted"] {{
        color: {muted};
        font-size: 12px;
    }}
    QLabel[role="stats"] {{
        color: {muted};
        font-size: 12px;
        font-family: "Cascadia Mono", "Consolas", monospace;
    }}
    QLabel[role="warning"] {{
        color: {danger};
        font-size: 12px;
        font-weight: 600;
    }}
    QPushButton {{
        background-color: {btn_bg};
        border: 1px solid {border};
        border-radius: 8px;
        padding: 6px 12px;
        font-weight: 600;
    }}
    QPushButton:hover {{
        background-color: {btn_hover};
    }}
    QPushButton:disabled {{
        color: {muted};
    }}
    QPushButton[accent="true"] {{
        background-color: {accent};
        color: {accent_text};
        border: 1px solid {accent};
    }}
    QPushButton[accent="true"]:hover {{
        background-color: {accent_hover};
        border-color: {accent_hover};
    }}
    QPushButton#muteBtn {{
        border-radius: 15px;
        padding: 6px 18px;
        min-width: 88px;
    }}
    QPushButton#muteBtn:checked {{
        background-color: {danger};
        color: #FFFFFF;
        border-color: {danger};
    }}
    QPushButton#muteBtn:checked:hover {{
        background-color: {danger_hover};
        border-color: {danger_hover};
    }}
    QPushButton[segment="true"] {{
        border-radius: 7px;
        padding: 5px 12px;
        font-weight: 600;
    }}
    QPushButton[segment="true"]:checked {{
        background-color: {accent};
        color: {accent_text};
        border-color: {accent};
    }}
    QLineEdit, QSpinBox, QComboBox {{
        background-color: {input_bg};
        border: 1px solid {border};
        border-radius: 7px;
        padding: 5px 8px;
    }}
    QLineEdit:focus, QSpinBox:focus, QComboBox:focus {{
        border-color: {accent};
    }}
    QComboBox::drop-down {{
        border: none;
        width: 22px;
    }}
    QTableWidget {{
        background-color: {input_bg};
        border: 1px solid {border};
        border-radius: 8px;
        gridline-color: transparent;
        selection-background-color: {sel_bg};
        selection-color: {text};
        outline: none;
    }}
    QHeaderView::section {{
        background-color: {card};
        color: {muted};
        border: none;
        border-bottom: 1px solid {border};
        padding: 5px 8px;
        font-size: 11px;
        font-weight: 700;
    }}
    QSlider::groove:horizontal {{
        height: 6px;
        background: {border};
        border-radius: 3px;
    }}
    QSlider::sub-page:horizontal {{
        background: {accent};
        border-radius: 3px;
    }}
    QSlider::handle:horizontal {{
        background: {accent};
        border: 2px solid {card};
        width: 16px;
        height: 16px;
        margin: -6px 0;
        border-radius: 9px;
    }}
    QCheckBox {{
        spacing: 7px;
    }}
    QComboBox QAbstractItemView {{
        background-color: {card};
        border: 1px solid {border};
        selection-background-color: {sel_bg};
        selection-color: {text};
    }}
    """


class StatusDotWidget(QtWidgets.QWidget):
    """Crisp circular connection indicator with a subtle soft outer halo."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._color = QtGui.QColor(GREY)
        self.setFixedSize(18, 18)

    def set_color(self, hex_color: str) -> None:
        c = QtGui.QColor(hex_color)
        if c != self._color:
            self._color = c
            self.update()

    def paintEvent(self, event) -> None:
        p = QtGui.QPainter(self)
        p.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
        halo = QtGui.QColor(self._color)
        halo.setAlpha(60)
        p.setPen(QtCore.Qt.PenStyle.NoPen)
        p.setBrush(halo)
        p.drawEllipse(QtCore.QRectF(1, 1, 16, 16))
        p.setBrush(self._color)
        p.drawEllipse(QtCore.QRectF(4, 4, 10, 10))


class LevelMeterWidget(QtWidgets.QWidget):
    """Smooth gradient dBFS meter with peak-hold indicator and scale ticks."""

    def __init__(self, dark: bool, parent=None):
        super().__init__(parent)
        self._dark = dark
        self._rms_db = METER_FLOOR_DB
        self._peak_db = METER_FLOOR_DB
        self._muted = False
        self.setMinimumHeight(18)
        self.setMaximumHeight(18)

    def update_level(self, peak: float, rms: float, muted: bool, dt_s: float) -> None:
        decay = 22.0 * dt_s
        self._rms_db = max(_to_db(rms), self._rms_db - decay)
        self._peak_db = max(_to_db(peak), self._peak_db - decay * 0.45)
        self._muted = muted
        self.update()

    def paintEvent(self, event) -> None:
        p = QtGui.QPainter(self)
        p.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
        w, h = self.width(), self.height()
        rect = QtCore.QRectF(0, 0, w, h)
        radius = h / 2.0

        track = QtGui.QColor("#0F1319" if self._dark else "#E2E8F0")
        p.setPen(QtCore.Qt.PenStyle.NoPen)
        p.setBrush(track)
        p.drawRoundedRect(rect, radius, radius)

        def x_of(db: float) -> float:
            frac = max(0.0, min(1.0, (db - METER_FLOOR_DB) / -METER_FLOOR_DB))
            return w * frac

        clip_path = QtGui.QPainterPath()
        clip_path.addRoundedRect(rect, radius, radius)
        p.setClipPath(clip_path)

        rms_w = x_of(self._rms_db)
        if rms_w > 0.5:
            if self._muted:
                p.setBrush(QtGui.QColor("#64748B"))
            else:
                grad = QtGui.QLinearGradient(0, 0, w, 0)
                grad.setColorAt(0.0, QtGui.QColor("#0D9488"))
                grad.setColorAt(0.65, QtGui.QColor("#10B981"))
                grad.setColorAt(0.84, QtGui.QColor("#F59E0B"))
                grad.setColorAt(0.96, QtGui.QColor("#EF4444"))
                p.setBrush(grad)
            p.drawRect(QtCore.QRectF(0, 0, rms_w, h))

        peak_x = x_of(self._peak_db)
        if peak_x > 1.5:
            peak_color = QtGui.QColor("#CBD5E1" if self._muted else "#FFFFFF")
            p.setPen(QtGui.QPen(peak_color, 2))
            p.drawLine(QtCore.QPointF(peak_x, 2), QtCore.QPointF(peak_x, h - 2))

        tick_color = QtGui.QColor(255, 255, 255, 55) if self._dark else QtGui.QColor(15, 23, 42, 45)
        p.setPen(QtGui.QPen(tick_color, 1))
        for mark in (-48, -36, -24, -12, -6):
            tx = x_of(mark)
            p.drawLine(QtCore.QPointF(tx, h - 5), QtCore.QPointF(tx, h))


class _WinHotkeyFilter(QtCore.QAbstractNativeEventFilter):
    """Catches WM_HOTKEY on Windows without any polling or global keyboard hooks."""

    def __init__(self, on_trigger: Callable[[], None]):
        super().__init__()
        self._on_trigger = on_trigger

    def nativeEventFilter(self, event_type, message):
        if sys.platform == "win32" and event_type in (b"windows_generic_MSG", b"windows_dispatcher_MSG"):
            try:
                class _MSG(ctypes.Structure):
                    _fields_ = [
                        ("hwnd", ctypes.c_void_p),
                        ("message", ctypes.c_uint),
                        ("wParam", ctypes.c_size_t),
                        ("lParam", ctypes.c_ssize_t),
                        ("time", ctypes.c_uint),
                        ("pt_x", ctypes.c_long),
                        ("pt_y", ctypes.c_long),
                    ]
                msg = _MSG.from_address(int(message))
                if msg.message == WM_HOTKEY and msg.wParam == HOTKEY_ID:
                    self._on_trigger()
                    return True, 0
            except Exception:
                pass
        return False, 0


def _ensure_qapp() -> QtWidgets.QApplication:
    existing = QtWidgets.QApplication.instance()
    if isinstance(existing, QtWidgets.QApplication):
        return existing
    qapp = QtWidgets.QApplication(sys.argv or ["PocketMic"])
    qapp.setApplicationName("PocketMic Receiver")
    qapp.setQuitOnLastWindowClosed(False)
    return qapp


class App(QtCore.QObject):
    """Main desktop UI controller (window + native system tray + optional Windows mute hotkey)."""

    def __init__(self, receiver: Receiver, start_hidden: bool, duration: float = 0.0):
        super().__init__()
        self.receiver = receiver
        self.settings: Settings = receiver.settings
        self._events: "queue.Queue[str]" = queue.Queue()
        self._calls: "queue.Queue[Callable[[], None]]" = queue.Queue()
        self._worker = concurrent.futures.ThreadPoolExecutor(max_workers=1, thread_name_prefix="pocketmic-ui")
        self._quitting = False
        self._tick_count = 0
        self._muted = self.settings.muted
        self._tray_key: Optional[tuple] = None
        self._icon_cache: dict[str, QtGui.QIcon] = {}
        self._phone_ids: list[int] = []
        self._hotkey = GlobalHotkey()
        self._hotkey_filter: Optional[_WinHotkeyFilter] = None
        self._vmic_info = platform_virtual_mic_info()

        self._status_text = "Searching for your phone..."
        self._detail_text = ""
        self._stats_text = "Buffer - · Loss - · Underruns -"
        self._output_text = ""

        self.qapp = _ensure_qapp()
        self.qapp.setStyle("Fusion")
        self._dark = _is_dark_mode(self.qapp)
        _apply_palette(self.qapp, self._dark)
        self.qapp.setStyleSheet(_build_stylesheet(self._dark))

        self.window = _MainWindow(self._on_close)
        self.window.setWindowTitle("PocketMic Receiver")
        self.window.setWindowIcon(self._icon_for(TEAL))
        self.window.setMinimumWidth(640)
        self._build_ui()

        self._gain_save_timer = QtCore.QTimer(self)
        self._gain_save_timer.setSingleShot(True)
        self._gain_save_timer.timeout.connect(self._commit_gain)

        self._tick_timer = QtCore.QTimer(self)
        self._tick_timer.setInterval(TICK_MS)
        self._tick_timer.timeout.connect(self._tick)

        self._copy_reset_timer = QtCore.QTimer(self)
        self._copy_reset_timer.setSingleShot(True)
        self._copy_reset_timer.timeout.connect(lambda: self._copy_diag_btn.setText("Copy Diagnostics"))

        self._setup_tray()
        self._setup_hotkey()

        if start_hidden:
            self.window.hide()
        else:
            self.show_window()

        if duration > 0:
            QtCore.QTimer.singleShot(int(duration * 1000), self.quit)

    # -- public inspectable state (for tests & scripting) ------------------------------------

    @property
    def status_text(self) -> str:
        return self._status_text

    @property
    def detail_text(self) -> str:
        return self._detail_text

    @property
    def stats_text(self) -> str:
        return self._stats_text

    @property
    def output_text(self) -> str:
        return self._output_text

    @property
    def phone_rows(self) -> list[list[str]]:
        rows = []
        for r in range(self._table.rowCount()):
            rows.append([self._table.item(r, c).text() if self._table.item(r, c) else "" for c in range(3)])
        return rows

    def _icon_for(self, color: str) -> QtGui.QIcon:
        icon = self._icon_cache.get(color)
        if icon is None:
            icon = _pil_to_qicon(make_icon(color, 64))
            self._icon_cache[color] = icon
        return icon

    # -- UI layout ---------------------------------------------------------------------------

    def _make_card(self, title: Optional[str] = None) -> tuple[QtWidgets.QFrame, QtWidgets.QVBoxLayout]:
        frame = QtWidgets.QFrame()
        frame.setProperty("card", True)
        layout = QtWidgets.QVBoxLayout(frame)
        layout.setContentsMargins(14, 12, 14, 12)
        layout.setSpacing(8)
        if title:
            lbl = QtWidgets.QLabel(title.upper())
            lbl.setProperty("role", "section")
            layout.addWidget(lbl)
        return frame, layout

    def _build_ui(self) -> None:
        root = QtWidgets.QWidget()
        root.setObjectName("rootWidget")
        outer = QtWidgets.QVBoxLayout(root)
        outer.setContentsMargins(14, 14, 14, 12)
        outer.setSpacing(10)

        # 1. Hero status card
        hero, hero_l = self._make_card()
        top_row = QtWidgets.QHBoxLayout()
        top_row.setSpacing(10)
        self._dot = StatusDotWidget()
        top_row.addWidget(self._dot, 0, QtCore.Qt.AlignmentFlag.AlignVCenter)
        title_col = QtWidgets.QVBoxLayout()
        title_col.setSpacing(2)
        self._status_lbl = QtWidgets.QLabel(self._status_text)
        self._status_lbl.setProperty("role", "title")
        self._detail_lbl = QtWidgets.QLabel("")
        self._detail_lbl.setProperty("role", "muted")
        self._detail_lbl.setWordWrap(True)
        title_col.addWidget(self._status_lbl)
        title_col.addWidget(self._detail_lbl)
        top_row.addLayout(title_col, 1)

        self._mute_btn = QtWidgets.QPushButton("Mute")
        self._mute_btn.setObjectName("muteBtn")
        self._mute_btn.setCheckable(True)
        self._mute_btn.setChecked(self._muted)
        self._mute_btn.setText("Muted" if self._muted else "Mute")
        self._mute_btn.clicked.connect(lambda checked: self.set_muted(checked))
        top_row.addWidget(self._mute_btn, 0, QtCore.Qt.AlignmentFlag.AlignVCenter)
        hero_l.addLayout(top_row)

        self._meter = LevelMeterWidget(self._dark)
        hero_l.addWidget(self._meter)
        self._stats_lbl = QtWidgets.QLabel(self._stats_text)
        self._stats_lbl.setProperty("role", "stats")
        hero_l.addWidget(self._stats_lbl)
        outer.addWidget(hero)

        # 2. Connection card
        conn, conn_l = self._make_card("Connection")
        self._table = QtWidgets.QTableWidget(0, 3)
        self._table.setHorizontalHeaderLabels(["Phone", "IP Address", "State"])
        self._table.verticalHeader().setVisible(False)
        self._table.setSelectionBehavior(QtWidgets.QAbstractItemView.SelectionBehavior.SelectRows)
        self._table.setSelectionMode(QtWidgets.QAbstractItemView.SelectionMode.SingleSelection)
        self._table.setEditTriggers(QtWidgets.QAbstractItemView.EditTrigger.NoEditTriggers)
        self._table.setShowGrid(False)
        self._table.setFixedHeight(104)
        header = self._table.horizontalHeader()
        header.setSectionResizeMode(0, QtWidgets.QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(1, QtWidgets.QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(2, QtWidgets.QHeaderView.ResizeMode.ResizeToContents)
        self._table.itemDoubleClicked.connect(lambda _: self._connect_selected())
        conn_l.addWidget(self._table)

        btn_row = QtWidgets.QHBoxLayout()
        btn_row.setSpacing(6)
        connect_btn = QtWidgets.QPushButton("Connect")
        connect_btn.setProperty("accent", True)
        connect_btn.clicked.connect(self._connect_selected)
        disconnect_btn = QtWidgets.QPushButton("Disconnect")
        disconnect_btn.clicked.connect(self.receiver.disconnect)
        self._usb_btn = QtWidgets.QPushButton("Connect USB")
        self._usb_btn.setToolTip("Connect directly over USB via ADB (USB tethering also auto-connects)")
        self._usb_btn.clicked.connect(self._connect_usb)
        self._auto_chk = QtWidgets.QCheckBox("Auto-connect")
        self._auto_chk.setChecked(self.settings.auto_connect)
        self._auto_chk.toggled.connect(self.receiver.set_auto_connect)
        btn_row.addWidget(connect_btn)
        btn_row.addWidget(disconnect_btn)
        btn_row.addWidget(self._usb_btn)
        btn_row.addStretch(1)
        btn_row.addWidget(self._auto_chk)
        conn_l.addLayout(btn_row)

        manual_row = QtWidgets.QHBoxLayout()
        manual_row.setSpacing(6)
        manual_row.addWidget(QtWidgets.QLabel("Phone IP:"))
        self._ip_edit = QtWidgets.QLineEdit(self.settings.manual_ip)
        self._ip_edit.setPlaceholderText("192.168.0.23 or IP:port")
        self._ip_edit.setMinimumWidth(180)
        self._ip_edit.returnPressed.connect(self._connect_ip)
        manual_row.addWidget(self._ip_edit, 1)
        manual_row.addWidget(QtWidgets.QLabel("Port:"))
        self._port_spin = QtWidgets.QSpinBox()
        self._port_spin.setRange(1024, 65535)
        self._port_spin.setValue(self.receiver.port)
        self._port_spin.setFixedWidth(88)
        self._port_spin.editingFinished.connect(self._on_port_changed)
        manual_row.addWidget(self._port_spin)
        connect_ip_btn = QtWidgets.QPushButton("Connect IP")
        connect_ip_btn.clicked.connect(self._connect_ip)
        manual_row.addWidget(connect_ip_btn)
        conn_l.addLayout(manual_row)
        outer.addWidget(conn)

        # 3. Audio & Voice card
        audio, audio_l = self._make_card("Audio & Voice")
        dev_row = QtWidgets.QHBoxLayout()
        dev_row.setSpacing(6)
        dev_row.addWidget(QtWidgets.QLabel("Output:"))
        self._device_box = QtWidgets.QComboBox()
        self._device_box.addItem(self.receiver.device)
        self._device_box.activated.connect(self._on_device_selected)
        dev_row.addWidget(self._device_box, 1)
        refresh_btn = QtWidgets.QPushButton("Refresh")
        refresh_btn.clicked.connect(lambda: self._refresh_devices(retry=True))
        dev_row.addWidget(refresh_btn)
        audio_l.addLayout(dev_row)

        hint_lbl = QtWidgets.QLabel(self._vmic_info.mic_hint)
        hint_lbl.setProperty("role", "muted")
        hint_lbl.setWordWrap(True)
        audio_l.addWidget(hint_lbl)

        self._cable_row = QtWidgets.QWidget()
        cable_l = QtWidgets.QHBoxLayout(self._cable_row)
        cable_l.setContentsMargins(0, 0, 0, 0)
        cable_l.setSpacing(8)
        self._cable_lbl = QtWidgets.QLabel(self._vmic_info.missing_message)
        self._cable_lbl.setProperty("role", "warning")
        self._cable_lbl.setWordWrap(True)
        cable_l.addWidget(self._cable_lbl, 1)
        if self._vmic_info.can_create_in_app:
            create_btn = QtWidgets.QPushButton("Create Virtual Mic")
            create_btn.setProperty("accent", True)
            create_btn.clicked.connect(self._create_linux_virtual_mic)
            cable_l.addWidget(create_btn)
        elif self._vmic_info.download_url:
            dl_btn = QtWidgets.QPushButton("Download")
            dl_btn.clicked.connect(lambda: webbrowser.open(self._vmic_info.download_url))
            cable_l.addWidget(dl_btn)
        self._cable_row.hide()
        audio_l.addWidget(self._cable_row)

        self._output_lbl = QtWidgets.QLabel("")
        self._output_lbl.setProperty("role", "muted")
        self._output_lbl.setWordWrap(True)
        audio_l.addWidget(self._output_lbl)

        # Latency segmented control + Gain row
        lat_row = QtWidgets.QHBoxLayout()
        lat_row.setSpacing(6)
        lat_row.addWidget(QtWidgets.QLabel("Latency:"))
        self._latency_group = QtWidgets.QButtonGroup(self)
        self._latency_buttons: dict[str, QtWidgets.QPushButton] = {}
        for key in ("low", "normal", "high"):
            btn = QtWidgets.QPushButton(f"{key.capitalize()} ({LATENCY_PRESETS_MS[key]} ms)")
            btn.setProperty("segment", True)
            btn.setCheckable(True)
            btn.setChecked(self.receiver.latency == key)
            btn.clicked.connect(lambda _=False, k=key: self.receiver.set_latency(k))
            self._latency_group.addButton(btn)
            self._latency_buttons[key] = btn
            lat_row.addWidget(btn)
        lat_row.addStretch(1)
        audio_l.addLayout(lat_row)

        gain_row = QtWidgets.QHBoxLayout()
        gain_row.setSpacing(8)
        gain_row.addWidget(QtWidgets.QLabel("Gain:"))
        self._gain_slider = QtWidgets.QSlider(QtCore.Qt.Orientation.Horizontal)
        self._gain_slider.setRange(0, MAX_GAIN_PERCENT)
        self._gain_slider.setValue(self.settings.gain_percent)
        self._gain_slider.valueChanged.connect(self._on_gain)
        gain_row.addWidget(self._gain_slider, 1)
        self._gain_lbl = QtWidgets.QLabel(f"{self.settings.gain_percent}%")
        self._gain_lbl.setFixedWidth(44)
        self._gain_lbl.setAlignment(QtCore.Qt.AlignmentFlag.AlignRight | QtCore.Qt.AlignmentFlag.AlignVCenter)
        gain_row.addWidget(self._gain_lbl)
        self._reset_gain_btn = QtWidgets.QPushButton("Reset")
        self._reset_gain_btn.setToolTip("Reset gain to 100%")
        self._reset_gain_btn.setEnabled(self.settings.gain_percent != 100)
        self._reset_gain_btn.clicked.connect(lambda: self._gain_slider.setValue(100))
        gain_row.addWidget(self._reset_gain_btn)
        audio_l.addLayout(gain_row)

        # Voice processing row (WebRTC APM)
        dsp_row = QtWidgets.QHBoxLayout()
        dsp_row.setSpacing(10)
        dsp_row.addWidget(QtWidgets.QLabel("Noise suppression:"))
        self._ns_box = QtWidgets.QComboBox()
        self._ns_box.setMinimumWidth(145)
        for key in NOISE_SUPPRESSION_LEVELS:
            self._ns_box.addItem(NS_LABELS[key], key)
        idx = self._ns_box.findData(self.settings.noise_suppression)
        if idx >= 0:
            self._ns_box.setCurrentIndex(idx)
        self._ns_box.currentIndexChanged.connect(self._on_dsp_changed)
        dsp_row.addWidget(self._ns_box)

        self._hpf_chk = QtWidgets.QCheckBox("Rumble filter (80 Hz)")
        self._hpf_chk.setChecked(self.settings.high_pass_filter)
        self._hpf_chk.toggled.connect(self._on_dsp_changed)
        dsp_row.addWidget(self._hpf_chk)

        self._agc_chk = QtWidgets.QCheckBox("Auto gain")
        self._agc_chk.setChecked(self.settings.auto_gain)
        self._agc_chk.toggled.connect(self._on_dsp_changed)
        dsp_row.addWidget(self._agc_chk)
        dsp_row.addStretch(1)
        if not dsp.available():
            for w in (self._ns_box, self._hpf_chk, self._agc_chk):
                w.setEnabled(False)
                w.setToolTip("Install pywebrtc-audio to enable WebRTC voice processing.")
        audio_l.addLayout(dsp_row)
        outer.addWidget(audio)

        # 4. Preferences card
        prefs, prefs_l = self._make_card("Preferences")
        startup_row = QtWidgets.QHBoxLayout()
        startup_row.setSpacing(14)
        self._autostart_chk = QtWidgets.QCheckBox(autostart.platform_label())
        self._autostart_chk.clicked.connect(self._on_autostart)
        self._minimized_chk = QtWidgets.QCheckBox("Start minimized")
        self._minimized_chk.setChecked(self.settings.start_minimized)
        self._minimized_chk.toggled.connect(lambda v: self.receiver.update_settings(start_minimized=v))
        self._close_tray_chk = QtWidgets.QCheckBox("Hide to tray on close")
        self._close_tray_chk.setChecked(self.settings.close_to_tray)
        self._close_tray_chk.toggled.connect(lambda v: self.receiver.update_settings(close_to_tray=v))
        startup_row.addWidget(self._autostart_chk)
        startup_row.addWidget(self._minimized_chk)
        startup_row.addWidget(self._close_tray_chk)
        startup_row.addStretch(1)
        prefs_l.addLayout(startup_row)

        self._autostart_hint = QtWidgets.QLabel("")
        self._autostart_hint.setProperty("role", "warning")
        self._autostart_hint.setWordWrap(True)
        self._autostart_hint.hide()
        prefs_l.addWidget(self._autostart_hint)
        self._show_autostart(autostart.state())

        if hotkey_supported():
            hk_row = QtWidgets.QHBoxLayout()
            hk_row.setSpacing(8)
            hk_row.addWidget(QtWidgets.QLabel("Global mute hotkey (optional):"))
            self._hotkey_box = QtWidgets.QComboBox()
            self._hotkey_box.setMinimumWidth(145)
            for spec in PRESET_HOTKEYS:
                self._hotkey_box.addItem("Off" if not spec else spec, spec)
            if self.settings.mute_hotkey and self._hotkey_box.findData(self.settings.mute_hotkey) < 0:
                self._hotkey_box.addItem(self.settings.mute_hotkey, self.settings.mute_hotkey)
            hk_idx = self._hotkey_box.findData(self.settings.mute_hotkey)
            self._hotkey_box.setCurrentIndex(max(0, hk_idx))
            self._hotkey_box.currentIndexChanged.connect(self._on_hotkey_changed)
            hk_row.addWidget(self._hotkey_box)
            self._hotkey_err = QtWidgets.QLabel("")
            self._hotkey_err.setProperty("role", "warning")
            self._hotkey_err.hide()
            hk_row.addWidget(self._hotkey_err)
            hk_row.addStretch(1)
            prefs_l.addLayout(hk_row)
        else:
            self._hotkey_box = None
            self._hotkey_err = None
        outer.addWidget(prefs)

        # 5. Footer bar
        footer = QtWidgets.QHBoxLayout()
        ver_lbl = QtWidgets.QLabel(f"PocketMic Receiver {__version__}")
        ver_lbl.setProperty("role", "muted")
        footer.addWidget(ver_lbl)
        footer.addStretch(1)
        self._copy_diag_btn = QtWidgets.QPushButton("Copy Diagnostics")
        self._copy_diag_btn.clicked.connect(self._copy_diagnostics)
        footer.addWidget(self._copy_diag_btn)
        outer.addLayout(footer)

        self.window.setCentralWidget(root)
        self.window.adjustSize()

    def _setup_tray(self) -> None:
        self._tray: Optional[QtWidgets.QSystemTrayIcon] = None
        if not QtWidgets.QSystemTrayIcon.isSystemTrayAvailable():
            return
        tray = QtWidgets.QSystemTrayIcon(self._icon_for(GREY), self.window)
        tray.setToolTip("PocketMic")
        menu = QtWidgets.QMenu()
        open_act = menu.addAction("Open PocketMic")
        open_act.triggered.connect(self.show_window)
        self._tray_mute_act = menu.addAction("Mute")
        self._tray_mute_act.setCheckable(True)
        self._tray_mute_act.setChecked(self._muted)
        self._tray_mute_act.triggered.connect(lambda checked: self.set_muted(checked))
        disc_act = menu.addAction("Disconnect")
        disc_act.triggered.connect(self.receiver.disconnect)
        menu.addSeparator()
        quit_act = menu.addAction("Quit")
        quit_act.triggered.connect(self.quit)
        tray.setContextMenu(menu)
        tray.activated.connect(self._on_tray_activated)
        tray.show()
        self._tray = tray

    def _setup_hotkey(self) -> None:
        if not hotkey_supported():
            return
        self._hotkey_filter = _WinHotkeyFilter(lambda: self.set_muted(not self._muted))
        self.qapp.installNativeEventFilter(self._hotkey_filter)
        if self.settings.mute_hotkey:
            ok, err = self._hotkey.register(int(self.window.winId()), self.settings.mute_hotkey)
            if not ok and self._hotkey_err is not None:
                self._hotkey_err.setText(err)
                self._hotkey_err.show()

    # -- lifecycle ---------------------------------------------------------------------------

    def run(self) -> None:
        self.receiver.start()
        self._refresh_devices()
        self._refresh_status()
        self._refresh_phones()
        self._tick_timer.start()
        self.qapp.exec()

    def on_receiver_event(self, kind: str) -> None:
        """Called from any background thread."""
        self._events.put(kind)

    def _tick(self) -> None:
        if self._quitting:
            return
        try:
            kinds = set()
            while True:
                try:
                    kinds.add(self._events.get_nowait())
                except queue.Empty:
                    break
            while True:
                try:
                    self._calls.get_nowait()()
                except queue.Empty:
                    break
            if self._quitting:
                return
            if "phones" in kinds:
                self._refresh_phones()
            if kinds & {"status", "output", "phones"}:
                self._refresh_status()
            peak, rms = self.receiver.engine.read_meter()
            if self.window.isVisible():
                self._meter.update_level(peak, rms, self._muted, TICK_MS / 1000.0)
            self._tick_count += 1
            if self._tick_count % STATS_EVERY_TICKS == 0:
                self._refresh_stats()
                self._refresh_status()
        except Exception:
            log.exception("UI refresh failed")

    # -- status & display --------------------------------------------------------------------

    def _phone_is_busy(self, st: NetStatus) -> bool:
        phones = self.receiver.net.phones()
        busy = [ph for ph in phones if ph.state is PhoneState.BUSY]
        return bool(busy) and (st.notice is Notice.BUSY or len(phones) == 1
                               or any(ph.phone_id == st.last_phone_id for ph in busy))

    def _phone_waiting_for_user(self, st: NetStatus) -> Optional[Phone]:
        phones = self.receiver.net.phones()
        ready = [ph for ph in phones if ph.state in (PhoneState.READY, PhoneState.STREAMING)]
        if st.link is not Link.SEARCHING or not ready:
            return None
        if (not st.auto_connect or st.notice is Notice.USER_DISCONNECTED
                or (st.last_phone_id and all(ph.phone_id != st.last_phone_id for ph in phones))):
            return ready[0]
        return None

    def _refresh_status(self) -> None:
        st = self.receiver.net.status()
        out = self.receiver.output_status
        stats = self.receiver.engine.stats()
        via = " · USB" if st.transport == "tcp" else ""

        if out.state == "error":
            colour, text = "red", "Output device error"
            detail = f"{out.message}. PocketMic keeps retrying; click Refresh to retry now."
        elif st.link is Link.CONNECTED and st.phone is not None:
            colour = "green"
            text = f"Connected to {st.phone.name} ({st.phone.ip}{via})"
            if self._muted:
                detail = "Muted on this PC: apps hear silence. Click Muted to resume."
            elif stats.phone_muted:
                detail = "The phone has muted its microphone."
            else:
                detail = "Streaming over USB." if st.transport == "tcp" else "Streaming."
        elif st.link is Link.CONNECTING and st.phone is not None:
            colour = "amber"
            text = f"Connecting to {st.phone.name}..."
            detail = f"{st.phone.ip}:{st.phone.port}{via}"
        elif self._phone_is_busy(st):
            colour, text = "amber", "Phone busy"
            detail = ("The phone is streaming to another PC. Disconnect it there, "
                      "or stop and start PocketMic on the phone.")
        elif st.notice is Notice.MIC_UNAVAILABLE:
            colour, text = "red", "Phone microphone unavailable"
            detail = "Another app may be using the microphone on the phone, or permission was denied."
        elif (waiting := self._phone_waiting_for_user(st)) is not None:
            colour, text = "amber", f"Found {waiting.name}"
            if st.notice is Notice.USER_DISCONNECTED:
                detail = SEARCH_DETAIL[Notice.USER_DISCONNECTED]
            elif not st.auto_connect:
                detail = "Select it and click Connect (auto-connect is switched off)."
            else:
                detail = ("This is not the phone this PC used last, so PocketMic will not connect on its own. "
                          "Select it and click Connect.")
        else:
            colour, text = "grey", "Searching for your phone..."
            detail = SEARCH_DETAIL.get(st.notice, SEARCH_DETAIL[Notice.NONE])

        self._status_text = text
        self._detail_text = detail
        self._output_text = f"Playing to {out.device}" if out.state == "running" else out.message
        self._status_lbl.setText(text)
        self._detail_lbl.setText(detail)
        self._dot.set_color(DOT_COLORS[colour])
        self._output_lbl.setText(self._output_text)
        self._update_tray(st, text)

    def _update_tray(self, st: NetStatus, text: str) -> None:
        if self._tray is None:
            return
        color = RED if self._muted else GREEN if st.link is Link.CONNECTED else GREY
        title = f"PocketMic - {text}" + (" (muted)" if self._muted else "")
        key = (color, title)
        if key == self._tray_key:
            return
        self._tray_key = key
        self._tray.setIcon(self._icon_for(color))
        self._tray.setToolTip(title[:127])

    def _refresh_phones(self) -> None:
        st = self.receiver.net.status()
        selected_id = None
        row = self._table.currentRow()
        if 0 <= row < len(self._phone_ids):
            selected_id = self._phone_ids[row]

        phones = self.receiver.net.phones()
        self._phone_ids = [ph.phone_id for ph in phones]
        self._table.setRowCount(len(phones))
        for i, ph in enumerate(phones):
            state = STATE_TEXT[ph.state]
            if st.link is Link.CONNECTED and st.phone is not None and ph.same_as(st.phone):
                state = "Connected"
            for col, value in enumerate((ph.name, ph.ip, state)):
                self._table.setItem(i, col, QtWidgets.QTableWidgetItem(value))
            if ph.phone_id == selected_id:
                self._table.selectRow(i)

    def _refresh_stats(self) -> None:
        s = self.receiver.engine.stats()
        if not s.active:
            text = f"Buffer - (target {s.target_ms} ms) · Loss - · Underruns -"
        else:
            text = (f"Buffer {s.buffer_ms:.0f} ms (target {s.target_ms}) · "
                    f"Loss {s.loss_permille / 10:.1f}% · Underruns {s.underruns} · "
                    f"Late {s.late} · Drift {s.drift_ppm:+.0f} ppm")
        self._stats_text = text
        self._stats_lbl.setText(text)

    # -- user actions ------------------------------------------------------------------------

    def _connect_selected(self) -> None:
        row = self._table.currentRow()
        phones = self.receiver.net.phones()
        if 0 <= row < len(self._phone_ids):
            self.receiver.connect_phone(self._phone_ids[row])
        elif len(phones) == 1:
            self.receiver.connect_phone(phones[0].phone_id)
        elif phones:
            QtWidgets.QMessageBox.information(self.window, "PocketMic", "Select a phone in the list first.")
        else:
            QtWidgets.QMessageBox.information(
                self.window, "PocketMic",
                "No phone found yet. Tap Start in the phone app, enter its IP address, or click Connect USB.",
            )

    def _connect_ip(self) -> None:
        try:
            self.receiver.connect_ip(self._ip_edit.text())
        except ValueError:
            QtWidgets.QMessageBox.critical(
                self.window, "PocketMic",
                "Enter a valid IPv4 address (for example 192.168.0.23 or 192.168.0.23:50505).",
            )
        else:
            self._port_spin.setValue(self.receiver.port)

    def _connect_usb(self) -> None:
        self._usb_btn.setEnabled(False)
        self._usb_btn.setText("Connecting USB...")

        def work():
            err = ""
            try:
                self.receiver.connect_usb()
            except Exception as exc:
                err = str(exc)

            def done():
                self._usb_btn.setEnabled(True)
                self._usb_btn.setText("Connect USB")
                if err:
                    QtWidgets.QMessageBox.information(self.window, "Connect USB", err)

            self._calls.put(done)

        self._worker.submit(work)

    def _on_port_changed(self) -> None:
        port = int(self._port_spin.value())
        if port != self.receiver.port:
            self.receiver.set_port(port)

    def _refresh_devices(self, retry: bool = False) -> None:
        def load():
            try:
                names = device_choices(list_output_devices())
            except Exception as exc:
                log.warning("Could not list output devices: %s", exc)
                names = []
            self._calls.put(lambda: self._show_devices(names))
            if retry:
                self.receiver.retry_output()
        self._worker.submit(load)

    def _show_devices(self, names: list[str]) -> None:
        current = self.receiver.device
        if not any(name_matches(current, n) for n in names):
            names = [current] + names
        self._device_box.blockSignals(True)
        self._device_box.clear()
        self._device_box.addItems(names)
        match = next((n for n in names if name_matches(current, n)), current)
        self._device_box.setCurrentText(match)
        self._device_box.blockSignals(False)
        if any(name_matches(DEFAULT_DEVICE, n) for n in names):
            self._cable_row.hide()
        else:
            self._cable_row.show()

    def _on_device_selected(self) -> None:
        name = self._device_box.currentText()
        self._worker.submit(self.receiver.set_output_device, name)

    def _create_linux_virtual_mic(self) -> None:
        ok, msg = create_linux_virtual_mic()
        if ok:
            self._refresh_devices(retry=True)
            QtWidgets.QMessageBox.information(self.window, "PocketMic", msg)
        else:
            QtWidgets.QMessageBox.warning(self.window, "PocketMic", msg)

    def _on_gain(self, percent: int) -> None:
        self._gain_lbl.setText(f"{percent}%")
        self._reset_gain_btn.setEnabled(percent != 100)
        self.receiver.set_gain(percent, save=False)
        self._gain_save_timer.start(GAIN_SAVE_DELAY_MS)

    def _commit_gain(self) -> None:
        self.receiver.set_gain(self._gain_slider.value(), save=True)

    def _on_dsp_changed(self) -> None:
        ns = self._ns_box.currentData()
        hpf = self._hpf_chk.isChecked()
        agc = self._agc_chk.isChecked()
        self.receiver.set_voice_processing(noise_suppression=ns, high_pass_filter=hpf, auto_gain=agc)

    def set_muted(self, muted: bool) -> None:
        self._muted = bool(muted)
        self._mute_btn.blockSignals(True)
        self._mute_btn.setChecked(self._muted)
        self._mute_btn.setText("Muted" if self._muted else "Mute")
        self._mute_btn.blockSignals(False)
        if self._tray is not None:
            self._tray_mute_act.blockSignals(True)
            self._tray_mute_act.setChecked(self._muted)
            self._tray_mute_act.blockSignals(False)
        self.receiver.set_muted(self._muted)
        self._refresh_status()

    def _on_autostart(self) -> None:
        wanted = self._autostart_chk.isChecked()
        try:
            autostart.set_enabled(wanted)
        except OSError as exc:
            QtWidgets.QMessageBox.critical(self.window, "PocketMic", f"Could not update startup setting:\n{exc}")
        else:
            self.receiver.update_settings(start_with_windows=wanted)
        self._show_autostart(autostart.state())

    def _show_autostart(self, state: Autostart) -> None:
        self._autostart_chk.setChecked(state in (Autostart.ON, Autostart.DISABLED))
        hint = AUTOSTART_HINT.get(state, "")
        self._autostart_hint.setText(hint)
        self._autostart_hint.setVisible(bool(hint))

    def _on_hotkey_changed(self) -> None:
        if self._hotkey_box is None or self._hotkey_err is None:
            return
        spec = str(self._hotkey_box.currentData() or "")
        ok, err = self._hotkey.register(int(self.window.winId()), spec)
        if ok:
            self._hotkey_err.hide()
            self.receiver.update_settings(mute_hotkey=spec)
        else:
            self._hotkey_err.setText(err)
            self._hotkey_err.show()

    def _copy_diagnostics(self) -> None:
        text = format_diagnostics(self.receiver, self.receiver.settings_file)
        QtWidgets.QApplication.clipboard().setText(text)
        self._copy_diag_btn.setText("Copied!")
        self._copy_reset_timer.start(2000)

    def _on_tray_activated(self, reason: QtWidgets.QSystemTrayIcon.ActivationReason) -> None:
        if reason in (
            QtWidgets.QSystemTrayIcon.ActivationReason.Trigger,
            QtWidgets.QSystemTrayIcon.ActivationReason.DoubleClick,
        ):
            self.show_window()

    def show_window(self) -> None:
        self.window.showNormal()
        _apply_windows_titlebar_theme(int(self.window.winId()), self._dark)
        self.window.raise_()
        self.window.activateWindow()

    def _on_close(self) -> bool:
        """Returns True if the window should actually close, False if hidden to tray."""
        if not self._quitting and self._close_tray_chk.isChecked() and self._tray is not None:
            self.window.hide()
            return False
        self.quit()
        return True

    def quit(self) -> None:
        if self._quitting:
            return
        self._quitting = True
        log.info("Quitting")
        self._tick_timer.stop()
        if self._gain_save_timer.isActive():
            self._gain_save_timer.stop()
            self.receiver.set_gain(self._gain_slider.value(), save=True)
        self._hotkey.unregister()
        if self._hotkey_filter is not None:
            self.qapp.removeNativeEventFilter(self._hotkey_filter)
            self._hotkey_filter = None
        self.window.hide()
        self._worker.shutdown(wait=True, cancel_futures=True)
        self.receiver.stop()
        if self._tray is not None:
            self._tray.hide()
        self.window.close()
        self.qapp.quit()


class _MainWindow(QtWidgets.QMainWindow):
    def __init__(self, on_close: Callable[[], bool]):
        super().__init__()
        self._on_close = on_close

    def closeEvent(self, event: QtGui.QCloseEvent) -> None:
        if self._on_close():
            event.accept()
        else:
            event.ignore()


def show_already_running() -> None:
    _ensure_qapp()
    QtWidgets.QMessageBox.information(
        None, "PocketMic",
        "PocketMic is already running.\n\nLook for its microphone icon in the system tray.",
    )


def run_gui(receiver: Receiver, start_hidden: bool, duration: float = 0.0) -> None:
    app = App(receiver, start_hidden=start_hidden, duration=duration)
    receiver.on_event = app.on_receiver_event
    app.run()
