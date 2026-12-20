"""Tests for v1.1.0 enhancements: WebRTC DSP, framed TCP USB, IP:port, ADB, hotkeys, diagnostics, Linux/macOS."""

import socket
import struct
import threading
import time
from pathlib import Path

import numpy as np
import pytest

from conftest import wait_for
from pocketmic import diagnostics, dsp, hotkey, protocol as p, settings as settings_mod, usb, virtual_mic
from pocketmic.audio import AudioEngine
from pocketmic.net import Link, NetClient, parse_host_port
from pocketmic.output import OutputDevice, candidates, device_choices
from pocketmic.receiver import Overrides, Receiver


# -- WebRTC DSP ------------------------------------------------------------------------------

def test_voice_processor_bypasses_when_off():
    vp = dsp.VoiceProcessor(noise_suppression="off", high_pass_filter=False, auto_gain=False)
    assert not vp.enabled
    frame = np.linspace(-0.2, 0.2, 480, dtype=np.float32)
    out = vp.process(frame, 48000)
    assert out is frame


@pytest.mark.skipif(not dsp.available(), reason="pywebrtc-audio not installed")
def test_voice_processor_attenuates_background_noise_and_low_rumble():
    rng = np.random.default_rng(42)
    vp = dsp.VoiceProcessor(noise_suppression="high", high_pass_filter=True, auto_gain=False)
    assert vp.enabled
    noise = (0.08 * rng.standard_normal(96000)).astype(np.float32)
    outputs = [vp.process(noise[i:i + 480], 48000) for i in range(0, len(noise), 480)]
    tail = np.concatenate(outputs[-40:])
    assert np.all(np.isfinite(tail))
    assert np.sqrt(np.mean(tail ** 2)) < 0.4 * np.sqrt(np.mean(noise ** 2))


@pytest.mark.skipif(not dsp.available(), reason="pywebrtc-audio not installed")
def test_audio_engine_runs_webrtc_dsp_cleanly_at_runtime():
    engine = AudioEngine(latency_ms=40, noise_suppression="moderate", high_pass_filter=True, clock=lambda: 0.0)
    engine.set_output_rate(48000)
    engine.start_session(48000, 1, 480)
    n = np.arange(480)
    tone = (0.2 * 32767 * np.sin(2 * np.pi * 800 * n / 48000)).astype("<i2").tobytes()
    for seq in range(25):
        engine.push(seq, tone)
        out = engine.render(480)
        assert len(out) == 480 and np.all(np.isfinite(out))
    # Runtime toggle off and on again must never fail.
    engine.set_voice_processing(noise_suppression="off", high_pass_filter=False, auto_gain=False)
    assert np.all(np.isfinite(engine.render(480)))


# -- Host:port parsing & dynamic port --------------------------------------------------------

def test_parse_host_port():
    assert parse_host_port("192.168.1.10", 50505) == ("192.168.1.10", 50505)
    assert parse_host_port("192.168.1.10:51234", 50505) == ("192.168.1.10", 51234)
    for bad in ("", "not-an-ip", "192.168.1.10:0", "192.168.1.10:99999", "192.168.1.10:abc"):
        with pytest.raises(ValueError):
            parse_host_port(bad, 50505)


# -- Framed TCP USB transport ----------------------------------------------------------------

class FakeUsbTcpPhone:
    """Minimal framed-TCP phone simulator matching Android's UsbTcpBridge."""

    def __init__(self, name: str = "Pixel USB"):
        self.name = name
        self.phone_id = 0xCAFEBABE
        self.byes = 0
        self.keepalives = 0
        self._stop = threading.Event()
        self._server = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self._server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self._server.bind(("127.0.0.1", 0))
        self.port = self._server.getsockname()[1]
        self._server.listen(1)
        self._server.settimeout(0.2)
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()

    def stop(self):
        self._stop.set()
        self._server.close()
        self._thread.join(timeout=2)

    @staticmethod
    def _send_frame(conn: socket.socket, payload: bytes):
        conn.sendall(struct.pack("<H", len(payload)) + payload)

    @staticmethod
    def _recv_exact(conn: socket.socket, n: int) -> bytes:
        buf = bytearray()
        while len(buf) < n:
            chunk = conn.recv(n - len(buf))
            if not chunk:
                raise EOFError()
            buf.extend(chunk)
        return bytes(buf)

    def _run(self):
        while not self._stop.is_set():
            try:
                conn, _ = self._server.accept()
            except socket.timeout:
                continue
            except OSError:
                break
            conn.settimeout(0.1)
            session_id = 0
            seq = 0
            next_audio = time.monotonic()
            pcm = bytes(960)
            try:
                while not self._stop.is_set():
                    try:
                        hdr = self._recv_exact(conn, 2)
                        length = struct.unpack("<H", hdr)[0]
                        msg = p.decode(self._recv_exact(conn, length))
                        if isinstance(msg, p.Discover):
                            self._send_frame(conn, p.encode(p.Announce(
                                p.PhoneState.READY, 48000, 1, self.phone_id, self.name)))
                        elif isinstance(msg, p.Connect):
                            session_id = msg.session_id
                            self._send_frame(conn, p.encode(p.Accept(session_id, 48000, 1, 480)))
                        elif isinstance(msg, p.Keepalive):
                            self.keepalives += 1
                        elif isinstance(msg, p.Bye):
                            self.byes += 1
                            break
                    except socket.timeout:
                        pass
                    if session_id and time.monotonic() >= next_audio:
                        self._send_frame(conn, p.encode(p.Audio(session_id, seq, pcm, muted=False)))
                        seq += 1
                        next_audio += 0.01
            except (EOFError, OSError):
                pass
            finally:
                conn.close()


