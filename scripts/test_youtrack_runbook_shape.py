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


def test_public_name_rename() -> bool:
    """DEC-019: the public name is track.yoonnation.com; the old name is retired.

    The one-time steps sit in `### Public name (DEC-019)` under Architecture and
    gates, as numbered items in the order that never leaves a hostname open: the
    Access app gains the domain before the tunnel hostname exists, Protect with
    Access follows the hostname, and Hub learns the URL before the base URL moves.
    The old name appears nowhere else in the runbook, so a later edit cannot quietly
    point an operator back at it.
    """
    body = _body()
    s = _sub(_section(body, "Architecture and gates"), "Public name (DEC-019)")
    items = re.findall(r"^\d+\.\s(.*?)(?=^\d+\.\s|\Z)", s, re.M | re.S)
    order = [
        r"track\.yoonnation\.com.{0,80}Access app|Access app.{0,80}track\.yoonnation\.com",
        r"public hostname `track`",
        r"Protect with Access",
        r"Hub",
        r"--limit docker_host",
        r"just play-youtrack",
        r"hosts entry",
        r"bookmarks",
    ]
    where = []
    for pat in order:
        hit = next((i for i, it in enumerate(items) if re.search(pat, it, re.S)), -1)
        where.append(hit)
    outside = body.replace(s, "") if s else body
    checks = {
        "subsection exists": bool(s.strip()),
        "steps named, one item each, in order": all(w >= 0 for w in where) and where == sorted(where) and len(set(where)) == len(where),
        # Retired 2026-12-22: the subsection must say so and stop calling it live.
        "old name retired": re.search(r"youtrack\.yoonnation\.com.{0,200}retired", s, re.S) is not None,
        "old name no longer said to redirect": re.search(r"only redirects|stays for a while", s) is None,
        "tailnet name unchanged (svc:youtrack stays)": "youtrack.comet-wrasse.ts.net" in s and "svc:youtrack" in s,
        "old public name absent outside the subsection": "youtrack.yoonnation.com" not in outside,
        "architecture names the new public URL": "https://track.yoonnation.com" in _section(body, "Architecture and gates").replace(s, ""),
    }
    bad = [k for k, v in checks.items() if not v]
    return _report(not bad, f"public name is track, old name retired (failing: {bad}; item hits {where})")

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
        "roll-forward to stage 1": bool(re.search(r"back to `1`|stage 1", s)),
        "stage 0 apply is gated": bool(re.search(r"gated", s)),
    }
    bad = [k for k, v in checks.items() if not v]
    return _report(not bad, f"firewall-rollback section orders stop-then-stage-0 (missing: {bad})")


def test_upgrade_restore_body() -> bool:
    up = _section(_body(), "Upgrade")
    rs = _section(_body(), "Restore")
    checks = {
        "upgrade names the allow-upgrade play": "just play-youtrack -e youtrack_allow_upgrade=true" in up,
        "upgrade backs up before the play": _ordered(up, ["backup", "just play-youtrack -e youtrack_allow_upgrade=true"]),
        "upgrade says forward-only, rollback is restore": "forward-only" in up and "Restore" in up,
        "restore has the monthly Database Backup check": bool(re.search(r"monthly|once a month", rs, re.I)) and "Database Backup" in rs,
        "restore has the by-hand off-VM copy": bool(re.search(r"by-hand off-VM copy", rs, re.I)),
        "restore moves aside before deleting": _ordered(rs, ["move", "aside", "delete the moved-aside"]),
        "restore removes the deployed-image stamp": ".deployed-image" in rs,
        "restore reapplies configure": "configure stamp" in rs,
    }
    bad = [k for k, v in checks.items() if not v]
    return _report(not bad, f"upgrade and restore sections carry their procedures (missing: {bad})")


def _sub(body: str, title: str) -> str:
    m = re.search(rf"^### {re.escape(title)}\s*$(.*?)(?=^##+ |\Z)", body, re.M | re.S)
    return m.group(1) if m else ""


