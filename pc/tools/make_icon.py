"""Writes the application icon (.ico, .icns, or .png) used by desktop build scripts."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from pocketmic.icons import TEAL, make_icon, save_ico  # noqa: E402

if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit("usage: make_icon.py OUTPUT.{ico|icns|png}")
    target = Path(sys.argv[1])
    target.parent.mkdir(parents=True, exist_ok=True)
    ext = target.suffix.lower()
    if ext == ".ico":
        save_ico(target)
    elif ext == ".icns":
        make_icon(TEAL, 512).save(target, format="ICNS")
    elif ext == ".png":
        make_icon(TEAL, 256).save(target, format="PNG")
    else:
        sys.exit(f"unsupported icon format: {ext}")
    print(f"Wrote {target}")
