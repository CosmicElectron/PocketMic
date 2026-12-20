"""Builds a privacy-safe diagnostic summary for bug reports ("Copy Diagnostics")."""

from __future__ import annotations

import platform
import sys
from pathlib import Path

from . import __version__
from .dsp import available as dsp_available


def _redact_home(text: str) -> str:
    home = str(Path.home())
    if home and len(home) > 2:
        return text.replace(home, "~")
    return text


def format_diagnostics(receiver, settings_file: Path, log_lines: int = 40) -> str:
    snap = receiver.snapshot()
    s = receiver.settings
    phone = snap["phone"]
    phone_desc = f"{phone['name']} ({phone['ip']}:{phone['port']})" if phone else "none"
    out = snap["output"]
    out_desc = out["device"] if out["state"] == "running" else f"{out['state']}: {out['message']}"

    lines = [
        f"PocketMic Receiver {__version__}",
        f"OS: {platform.platform()} ({sys.platform})",
        f"Python: {platform.python_version()}",
        f"WebRTC DSP available: {dsp_available()}",
        f"Link: {snap['link']} (notice={snap['notice']}, transport={snap.get('transport', 'udp')})",
        f"Phone: {phone_desc}",
        f"Port: {receiver.port} | Auto-connect: {s.auto_connect} | Manual IP: {s.manual_ip or '-'}",
        f"Output: {out_desc}",
        (f"Audio: latency={receiver.latency} ({snap['target_ms']} ms) | gain={s.gain_percent}% | "
         f"muted={s.muted} (phone_muted={snap['phone_muted']}) | "
         f"ns={s.noise_suppression} | hpf={s.high_pass_filter} | agc={s.auto_gain}"),
        (f"Stats: buffer={snap['buffer_ms']} ms | loss={snap['loss_permille'] / 10:.1f}% | "
         f"received={snap['received']} | underruns={snap['underruns']} | late={snap['late']} | "
         f"dup={snap['duplicates']} | resyncs={snap['resyncs']} | drift={snap['drift_ppm']:+.1f} ppm"),
    ]

    log_file = settings_file.parent / "pocketmic.log"
    if log_file.is_file():
        try:
            tail = log_file.read_text(encoding="utf-8", errors="replace").splitlines()[-log_lines:]
            if tail:
                lines.append("")
                lines.append(f"--- Recent log ({len(tail)} lines) ---")
                lines.extend(_redact_home(line) for line in tail)
        except OSError:
            pass
    return "\n".join(lines)
