#!/usr/bin/env python3
"""YouTrack upgrade guard (design R1.6, §4.4). Read-only; stdlib only.

Exit 0 = the play may proceed, 1 = refuse (reason on stderr).
  stamp missing/empty -> pass (fresh install or post-restore reset)
  pin == stamp        -> pass
  pin <  stamp        -> fail, always (decreases are refused)
  pin >  stamp        -> fail unless --allow AND the newest archive is fresh,
                         passes `tar -tzf`, and no partial archive exists.
"""

import argparse
import pathlib
import re
import subprocess
import sys
import time

PARTIAL_SUFFIXES = (".part", ".partial", ".tmp", ".inprogress", ".lock")


def version_of(image: str) -> tuple[int, ...]:
    m = re.search(r":(\d+(?:\.\d+)+)(?:@|$)", image.strip())
    if not m:
        raise ValueError(f"no version tag in image {image!r}")
    return tuple(int(p) for p in m.group(1).split("."))


def tar_ok(path: pathlib.Path) -> bool:
    return subprocess.run(["tar", "-tzf", str(path)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL).returncode == 0


def check(pin: str, stamp: str | None, allow: bool, backups: pathlib.Path, max_age_min: int, now: float | None = None) -> str | None:
    """Return None to pass, else the refusal reason."""
    if not stamp or not stamp.strip():
        return None
    new, old = version_of(pin), version_of(stamp)
    if new == old:
        return None
    if new < old:
        return f"pin {new} is older than the deployed {old}: decreases are refused"
    if not allow:
        return f"pin {new} is newer than the deployed {old}: pass -e youtrack_allow_upgrade=true"
    files = [p for p in backups.iterdir() if p.is_file()] if backups.is_dir() else []
    if any(p.name.endswith(PARTIAL_SUFFIXES) for p in files):
        return "a partial backup file exists: a backup is in progress"
    archives = sorted((p for p in files if p.name.endswith(".tar.gz")), key=lambda p: p.stat().st_mtime)
    if not archives:
        return "no archive in backups/: take a backup first"
    newest = archives[-1]
    age_min = ((now if now is not None else time.time()) - newest.stat().st_mtime) / 60
    if age_min > max_age_min:
        return f"newest archive {newest.name} is {age_min:.0f} min old (max {max_age_min})"
    if not tar_ok(newest):
        return f"newest archive {newest.name} fails tar -tzf"
    return None


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--pin", required=True)
    ap.add_argument("--stamp-file", required=True)
    ap.add_argument("--backups", required=True)
    ap.add_argument("--max-age-min", type=int, default=60)
    ap.add_argument("--allow", action="store_true")
    a = ap.parse_args()
    sf = pathlib.Path(a.stamp_file)
    stamp = sf.read_text() if sf.is_file() else None
    try:
        why = check(a.pin, stamp, a.allow, pathlib.Path(a.backups), a.max_age_min)
    except ValueError as e:
        why = str(e)
    if why:
        print(f"upgrade_guard: {why}", file=sys.stderr)
        return 1
    print("upgrade_guard: ok")
    return 0


if __name__ == "__main__":
    sys.exit(main())
