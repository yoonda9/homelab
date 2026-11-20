"""Shape test for the youtrack_bootstrap block (youtrack-server Step 5, design §5.4).

Pins the declaration the REST bootstrap reads from
ansible/group_vars/youtrack/vars.yml: backup schedule, groups, the Agent role
(delete rights removed, Apply Commands Silently asserted absent), projects and
assignments, plus the repo's yaml[colons] rule (one space after each colon).
"""

import pathlib
import re
import sys

import yaml

REPO_ROOT = pathlib.Path(__file__).resolve().parent.parent
VARS = REPO_ROOT / "ansible" / "group_vars" / "youtrack" / "vars.yml"


def _report(ok: bool, msg: str) -> bool:
    print(f"{'OK' if ok else 'FAIL'}: {msg}")
    return ok


def _block() -> dict:
    if not VARS.is_file():
        return {}
    data = yaml.safe_load(VARS.read_text()) or {}
    b = data.get("youtrack_bootstrap")
    return b if isinstance(b, dict) else {}


def test_backup() -> bool:
    return _report(
        _block().get("backup") == {"cron": "0 0 2 * * ?", "keep": 7, "format": "TAR_GZ"},
        "backup is 0 0 2 * * ?, keep 7, TAR_GZ",
    )


def test_groups() -> bool:
    g = _block().get("groups") or {}
    humans = (g.get("humans") or {}).get("members")
    ok = (
        isinstance(humans, list) and len(humans) >= 1 and all(isinstance(m, str) and m for m in humans)
        and (g.get("agents") or {}).get("members") == ["agent"]
        and set(g) == {"humans", "agents"}
    )
    return _report(ok, "groups: humans lists >=1 login, agents holds exactly [agent]")


def test_agent_role() -> bool:
    r = (_block().get("roles") or {}).get("Agent") or {}
    deletes = ["Delete Issue", "Delete Attachment", "Delete Issue Comment"]
    ok = (
        r.get("base") == "Contributor"
        and r.get("remove") == deletes
        and r.get("assert_absent") == ["Apply Commands Silently"]
        and r.get("add") == ["Update Article"]
    )
    return _report(ok, "Agent role: Contributor minus the three Delete rights, Apply Commands Silently asserted absent")


def test_directory_role_and_user() -> bool:
    b = _block()
    ok = (
        (b.get("roles") or {}).get("Agent Directory") == {"permissions": ["Read User Basic"]}
        and (b.get("users") or {}).get("agent") == {"full_name": "Agent (bot)"}
        and set(b.get("roles") or {}) == {"Agent", "Agent Directory"}
    )
    return _report(ok, "Agent Directory grants only Read User Basic; user agent declared")


def test_projects_never_team_agents() -> bool:
    p = _block().get("projects") or {}
    # LUMO only (DEC-015, 2026-11-19): the operator deleted HOMELAB and rebuilt
    # LUMO from the kanban template; the config follows the live server.
    ok = set(p) == {"LUMO"} and all(
        v.get("team") == ["humans"] and v.get("epics_board") is True for v in p.values()
    )
    ok = ok and (p.get("LUMO") or {}).get("name") == "Lumologic"
    return _report(ok, "LUMO only (DEC-015): team is humans only (never agents), Epics board on")


def test_assignments() -> bool:
    want = [
        {"role": "Agent", "group": "agents", "projects": ["LUMO"]},
        {"role": "Agent Directory", "group": "agents", "global": True},
    ]
    return _report(_block().get("assignments") == want, "assignments: Agent on LUMO, Agent Directory global")


def test_one_space_after_colon() -> bool:
    text = VARS.read_text() if VARS.is_file() else ""
    bad = [ln for ln in text.splitlines() if re.search(r"^[^#]*\w:[ \t]{2,}\S", ln)]
    return _report(bool(text) and not bad, f"no aligned values (yaml[colons]); offenders: {bad}")


def main() -> int:
    results = [t() for t in (
        test_backup, test_groups, test_agent_role, test_directory_role_and_user,
        test_projects_never_team_agents, test_assignments, test_one_space_after_colon,
    )]
    return 0 if all(results) else 1


if __name__ == "__main__":
    sys.exit(main())
