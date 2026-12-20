"""Optional real-time voice processing using WebRTC's Audio Processing Module (pywebrtc-audio).

Runs in C++ with the GIL released directly on 48 kHz mono 10 ms (480-sample) frames coming out of
the jitter buffer. Completely bypassed with zero overhead when all options are off, and degrades
gracefully if pywebrtc-audio is not installed.
"""

from __future__ import annotations

import logging
import threading
from typing import Optional

import numpy as np

from .settings import NOISE_SUPPRESSION_LEVELS

log = logging.getLogger(__name__)

try:
    from pywebrtc_audio import AudioProcessor as _WebRtcAudioProcessor
except Exception:  # ImportError or broken native wheel
    _WebRtcAudioProcessor = None

_NS_LEVEL_INDEX = {
    "low": 0,         # ~6 dB
    "moderate": 1,    # ~12 dB
    "high": 2,        # ~18 dB
    "very_high": 3,   # ~21 dB
}


def available() -> bool:
    """True when the WebRTC audio processing native library can be used."""
    return _WebRtcAudioProcessor is not None


class VoiceProcessor:
    """Thread-safe wrapper around WebRTC AudioProcessor (HPF + Noise Suppression + AGC2)."""

    def __init__(self, noise_suppression: str = "off", high_pass_filter: bool = False,
                 auto_gain: bool = False):
        self._lock = threading.Lock()
        self._noise_suppression = noise_suppression if noise_suppression in NOISE_SUPPRESSION_LEVELS else "off"
        self._high_pass_filter = bool(high_pass_filter)
        self._auto_gain = bool(auto_gain)
        self._version = 0
        self._reset_version = 0
        # Render-thread-only state (never touched outside process())
        self._ap: Optional[object] = None
        self._ap_key: Optional[tuple] = None
        self._applied_reset = 0

    @property
    def enabled(self) -> bool:
        with self._lock:
            return (available()
                    and (self._noise_suppression != "off" or self._high_pass_filter or self._auto_gain))

    def configure(self, *, noise_suppression: Optional[str] = None,
                  high_pass_filter: Optional[bool] = None,
                  auto_gain: Optional[bool] = None) -> None:
        with self._lock:
            if noise_suppression is not None and noise_suppression in NOISE_SUPPRESSION_LEVELS:
                self._noise_suppression = noise_suppression
            if high_pass_filter is not None:
                self._high_pass_filter = bool(high_pass_filter)
            if auto_gain is not None:
                self._auto_gain = bool(auto_gain)
            self._version += 1

    def reset(self) -> None:
        """Ask the render thread to clear DSP state before the next session."""
        with self._lock:
            self._reset_version += 1

    def process(self, frame: np.ndarray, sample_rate: int) -> np.ndarray:
        """Process one mono float32 frame at `sample_rate`. Never raises."""
        if _WebRtcAudioProcessor is None or len(frame) == 0:
            return frame
        with self._lock:
            ns = self._noise_suppression
            hpf = self._high_pass_filter
            agc = self._auto_gain
            reset_ver = self._reset_version
        if ns == "off" and not hpf and not agc:
            self._ap = None
            self._ap_key = None
            return frame

        key = (sample_rate, ns, hpf, agc)
        try:
            if self._ap is None or self._ap_key != key:
                self._ap = _WebRtcAudioProcessor(
                    sample_rate=sample_rate,
                    num_channels=1,
                    echo_cancellation=False,
                    noise_suppression=(ns != "off"),
                    high_pass_filter=hpf,
                    auto_gain_control=agc,
                    ns_level=_NS_LEVEL_INDEX.get(ns, 1),
                )
                self._ap_key = key
                self._applied_reset = reset_ver
            elif self._applied_reset != reset_ver:
                self._ap.reset()
                self._applied_reset = reset_ver
            return self._ap.process(np.ascontiguousarray(frame, dtype=np.float32))
        except Exception as exc:
            log.warning("WebRTC voice processing failed; passing audio through: %s", exc)
            self._ap = None
            self._ap_key = None
            return frame