def test_first_install_identity_route() -> bool:
    s = _section(_body(), "First install")
    pos = [s.find(x) for x in ("--limit docker_host", "192.168.1.111 track.yoonnation.com", "C5", "### Identity")]
    # The C4c numbered step alone: the ts.net URL also appears under Agent access,
    # so a section-wide search would pass with the C4c step naming any host.
    c4c_m = re.search(r"^\d+\. C4c\b.*?(?=^\d+\. |^### |\Z)", s, re.M | re.S)
    c4c = c4c_m.group(0) if c4c_m else ""
    checks = {
        "route, hosts entry, C5, Identity all named": all(p >= 0 for p in pos),
        "in that order": pos == sorted(pos) and all(p >= 0 for p in pos),
        "C4a absent (split DNS stays dropped, DEC-004)": "C4a" not in _body() and "split dns" not in _body().lower() and "split-dns" not in _body().lower(),
        "C4c ts.net node present (DEC-007), named in the C4c step itself": "youtrack.comet-wrasse.ts.net" in c4c and "tailscale" in c4c.lower(),
        "the pre-rename tailnet name is gone from the whole runbook (renamed 2026-11-18)": "taile69cf7" not in _body(),
        "C4c hosts the Tailscale Service svc:youtrack (DEC-009)": "svc:youtrack" in s,
        "C4c no longer says the container joins as `youtrack`": "joins the tailnet as `youtrack`" not in s,
    }
    ident = _sub(s, "Identity")
    c5 = re.search(r"^7\. C5:.*?(?=^8\. )", s, re.M | re.S)
    c6 = re.search(r"^5\. C6:.*?(?=^6\. )", ident, re.M | re.S)
    checks["C5 item names yoonda and the Access email (DEC-008)"] = bool(c5) and "yoonda" in c5.group(0) and "Access email" in c5.group(0)
    checks["Identity C6 item has no discarded password (the operator has none)"] = bool(c6) and "discarded password" not in c6.group(0)
    bad = [k for k, v in checks.items() if not v]
    return _report(not bad, f"first install carries route, hosts entry, C5 then Identity in order, no C4a, C4c ts.net node named (missing: {bad})")


def test_identity_ordering() -> bool:
    s = _sub(_section(_body(), "First install"), "Identity")
    pos = {k: s.find(k) for k in ("C1, create the Access app", "tunnel public hostname", "**Protect with Access**", "C2:", "C6:", "C10:")}
    vals = list(pos.values())
    checks = {
        "all identity steps present": all(v >= 0 for v in vals),
        "app, hostname, Protect with Access, C2, C6, C10 in order": vals == sorted(vals) and all(v >= 0 for v in vals),
        "Protect with Access stated as after app creation": re.search(r"Protect with Access\W+comes after the app", s) is not None,
        "R3.2 fallback referenced": "R3.2" in s,
        "fails closed": re.search(r"fails closed", s) is not None,
    }
    bad = [k for k, v in checks.items() if not v]
    return _report(not bad, f"Identity orders app -> hostname -> Protect with Access -> C2/C6/C10 (failing: {bad})")


def test_break_glass_body() -> bool:
    s = _section(_body(), "Break-glass")
    checks = {
        "hosts entry line": re.search(r"^\s*192\.168\.1\.111 track\.yoonnation\.com\s*$", s, re.M) is not None,
        "admin + TOTP": re.search(r"vault \(the yoonda admin made in C5", s) is not None and "TOTP" in s,
        "non-default admin spelling gone from the whole runbook (DEC-008)": "non-default admin" not in _body(),
        "no C4a / split DNS (DEC-004 stays)": "C4a" not in s and "split" not in s.lower(),
        "ts.net path named as an alternative (DEC-007)": "youtrack.comet-wrasse.ts.net" in s and "tailnet" in s.lower(),
        "Hub login throttled": re.search(r"Hub login\s+form is throttled", s) is not None,
        "R3.2 reference": "R3.2" in s,
    }
    bad = [k for k, v in checks.items() if not v]
    return _report(not bad, f"break-glass has the hosts entry, admin + TOTP and R3.2 (missing: {bad})")


def test_access_guard_troubleshooting() -> bool:
    s = _sub(_section(_body(), "Troubleshooting"), "Access-guard check fails")
    checks = {
        "entry exists": bool(s.strip()),
        "names cloudflareaccess.com 30x": "cloudflareaccess.com" in s and "30x" in s,
        "says a failure means exposure": re.search(r"exposure", s) is not None,
        "200 named as fail-open": re.search(r"got a 200.{0,80}fail-open", s, re.S) is not None,
        # Uptime-Kuma was removed 2026-12-21 and nothing replaced its polling.
        "says nothing polls it": re.search(r"nothing\s+polls", s) is not None,
        "Uptime-Kuma gone from the whole runbook": re.search(r"uptime[- ]?kuma", _body(), re.I) is None,
    }
    bad = [k for k, v in checks.items() if not v]
    return _report(not bad, f"troubleshooting explains a failed Access-guard check (missing: {bad})")


