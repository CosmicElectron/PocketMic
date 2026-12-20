"""GUI tests: the real PySide6 window and tray icon, a null output and the simulator on an ephemeral port."""

import os
import subprocess
import sys

from PySide6 import QtCore, QtWidgets

from conftest import PC_DIR
from pocketmic import settings as settings_mod
from pocketmic.app import App
from pocketmic.receiver import Overrides, Receiver
from tools.fake_phone import FakePhone


def _run_app(receiver, steps):
    """Run the real PySide6 App (hidden) and execute each (delay_ms, fn) on the Qt main thread."""
    app = App(receiver, start_hidden=True)
    receiver.on_event = app.on_receiver_event
    timers = []

    def schedule():
        for delay, fn in steps:
            t = QtCore.QTimer(app)
            t.setSingleShot(True)
            t.timeout.connect(lambda fn=fn: fn(app))
            t.start(delay)
            timers.append(t)
        quit_timer = QtCore.QTimer(app)
        quit_timer.setSingleShot(True)
        quit_timer.timeout.connect(app.quit)
        quit_timer.start(max(d for d, _ in steps) + 150)
        timers.append(quit_timer)

    QtCore.QTimer.singleShot(0, schedule)
    app.run()
    return app


def test_gui_shows_the_connection_and_quits_cleanly(isolated_settings):
    phone = FakePhone(port=0, host="127.0.0.1", name="GUI Phone").start()
    try:
        receiver = Receiver(settings_mod.load(), isolated_settings,
                            Overrides(device="null", phone_ip="127.0.0.1", port=phone.port))
        seen = {}

        def inspect(app):
            seen["status"] = app.status_text
            seen["stats"] = app.stats_text
            seen["rows"] = app.phone_rows
            seen["output"] = app.output_text

        _run_app(receiver, [(1000, lambda app: app.show_window()), (2200, inspect)])

        assert seen["status"] == "Connected to GUI Phone (127.0.0.1)"
        assert seen["rows"] == [["GUI Phone", "127.0.0.1", "Connected"]]
        assert seen["stats"].startswith("Buffer ") and "Underruns 0" in seen["stats"]
        assert seen["output"].startswith("Playing to null output")
        assert phone.byes_received == 1
    finally:
        phone.stop()


def test_status_says_which_phone_to_connect_when_auto_connect_will_not(isolated_settings):
    phone = FakePhone(port=0, host="127.0.0.1", name="New Phone").start()
    try:
        cfg = settings_mod.load()
        cfg.manual_ip, cfg.port = "127.0.0.1", phone.port
        cfg.last_phone_id = 0x12345678                 # e.g. the phone app was reinstalled: a new phone_id
        receiver = Receiver(cfg, isolated_settings, Overrides(device="null"))
        seen = []

        def look(app):
            seen.append((app.status_text, app.detail_text, receiver.net.status().link.value))

        _run_app(receiver, [
            (1500, look),
            (1900, lambda app: receiver.set_auto_connect(False)),
            (2300, look),
            (2400, lambda app: app.show_window()),
            (2500, lambda app: app.show_window()),
            (2700, lambda app: seen.append(app.window.isVisible())),
        ])
        (status, detail, link), (status_off, detail_off, _), visible = seen
        assert link == "searching" and status == "Found New Phone"
        assert "not the phone this PC used last" in detail and "click Connect" in detail
        assert status_off == "Found New Phone" and "click Connect" in detail_off and "switched off" in detail_off
        assert visible is True                         # repeated tray clicks leave the window visible
    finally:
        phone.stop()


def test_pc_mute_is_shown_in_the_status(isolated_settings):
    phone = FakePhone(port=0, host="127.0.0.1", name="Muted Phone").start()
    try:
        receiver = Receiver(settings_mod.load(), isolated_settings,
                            Overrides(device="null", phone_ip="127.0.0.1", port=phone.port))
        seen = []
        _run_app(receiver, [
            (1500, lambda app: app.set_muted(True)),
            (1700, lambda app: seen.append((app.status_text, app.detail_text))),
            (1800, lambda app: app.set_muted(False)),
        ])
        status, detail = seen[0]
        assert status == "Connected to Muted Phone (127.0.0.1)"
        assert detail.startswith("Muted on this PC")
    finally:
        phone.stop()


def test_copy_diagnostics_puts_summary_on_clipboard(isolated_settings):
    receiver = Receiver(settings_mod.load(), isolated_settings, Overrides(device="null"))
    copied = []

    def copy(app):
        app._copy_diagnostics()
        copied.append(QtWidgets.QApplication.clipboard().text())

    _run_app(receiver, [(300, copy)])
    assert copied and "PocketMic Receiver" in copied[0]
    assert "WebRTC DSP available:" in copied[0]


def test_gui_with_a_real_output_device_starts_and_quits(isolated_settings):
    """The GUI lists devices while the output supervisor opens PortAudio: that must not crash."""
    phone = FakePhone(port=0, host="127.0.0.1", name="Device Phone").start()
    try:
        env = dict(os.environ, POCKETMIC_SETTINGS=str(isolated_settings))
        if not env.get("QT_QPA_PLATFORM") and sys.platform != "win32" and not env.get("DISPLAY"):
            env["QT_QPA_PLATFORM"] = "offscreen"
        proc = subprocess.run(
            [sys.executable, "-m", "pocketmic", "--minimized", "--device", "NoSuchDevice_PocketMicTest",
             "--port", str(phone.port), "--phone-ip", "127.0.0.1", "--duration", "4"],
            cwd=PC_DIR, env=env, capture_output=True, text=True, timeout=60)
        log_text = (isolated_settings.parent / "pocketmic.log").read_text(encoding="utf-8")
        assert proc.returncode == 0, log_text[-2000:]
        assert "PocketMic stopped" in log_text
        assert (
            'No output device matching "NoSuchDevice_PocketMicTest"' in log_text
            or "Audio output failed:" in log_text
        ), log_text[-2000:]
    finally:
        phone.stop()
