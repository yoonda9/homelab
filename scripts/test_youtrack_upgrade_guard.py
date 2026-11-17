"""Unit test for the youtrack upgrade_guard helper: version compare x allow x archive state."""

import importlib.util
import os
import pathlib
import subprocess
import sys
import tarfile
import tempfile
import time

REPO_ROOT = pathlib.Path(__file__).resolve().parent.parent
HELPER = REPO_ROOT / "ansible" / "roles" / "youtrack" / "files" / "upgrade_guard.py"
D = "@sha256:" + "a" * 64
OLD, SAME, NEW = (f"jetbrains/youtrack:{v}{D}" for v in ("2026.1.100", "2026.2.19840", "2026.3.5"))


def _load():
    spec = importlib.util.spec_from_file_location("upgrade_guard", HELPER)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _backups(tmp: pathlib.Path, state: str) -> pathlib.Path:
    b = tmp / "backups"
    b.mkdir()
    if state == "none":
        return b
    a = b / "backup.tar.gz"
    if state == "corrupt":
        a.write_bytes(b"not a tarball")
    else:
        (tmp / "x").write_text("x")
        with tarfile.open(a, "w:gz") as t:
            t.add(tmp / "x", arcname="x")
    if state == "stale":
        old = time.time() - 3 * 3600
        os.utime(a, (old, old))
    if state == "partial":
        (b / "backup2.tar.gz.part").write_text("x")
    return b


def run() -> list[tuple[str, bool]]:
    g = _load()
    res = []

    def t(name, got, want):
        res.append((name, got == want))
        print(f"{'OK' if got == want else 'FAIL'}: {name} (got {got!r})")

    with tempfile.TemporaryDirectory() as d:
        tmp = pathlib.Path(d)
        nb = _backups(tmp, "none")
        # stamp missing / empty -> pass
        t("missing stamp passes", g.check(NEW, None, False, nb, 60), None)
        t("empty stamp passes", g.check(NEW, "\n", False, nb, 60), None)
        for allow in (False, True):
            t(f"equal passes allow={allow}", g.check(SAME, SAME + "\n", allow, nb, 60), None)
            r = g.check(OLD, SAME, allow, nb, 60)
            t(f"older refused allow={allow}", bool(r and "decreases" in r), True)
        t("newer without allow refused", "youtrack_allow_upgrade" in (g.check(NEW, SAME, False, nb, 60) or ""), True)
    for state, want_ok in (("good", True), ("none", False), ("stale", False), ("corrupt", False), ("partial", False)):
        with tempfile.TemporaryDirectory() as d:
            b = _backups(pathlib.Path(d), state)
            r = g.check(NEW, SAME, True, b, 60)
            t(f"newer + allow + archive={state}", r is None, want_ok)
    t("numeric not lexical compare", g.check("jetbrains/youtrack:2026.10.1" + D, "jetbrains/youtrack:2026.9.9" + D, False, pathlib.Path("/nonexistent"), 60) is not None, True)
    t("older with numeric compare refused", "decreases" in (g.check("jetbrains/youtrack:2026.9.9" + D, "jetbrains/youtrack:2026.10.1" + D, True, pathlib.Path("/nonexistent"), 60) or ""), True)
    # CLI: exit codes
    with tempfile.TemporaryDirectory() as d:
        tmp = pathlib.Path(d)
        (tmp / "stamp").write_text(SAME)
        base = [sys.executable, str(HELPER), "--pin", OLD, "--stamp-file", str(tmp / "stamp"), "--backups", str(tmp / "b")]
        t("CLI downgrade exits 1", subprocess.run(base, capture_output=True).returncode, 1)
        base[3] = SAME
        t("CLI equal exits 0", subprocess.run(base, capture_output=True).returncode, 0)
        base[3] = "latest"
        t("CLI untagged pin exits 1", subprocess.run(base, capture_output=True).returncode, 1)
    return res


def main() -> int:
    res = run()
    bad = [n for n, ok in res if not ok]
    if bad:
        print(f"FAIL: {len(bad)}/{len(res)} checks failed")
        return 1
    print(f"PASS: {len(res)}/{len(res)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
