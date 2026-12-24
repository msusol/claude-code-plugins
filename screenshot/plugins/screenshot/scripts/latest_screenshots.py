#!/usr/bin/env python3
"""Find recent screenshots and print a safe path to each, newest first.

Selection: "3" is the 3 newest; "1,3-4" picks positions (1 is the newest).

Folder, first match wins: --dir, the folder saved with --set-dir, ~/ScreenShots,
then (macOS only) the folder set in the Command-Shift-5 Options menu.
"""

import argparse
import os
import re
import subprocess
import sys
import tempfile
from datetime import datetime
from pathlib import Path

# Only formats Claude can view. HEIC, TIFF and screen recordings are skipped.
EXTENSIONS = {".png", ".jpg", ".jpeg", ".gif", ".webp"}
MAX_COUNT = 20


def config_file():
    base = os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config"
    return Path(base) / "claude-screenshot" / "dir"


def macos_location():
    if sys.platform != "darwin":
        return None
    try:
        out = subprocess.run(
            ["defaults", "read", "com.apple.screencapture", "location"],
            capture_output=True, text=True, check=True,
        ).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        return None
    return Path(out).expanduser() if out else None


def resolve_dir(flag):
    if flag:
        return Path(flag).expanduser(), "--dir"
    saved = config_file()
    if saved.is_file():
        text = saved.read_text(encoding="utf-8").strip()
        if text:
            return Path(text).expanduser(), f"saved in {saved}"
    default = Path.home() / "ScreenShots"
    if default.is_dir():
        return default, "default"
    system = macos_location()
    if system:
        return system, "macOS screenshot setting"
    return default, "default"


def positions(selection):
    """Turn "3" into [1, 2, 3] and "1,3-4" into [1, 3, 4]."""
    if not re.fullmatch(r"\d+(-\d+)?(,\d+(-\d+)?)*", selection):
        fail(f"bad selection: {selection!r}. Use a count (3) or positions (1,3-4)")
    if selection.isdigit():
        ranges = [(1, int(selection))]
    else:
        ranges = []
        for part in selection.split(","):
            first, _, last = part.partition("-")
            ranges.append((int(first), int(last or first)))
    picked = set()
    for first, last in ranges:
        if first < 1 or last < first:
            fail(f"bad selection: {selection!r}. Positions start at 1 and ranges go low-high")
        # One past the limit is enough to know the selection was cut.
        picked.update(range(first, min(last, first + MAX_COUNT) + 1))
    return sorted(picked)


def fail(message):
    print(f"error: {message}", file=sys.stderr)
    sys.exit(1)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("selection", nargs="?", default="1")
    parser.add_argument("--dir", help="use this folder for this run only")
    parser.add_argument("--set-dir", help="save this folder for future runs")
    args = parser.parse_args()

    if args.set_dir:
        folder = Path(args.set_dir).expanduser().resolve()
        if not folder.is_dir():
            fail(f"not a folder: {folder}")
        saved = config_file()
        saved.parent.mkdir(parents=True, exist_ok=True)
        saved.write_text(f"{folder}\n", encoding="utf-8")
        print(f"saved screenshot folder: {folder}")
        return

    wanted = positions(args.selection)

    folder, source = resolve_dir(args.dir)
    if not folder.is_dir():
        fail(f"screenshot folder not found: {folder} ({source}). Set it with: /ss --set-dir <folder>")

    try:
        shots = [
            p for p in folder.iterdir()
            if p.suffix.lower() in EXTENSIONS and not p.name.startswith(".") and p.is_file()
        ]
    except PermissionError:
        fail(f"no permission to read {folder}. On macOS, allow your terminal app under "
             "System Settings > Privacy & Security > Files and Folders.")
    if not shots:
        fail(f"no screenshots in {folder} ({source})")

    shots.sort(key=lambda p: p.stat().st_mtime, reverse=True)
    picked = [(n, shots[n - 1]) for n in wanted[:MAX_COUNT] if n <= len(shots)]
    if not picked:
        fail(f"only {len(shots)} screenshots in {folder}")

    # macOS puts a narrow no-break space in screenshot names, which is easy to
    # mistype. Link each file under a plain name in a private temp folder.
    links = Path(tempfile.mkdtemp(prefix="claude-ss-"))
    print(f"folder: {folder} ({source})")
    if len(wanted) > MAX_COUNT:
        print(f"note: limited to {MAX_COUNT}")
    if wanted[:MAX_COUNT][-1] > len(shots):
        print(f"note: only {len(shots)} screenshots in the folder")
    for number, shot in picked:
        link = links / f"{number:02d}{shot.suffix.lower()}"
        link.symlink_to(shot.resolve())
        taken = datetime.fromtimestamp(shot.stat().st_mtime).strftime("%Y-%m-%d %H:%M:%S")
        print(f"{link}\t{taken}\t{shot.name}")


if __name__ == "__main__":
    main()
