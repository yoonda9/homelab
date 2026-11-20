"""Repo-wide guard: no YouTrack token literal is committed (youtrack-server Step 5).

Scans every tracked or not-ignored file for
  * a `perm:` permanent-token literal (anything but the one allowlisted fake
    fixture in test_youtrack_bootstrap.py), and
  * a YOUTRACK_ADMIN_TOKEN assignment carrying a value (a `$`/`<` placeholder
    is not a value), and
asserts YOUTRACK_ADMIN_TOKEN is absent from mise.toml, mise.local.toml and
mise.local.toml.example: the session token is minted per run, never stored.
The self-test plants each violation in a temp tree and requires a red.
"""

import pathlib
import re
import subprocess
import sys
import tempfile

REPO_ROOT = pathlib.Path(__file__).resolve().parent.parent

# perm: is the older form; 2026.2 mints perm-<base64>.<base64>.<id> (measured
# 2026-11-19). The hyphen form needs its dotted three-part shape, so slugs such
# as the task key "perm-token-repo-guard" stay green.
PERM = re.compile(
    r"perm:[A-Za-z0-9_\-]{3,}"
    r"|perm-[A-Za-z0-9+/=_\-]{2,}\.[A-Za-z0-9+/=_\-]{2,}\.[A-Za-z0-9_\-]{3,}"
)
ASSIGN = re.compile(r"""YOUTRACK_ADMIN_TOKEN["']?\s*[=:]\s*["']?[^\s"'$<{(`….]""")
# (file, literal): the bootstrap test's fake fixture, and the plan's own mutation-proof prose.
ALLOWED_PERM = {
    ("scripts/test_youtrack_bootstrap.py", "pe" + "rm:test-session-token-not-real"),
    (
        ".agents/planning/2026-11-17-youtrack-server/implementation/plan.md",
        "pe" + "rm:abc",
    ),
}
MISE_FILES = ("mise.toml", "mise.local.toml", "mise.local.toml.example")


def _report(ok: bool, msg: str) -> bool:
    print(f"{'OK' if ok else 'FAIL'}: {msg}")
    return ok


def _files(root: pathlib.Path) -> list[pathlib.Path]:
    try:
        out = subprocess.run(
            [
                "git",
                "-C",
                str(root),
                "ls-files",
                "-z",
                "--cached",
                "--others",
                "--exclude-standard",
            ],
            capture_output=True,
            check=True,
        ).stdout.decode()
        names = [n for n in out.split("\0") if n]
    except (subprocess.CalledProcessError, FileNotFoundError):
        names = [str(p.relative_to(root)) for p in root.rglob("*") if p.is_file()]
    return [root / n for n in names if (root / n).is_file()]


def violations(root: pathlib.Path) -> list[str]:
    bad: list[str] = []
    for f in _files(root):
        rel = f.relative_to(root).as_posix()
        try:
            text = f.read_text()
        except (UnicodeDecodeError, OSError):
            continue
        for m in PERM.finditer(text):
            if (rel, m.group(0)) not in ALLOWED_PERM:
                bad.append(f"{rel}: perm literal")
        if ASSIGN.search(text):
            bad.append(f"{rel}: YOUTRACK_ADMIN_TOKEN assigned a value")
        if rel in MISE_FILES and "YOUTRACK_ADMIN_TOKEN" in text:
            bad.append(f"{rel}: YOUTRACK_ADMIN_TOKEN stored in mise config")
    return bad


def test_repo_clean() -> bool:
    bad = violations(REPO_ROOT)
    return _report(not bad, f"no token literal committed (found: {bad})")


def test_mise_files_scanned() -> bool:
    present = [m for m in MISE_FILES if (REPO_ROOT / m).is_file()]
    return _report(
        "mise.toml" in present and "mise.local.toml.example" in present,
        f"mise config files exist to be scanned (present: {present})",
    )


def test_guard_reds_on_plants() -> bool:
    perm = "pe" + "rm:" + "abc123"
    name = "YOUTRACK_ADMIN" + "_TOKEN"
    plants = {
        "perm literal": ("notes.md", f"token {perm}\n"),
        "perm- literal (2026.2 form)": ("notes.md", "token pe" + "rm-YWdlbnQ=.MjQtNA==.AbCdEf0123456789\n"),
        "env assignment": ("run.sh", f"{name}=hunter2 just yt-bootstrap\n"),
        "yaml assignment": ("vars.yml", f"{name}: hunter2\n"),
        "mise example": ("mise.local.toml.example", f'[env]\n{name} = "$X"\n'),
        "mise local": ("mise.local.toml", f'[env]\n{name} = ""\n'),
    }
    controls = {
        "placeholder": ("run.sh", f"{name}=$(read -s) just yt-bootstrap\n"),
        "ellipsis": ("a.md", "Authorization: Bearer pe" + "rm:…\n"),
        "env lookup": ("a.py", f'os.environ.get("{name}")\n'),
        "task slug": ("a.md", "step-06:pe" + "rm-token-repo-guard\n"),
    }
    failing = []
    for label, (fname, body) in plants.items():
        with tempfile.TemporaryDirectory() as d:
            (pathlib.Path(d) / fname).write_text(body)
            if not violations(pathlib.Path(d)):
                failing.append(f"plant not caught: {label}")
    for label, (fname, body) in controls.items():
        with tempfile.TemporaryDirectory() as d:
            (pathlib.Path(d) / fname).write_text(body)
            if violations(pathlib.Path(d)):
                failing.append(f"control falsely red: {label}")
    return _report(
        not failing,
        f"every planted literal reds, every control stays green ({failing})",
    )


def main() -> int:
    results = [
        test_repo_clean(),
        test_mise_files_scanned(),
        test_guard_reds_on_plants(),
    ]
    total, passed = len(results), sum(results)
    if passed == total:
        print(f"PASS: {passed}/{total}")
        return 0
    print(f"FAIL: {total - passed}/{total} checks failed")
    return 1


if __name__ == "__main__":
    sys.exit(main())