def test_bootstrap_body() -> bool:
    """Step 5: mint a session token -> run yt-bootstrap -> delete the token."""
    s = _sub(_section(_body(), "First install"), "Bootstrap")
    low = s.lower()
    checks = {
        "subsection exists": bool(s.strip()),
        "dry run first": "just yt-bootstrap --dry-run" in s,
        "real run recipe": re.search(r"^\s*\S.* just yt-bootstrap\s*$", s, re.M) is not None,
        "token via this command's environment": "YOUTRACK_ADMIN_TOKEN" in s and "hidden prompt" in low,
        "mints a session token": "session token" in low and "mint" in low,
        "deletes the token afterwards": re.search(r"delete (the|that) (session )?token", low) is not None,
        "second run is a no-op": re.search(r"second run.{0,80}(0 writes|zero writes|changes nothing)", low, re.S) is not None,
        "token never stored": re.search(r"mise\.local\.toml", s) is not None and "never" in low,
        "operator-only": "operator" in low,
        "mint precedes run precedes delete": _ordered(s, ("mint", "just yt-bootstrap\n", "delete the")),
        # Measured 2026-11-19 (DEC-016): a YouTrack-only session token makes the
        # agent create answer 200 with no Hub identity behind it.
        "session token scopes include YouTrack Administration": "YouTrack Administration" in s,
        # Measured 2026-11-19 (DEC-017): 2FA Required on agents strips the bot to
        # profile-updateSelf; it can never enroll a second factor.
        "no step sets 2FA Required on agents": re.search(r'[Ss]et "2FA Required" on `agents`', s) is None,
    }
    bad = [k for k, v in checks.items() if not v]
    return _report(not bad, f"bootstrap section covers mint -> run -> delete the token (missing: {bad})")


def test_agent_access_body() -> bool:
    """Step 6: config form (env expansion or headersHelper), register by name, revoke/mint."""
    s = _sub(_section(_body(), "First install"), "Agent access")
    low = s.lower()
    checks = {
        "subsection exists": bool(s.strip()),
        "env-expansion form": '"Authorization": "Bearer ${YT_MCP_TOKEN}"' in s and ".mcp.json" in s,
        "headersHelper alternative": "headersHelper" in s,
        "endpoints: LAN hosts entry and ts.net": "https://track.yoonnation.com/mcp" in s
        and "https://youtrack.comet-wrasse.ts.net/mcp" in s,
        "no literal token on the command line": re.search(r"never .{0,60}command line", low, re.S) is not None
        and "~/.claude.json" in s,
        "checked with claude mcp list": "claude mcp list" in s,
        "token register is names only": re.search(r"register", low) is not None
        and re.search(r"names? only|never the (token )?value", low) is not None,
        "register has a row per client with a name column": re.search(r"^\|\s*Token name\s*\|", s, re.M) is not None,
        "revoke step": re.search(r"revoke", low) is not None,
        "mint step": re.search(r"mint", low) is not None,
        "revoke precedes mint": _ordered(s, ("**Revoke** the token", "**Mint** a replacement")),
        "secret store cleared on revoke": re.search(r"remove .{0,60}secret store|delete .{0,60}secret store", low, re.S) is not None,
        "delete probe expects 403": "403" in s and "delete probe" in low,
        "agent is the identity": "`agent`" in s,
        # Measured 2026-11-19 (DEC-017): a token scoped to YouTrack alone resolves
        # none of agent's role permissions; the MCP server answers 403.
        "agent token scopes: YouTrack and YouTrack Administration": "YouTrack Administration" in s,
        "agents never require 2FA": re.search(r"`agents`.{0,120}(never|must not).{0,60}2FA|2FA.{0,120}never.{0,60}`agents`", s, re.S) is not None,
        "register row for the first client": re.search(r"^\|\s*`claude-fab-2026-11`\s*\|", s, re.M) is not None,
    }
    bad = [k for k, v in checks.items() if not v]
    return _report(not bad, f"agent access covers config form, register by name, revoke then mint (missing: {bad})")


