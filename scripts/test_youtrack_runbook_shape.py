"""Shape tests for docs/runbooks/youtrack.md (youtrack-server Step 1 skeleton).

Pins the ten design §4.9 section headings, their order, the table of contents,
and the Step-1 bodies (first-install commands, firewall rollback order). Later
steps fill the remaining sections and add pins; a section whose body says "not
yet written" belongs to a later step. Stdlib only.
"""

import pathlib
import re
import sys

REPO_ROOT = pathlib.Path(__file__).resolve().parent.parent
RUNBOOK = REPO_ROOT / "docs" / "runbooks" / "youtrack.md"

REQUIRED_HEADINGS = (
    "Architecture and gates",
    "First install",
    "Upgrade",
    "Restore",
    "Token rotation",
    "Add a project",
    "Break-glass",
    "Firewall rollback",
    "Troubleshooting",
    "Go-live checklist",
)


def _body() -> str:
    return RUNBOOK.read_text() if RUNBOOK.is_file() else ""


def _section(body: str, title: str) -> str:
    m = re.search(rf"^## {re.escape(title)}\s*$(.*?)(?=^## |\Z)", body, re.M | re.S)
    return m.group(1) if m else ""


def _report(ok: bool, msg: str) -> bool:
    print(f"{'OK' if ok else 'FAIL'}: {msg}")
    return ok


def test_headings() -> bool:
    body = _body()
    missing = [h for h in REQUIRED_HEADINGS if not re.search(rf"^## {re.escape(h)}\s*$", body, re.M)]
    return _report(not missing, f"runbook has every required section heading (missing: {missing})")


def test_heading_order_and_uniqueness() -> bool:
    body = _body()
    found = re.findall(r"^## (.+?)\s*$", body, re.M)
    body_headings = [h for h in found if h != "Table of contents"]
    toc = _section(body, "Table of contents")
    toc_order = re.findall(r"^- \[(.+?)\]\(#", toc, re.M)
    checks = {
        "no duplicate headings": len(found) == len(set(found)),
        "headings in REQUIRED order": body_headings == list(REQUIRED_HEADINGS),
        "TOC in REQUIRED order": toc_order == list(REQUIRED_HEADINGS),
    }
    bad = [k for k, v in checks.items() if not v]
    return _report(not bad, f"headings are unique and ordered like the TOC (failing: {bad})")


def test_no_empty_sections() -> bool:
    body = _body()
    empty = [h for h in REQUIRED_HEADINGS if len(_section(body, h).strip()) < 10]
    return _report(not empty, f"every required section has a body, filled or marked not yet written (empty: {empty})")


def test_architecture_body() -> bool:
    s = _section(_body(), "Architecture and gates")
    checks = {
        "VM 112 at 192.168.1.112": "VM 112" in s and "192.168.1.112" in s,
        "behind Traefik on CT 111": "CT 111" in s and "Traefik" in s,
        "play-youtrack becomes gated after go-live": "play-youtrack" in s
        and re.search(r"gated after go-live", s) is not None,
    }
    bad = [k for k, v in checks.items() if not v]
    return _report(not bad, f"architecture section states the topology and the go-live gate (missing: {bad})")


def test_first_install_body() -> bool:
    s = _section(_body(), "First install")
    cmds = ["just apply", "just gen-inventory", "just play-youtrack"]
    positions = [s.find(c) for c in cmds]
    checks = {
        "names apply, gen-inventory, play-youtrack": all(p >= 0 for p in positions),
        "in that order": positions == sorted(positions) and all(p >= 0 for p in positions),
        "second play is changed=0": "changed=0" in s,
        "ssh by key, password refused": "ssh user@192.168.1.112" in s and re.search(r"password", s, re.I) is not None,
    }
    bad = [k for k, v in checks.items() if not v]
    return _report(not bad, f"first-install section lists the Step-1 commands in order (missing: {bad})")


def test_firewall_rollback_body() -> bool:
    s = _section(_body(), "Firewall rollback")
    stop = re.search(r"stop\s+YouTrack\s+first", s, re.I)
    stage0 = re.search(r"stage\s*0", s, re.I)
    checks = {
        "stop YouTrack first": stop is not None,
        "then stage 0": stage0 is not None and stop is not None and stop.start() < stage0.start(),
        "variable named": "youtrack_firewall_stage" in s,
    }
    bad = [k for k, v in checks.items() if not v]
    return _report(not bad, f"firewall-rollback section orders stop-then-stage-0 (missing: {bad})")


def test_references_resolve() -> bool:
    """Every `just` recipe and repo path the runbook names exists."""
    body = _body()
    jf = REPO_ROOT / "justfile"
    jtxt = jf.read_text() if jf.is_file() else ""
    recipes = set(re.findall(r"^([a-z][a-z0-9-]*)\b[^:\n]*:(?!=)", jtxt, re.M))
    named = set(re.findall(r"\bjust ([a-z][a-z0-9-]*)", body))
    paths = {
        p.rstrip(".,;:)")
        for p in re.findall(r"\b(?:docs|scripts|ansible|tofu)/[A-Za-z0-9_./-]*[A-Za-z0-9_]", body)
    }
    bad_recipes = sorted(r for r in named if r not in recipes)
    bad_paths = sorted(p for p in paths if not (REPO_ROOT / p).exists())
    checks = {
        "runbook names at least one recipe and one path": bool(named) and bool(paths),
        f"unknown just recipes {bad_recipes}": not bad_recipes,
        f"missing repo paths {bad_paths}": not bad_paths,
    }
    bad = [k for k, v in checks.items() if not v]
    return _report(not bad, f"every just recipe and repo path in the runbook resolves (failing: {bad})")


def main() -> int:
    results = [
        test_headings(),
        test_heading_order_and_uniqueness(),
        test_no_empty_sections(),
        test_architecture_body(),
        test_first_install_body(),
        test_firewall_rollback_body(),
        test_references_resolve(),
    ]
    total, passed = len(results), sum(results)
    if passed == total:
        print(f"PASS: {passed}/{total}")
        return 0
    print(f"FAIL: {total - passed}/{total} checks failed")
    return 1


if __name__ == "__main__":
    sys.exit(main())