def test_net_client_streams_over_framed_tcp_usb():
    phone = FakeUsbTcpPhone("Pixel 9 USB")
    engine = AudioEngine(latency_ms=40)
    engine.set_output_rate(48000)
    client = NetClient(engine, pc_id=0x11223344, pc_name="TestPC", broadcast=False)
    try:
        client.start()
        client.connect_tcp("127.0.0.1", phone.port, label="USB")
        assert wait_for(lambda: client.status().link is Link.CONNECTED, 4.0)
        st = client.status()
        assert st.transport == "tcp"
        assert st.phone is not None and st.phone.name == "Pixel 9 USB"
        assert wait_for(lambda: engine.stats().received >= 20, 3.0)
        assert wait_for(lambda: phone.keepalives >= 1, 2.0)
        client.disconnect()
        assert wait_for(lambda: phone.byes == 1, 2.0)
        assert wait_for(lambda: client.status().link is Link.SEARCHING, 2.0)
    finally:
        client.stop()
        phone.stop()


# -- ADB parser, hotkeys, diagnostics, cross-platform output ---------------------------------

def test_adb_devices_parser():
    sample = (
        "List of devices attached\n"
        "3A121FDH20001A         device usb:1-2 product:tokay model:Pixel_9 device:tokay transport_id:1\n"
        "9876543210             unauthorized transport_id:2\n"
    )
    devices = usb.parse_devices_output(sample)
    assert len(devices) == 2
    assert devices[0] == usb.AdbDevice("3A121FDH20001A", "device", "Pixel 9")
    assert devices[1].state == "unauthorized"


def test_hotkey_parser():
    assert hotkey.parse_hotkey("") is None
    mods, vk = hotkey.parse_hotkey("Ctrl+Alt+M")
    assert (mods & hotkey.MOD_CONTROL) and (mods & hotkey.MOD_ALT) and (mods & hotkey.MOD_NOREPEAT)
    assert vk == ord("M")
    mods2, vk2 = hotkey.parse_hotkey("Pause")
    assert vk2 == 0x13 and (mods2 & hotkey.MOD_NOREPEAT)
    for bad in ("Ctrl+", "Ctrl+A+B", "Ctrl+NotAKey"):
        with pytest.raises(ValueError):
            hotkey.parse_hotkey(bad)


def test_diagnostics_redacts_home_directory(isolated_settings):
    log_path = isolated_settings.parent / "pocketmic.log"
    log_path.parent.mkdir(parents=True, exist_ok=True)
    log_path.write_text(f"2026-12-21 INFO started from {Path.home()}\\PocketMic\n", encoding="utf-8")
    rec = Receiver(settings_mod.load(), isolated_settings, Overrides(device="null"))
    text = diagnostics.format_diagnostics(rec, isolated_settings)
    assert "PocketMic Receiver" in text
    assert str(Path.home()) not in text
    assert "~\\PocketMic" in text or "~/PocketMic" in text


def test_cross_platform_output_api_ranking_and_virtual_mic_info():
    linux_devs = [
        OutputDevice(1, "PocketMic", "ALSA", 48000, 2),
        OutputDevice(2, "PocketMic", "PipeWire", 48000, 2),
        OutputDevice(3, "PocketMic", "PulseAudio", 48000, 2),
    ]
    assert [d.host_api for d in candidates(linux_devs, "PocketMic")] == ["PipeWire", "PulseAudio", "ALSA"]
    assert device_choices(linux_devs) == ["PocketMic"]

    mac_devs = [OutputDevice(1, "BlackHole 2ch", "Core Audio", 48000, 2)]
    assert candidates(mac_devs, "BlackHole")[0].name == "BlackHole 2ch"

    assert virtual_mic.platform_virtual_mic_info("win32").download_url is not None
    assert virtual_mic.platform_virtual_mic_info("darwin").download_url is not None
    assert virtual_mic.platform_virtual_mic_info("linux").can_create_in_app is True