def test_gitlab_and_rotation_body() -> bool:
    """Step 7: GitLab section, both rotation procedures, 40-failure note, Import commits."""
    body = _body()
    g = _sub(_section(body, "First install"), "GitLab")
    r = _section(body, "Token rotation")
    pat = _sub(r, "GitLab PAT")
    svc = _sub(r, "Service token and headers")
    checks = {
        "GitLab subsection exists": bool(g.strip()),
        "webhook path named and to be measured": "/api/vcsHooksReceiver/gitlab/" in g
        and re.search(r"read the real webhook URL", g, re.I) is not None
        and "research/gitlab-integration.md" in g,
        "Service Auth with GitLab ranges": "Service Auth" in g and "34.74.90.64/28" in g and "34.74.226.0/24" in g,
        "both CF-Access headers": "CF-Access-Client-Id" in g and "CF-Access-Client-Secret" in g,
        "Import commits recovery": "Import commits and open pull requests" in g,
        "40-failure auto-disable note": re.search(r"40 consecutive\s+failures", g) is not None
        and re.search(r"permanently", g) is not None,
        "Test re-enables": re.search(r"\*\*Test\*\*", g) is not None and "2xx" in g,
        "persistence test and R2.3 fallback": "disable then enable" in g and "R2.3" in g,
        "PAT rotation subsection": bool(pat.strip()) and "per integration" in pat and "archive exposure" in pat,
        "PAT rotation orders new before revoke": _ordered(pat, ("Create the new PAT", "replace the token", "Revoke the old PAT")),
        "service token rotation subsection": bool(svc.strip()) and "CF-Access-Client-Secret" in svc,
        "service token: add new, test, then remove old": _ordered(
            svc, ("add it to the Service Auth", "**Test**", "remove the old token")
        ),
        "no stale not-yet-written in Token rotation": "not yet written" not in r.lower(),
    }
    bad = [k for k, v in checks.items() if not v]
    return _report(not bad, f"GitLab section and both rotations are pinned (missing: {bad})")


def test_add_second_person_body() -> bool:
    """Step 9: six ordered steps, D15 grant, not-a-go-live-condition, never run by Step 9."""
    s = _sub(_section(_body(), "Add a project"), "Add the second person")
    low = s.lower()
    steps = re.findall(r"^(\d+)\. ", s, re.M)
    checks = {
        "subsection exists": bool(s.strip()),
        "exactly six numbered steps": steps == ["1", "2", "3", "4", "5", "6"],
        "step order: policies, grant, account, bootstrap, phone app, verify": _ordered(
            s,
            ("C1 and C2 Allow", "D15", "random discarded password", "`humans`", "phone app", "OIDC login"),
        ),
        "tailnet grant is D15 of DEC-007, limited to the youtrack node": "D15" in s
        and "DEC-007" in s
        and re.search(r"only the youtrack node|limited to the youtrack node", low) is not None,
        "tailnet step is conditional": re.search(r"if they join the tailnet", low) is not None,
        "account uses the Access email": "Access email" in s,
        "no longer 'the way C6 made the operator's'": "the way C6 made" not in s,
        "bootstrap is operator-run": "just yt-bootstrap" in s and "operator-run" in low,
        "verifies LAN and off-LAN": "LAN" in s and "off-LAN" in s,
        "seats 2 to 3": re.search(r"2\s+to\s+3", s) is not None,
        "not a go-live condition": re.search(r"not a go-live condition", low) is not None,
        "run only if they join, before or after go-live": "only if" in low and "before or after go-live" in low,
    }
    bad = [k for k, v in checks.items() if not v]
    return _report(not bad, f"Add the second person carries its six steps and the not-a-go-live statement (missing: {bad})")


def test_go_live_checklist_body() -> bool:
    """Step 9: X1-X7 each named once in order, deferred-backup accepted risk, play-youtrack gated after go-live."""
    s = _section(_body(), "Go-live checklist")
    low = s.lower()
    xs = re.findall(r"^- \[ \] \*\*(X\d)\b", s, re.M)
    arch = _section(_body(), "Architecture and gates")
    checks = {
        "no stale not-yet-written": "not yet written" not in low,
        "one checkbox line per X1-X7, in order": xs == [f"X{i}" for i in range(1, 8)],
        "backup phase deferred": re.search(r"backup phase.{0,40}deferred", low, re.S) is not None,
        "L0 alone is an accepted risk": "l0 alone" in low and "accepted risk" in low,
        "second person is not a condition": "not a go-live condition" in low,
        "play-youtrack gated after go-live": re.search(r"`just play-youtrack`.{0,80}gated after go-live", s, re.S) is not None,
        "go-live decision is the operator's, dated": "operator" in low and re.search(r"date", low) is not None,
        "architecture still says gated after go-live": re.search(r"gated after go-live", arch) is not None,
    }
    bad = [k for k, v in checks.items() if not v]
    return _report(not bad, f"go-live checklist names X1-X7, the deferred-backup risk and the gate flip (missing: {bad})")


def _ordered(s: str, needles) -> bool:
    pos = [s.lower().find(n.lower()) for n in needles]
    return all(p >= 0 for p in pos) and pos == sorted(pos)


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
        test_public_name_rename(),
        test_first_install_body(),
        test_firewall_rollback_body(),
        test_upgrade_restore_body(),
        test_first_install_identity_route(),
        test_identity_ordering(),
        test_break_glass_body(),
        test_access_guard_troubleshooting(),
        test_bootstrap_body(),
        test_agent_access_body(),
        test_gitlab_and_rotation_body(),
        test_add_second_person_body(),
        test_go_live_checklist_body(),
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
