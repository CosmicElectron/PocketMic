"""Platform virtual-microphone guidance and one-click Linux PipeWire/PulseAudio virtual mic setup."""

from __future__ import annotations

import shutil
import subprocess
import sys
from dataclasses import dataclass
from typing import Optional

VB_CABLE_URL = "https://vb-audio.com/Cable/"
BLACKHOLE_URL = "https://existential.audio/blackhole/"


@dataclass(frozen=True)
class VirtualMicInfo:
    mic_hint: str
    missing_message: str
    download_url: Optional[str] = None
    can_create_in_app: bool = False


def platform_virtual_mic_info(platform: str = sys.platform) -> VirtualMicInfo:
    if platform == "win32":
        return VirtualMicInfo(
            mic_hint="In Discord, Zoom, OBS, or Windows Sound settings, choose CABLE Output (VB-Audio Virtual Cable) as your microphone.",
            missing_message="VB-Audio Virtual Cable was not found. Click to download and install it, then click Refresh.",
            download_url=VB_CABLE_URL,
            can_create_in_app=False,
        )
    if platform == "darwin":
        return VirtualMicInfo(
            mic_hint="In Discord, Zoom, OBS, or macOS Sound settings, choose BlackHole 2ch as your microphone.",
            missing_message="BlackHole virtual audio device was not found. Click to download it, install it, then click Refresh.",
            download_url=BLACKHOLE_URL,
            can_create_in_app=False,
        )
    return VirtualMicInfo(
        mic_hint="In Discord, Zoom, OBS, or Sound settings, choose PocketMic Microphone (or Monitor of PocketMic) as your microphone.",
        missing_message="No PocketMic virtual audio device found. Click Create Virtual Mic to add one in PipeWire / PulseAudio.",
        download_url=None,
        can_create_in_app=True,
    )


def create_linux_virtual_mic() -> tuple[bool, str]:
    """Create a PipeWire/PulseAudio null sink + remapped mic source named PocketMic."""
    if not sys.platform.startswith("linux"):
        return False, "Creating a virtual mic via pactl is only supported on Linux."
    pactl = shutil.which("pactl")
    if not pactl:
        return False, "pactl was not found. Install pulseaudio-utils or pipewire-pulse."

    # Check if pocketmic_sink already exists to stay idempotent.
    try:
        listed = subprocess.run([pactl, "list", "short", "sinks"], capture_output=True, text=True, timeout=5)
    except (OSError, subprocess.SubprocessError) as exc:
        return False, f"Could not query audio server: {exc}"
    if listed.returncode != 0:
        return False, listed.stderr.strip() or "Could not reach PipeWire / PulseAudio."

    if "pocketmic_sink" not in listed.stdout:
        sink = subprocess.run(
            [
                pactl, "load-module", "module-null-sink",
                "sink_name=pocketmic_sink",
                "sink_properties=device.description=PocketMic",
                "rate=48000", "channels=2",
            ],
            capture_output=True, text=True, timeout=5,
        )
        if sink.returncode != 0:
            return False, sink.stderr.strip() or "Failed to create PocketMic virtual sink."

    sources = subprocess.run([pactl, "list", "short", "sources"], capture_output=True, text=True, timeout=5)
    if "pocketmic_mic" not in sources.stdout:
        subprocess.run(
            [
                pactl, "load-module", "module-remap-source",
                "master=pocketmic_sink.monitor",
                "source_name=pocketmic_mic",
                "source_properties=device.description=PocketMic_Microphone",
            ],
            capture_output=True, text=True, timeout=5,
        )
    return True, "Created PocketMic virtual audio sink and microphone."
