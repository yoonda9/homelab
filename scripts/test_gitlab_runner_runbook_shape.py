"""Shape tests for docs/runbooks/gitlab-runner.md (gitlab-runner Step 2e).

Pins the section headings and the filled-in bodies (create the VM, register,
add a project, rotate, security, hygiene, compromise, firewall, ...). The Step 12
cross-check (2026-12-17) adds the arms that tie the runbook to what Steps 2-11
built: clean disk, the declared runners and VM keys, re-image convergence.
Stdlib only.
"""

import pathlib
import re
import sys

REPO_ROOT = pathlib.Path(__file__).resolve().parent.parent
RUNBOOK = REPO_ROOT / "docs" / "runbooks" / "gitlab-runner.md"

REQUIRED_HEADINGS = (
    "Create the VM",
    "Register a runner",
    "Add a project",
    "Rotate a token",
    "Upgrade",
    "Clean disk",
    "Troubleshooting",
    "Security model",
    "GitLab-side hygiene",
    "Compromise playbook",
    "Routine re-image",
    "Firewall",
    "Hairpin",
    "Known limits",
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


def test_toc_lists_sections() -> bool:
    toc = _section(_body(), "Table of contents")
    missing = [h for h in REQUIRED_HEADINGS if f"[{h}]" not in toc]
    return _report(not missing, f"table of contents links every required section (missing: {missing})")


def test_create_vm_body() -> bool:
    s = _section(_body(), "Create the VM")
    checks = {
        "pvesm status": "pvesm status" in s,
        "150 GB on local-lvm": re.search(r"150\s*GB", s) is not None and "local-lvm" in s,
        ".120 free / outside DHCP": "192.168.1.120" in s and "DHCP" in s,
        "just plan": "just plan" in s,
        "just apply": "just apply" in s,
        "qm guest exec": "qm guest exec" in s,
        # Step 12 cross-check (2026-12-17): stage 1 is the default, so a fresh VM's
        # plan also adds its firewall objects; the keys guard is shared and exists.
        "plan expects the VM's firewall objects too": "ipset, options and rules" in s
        and re.search(r"exactly one VM to add", s) is None,
        "Tofu from the main checkout": "main checkout" in s,
        # A targeted destroy of the VM alone strands its firewall objects.
        "recovery re-images, no targeted destroy": "just runner-reimage" in s and "destroy -target" not in s,
    }
    bad = [k for k, v in checks.items() if not v]
    return _report(not bad, f"create-the-VM section is filled in (missing: {bad})")


def test_security_model_body() -> bool:
    s = _section(_body(), "Security model")
    checks = {
        "Developer-or-above = root claim": re.search(r"Developer", s) and re.search(r"root\s+on\s+the\s+runner\s+VM", s),
        "all its tokens": re.search(r"all\s+its\s+tokens", s) is not None,
        "trusted projects only": re.search(r"only\s+trusted\s+projects", s, re.I) is not None,
        # 2026-12-08 added a protected runner on the same VM: the flag picks jobs, it
        # does not isolate them from a privileged dind on the other runner.
        "protected runner on a shared VM does not isolate": re.search(
            r"protected runner on this VM does not", s
        )
        is not None
        and re.search(r"its own\s+VM", s) is not None,
    }
    bad = [k for k, v in checks.items() if not v]
    return _report(not bad, f"security-model section states the trust boundary (missing: {bad})")


def test_hygiene_body() -> bool:
    s = _section(_body(), "GitLab-side hygiene")
    checks = {
        "runner locked to project": re.search(r"locked to (its|the) project", s) is not None,
        "fork pipelines off": re.search(r"fork pipelines", s, re.I) is not None and re.search(r"\boff\b", s) is not None,
        # The fork switch has no UI toggle (2026-11-10): the section must name the API field.
        "fork setting via its API field": "ci_allow_fork_pipelines_to_run_in_parent_project" in s
        and re.search(r"\bAPI\b", s) is not None,
        # The 5400-5700 s maximum is the runner's; the project's timeout is a separate field.
        "runner's max timeout 5400-5700 s, not the project's": re.search(
            r"runner's maximum job timeout is set to 5400\s*[-–]\s*5700\s*s", s
        )
        is not None
        and re.search(r"project's maximum job timeout", s) is None,
        "job-token allowlist default": "allowlist" in s and re.search(r"default", s) is not None,
    }
    bad = [k for k, v in checks.items() if not v]
    return _report(not bad, f"GitLab-side hygiene section lists the four settings (missing: {bad})")


def test_known_limits_body() -> bool:
    s = _section(_body(), "Known limits")
    checks = {
        "no Alertmanager": "Alertmanager" in s,
        "split manager follow-up": re.search(r"split manager", s, re.I) is not None,
        "sysbox follow-up": re.search(r"sysbox", s, re.I) is not None,
        # Flip this arm when Step 13 lands the scrape jobs and the host-disk arm.
        "not monitored until Step 13": re.search(r"Not monitored yet \(plan Step 13\)", s) is not None
        and "host-disk" in s,
    }
    bad = [k for k, v in checks.items() if not v]
    return _report(not bad, f"known-limits section names the three limits (missing: {bad})")


def _table_row(section: str, *needles: str) -> list[str]:
    """Cells of the single table row holding every needle, else [] (cell identity)."""
    hits = [ln for ln in section.splitlines() if ln.startswith("|") and all(n in ln for n in needles)]
    return [c.strip() for c in hits[0].strip().strip("|").split("|")] if len(hits) == 1 else []


def test_hairpin_body() -> bool:
    # Step 11 measured the hairpin (2026-11-19, re-checked 2026-12-12): blocked,
    # because the router rewrites the hairpin source to the WAN IP. The section
    # used to be an open question; it must now hold the measured outcome.
    s = _section(_body(), "Hairpin")
    lead = s.strip().split("\n\n")[0]
    internal = _table_row(s, "`whoami`", "`grafana`", "`prometheus`", "`traefik`")
    control = _table_row(s, "`plex`", "/identity")
    admin = _table_row(s, "router admin ports")
    loops = [ln for ln in s.splitlines() if ln.startswith("for h in ")]
    checks = {
        "WAN IP": "WAN IP" in s,
        "whoami probe": "whoami" in s and "curl" in s,
        "source IP echoed": "RemoteAddr" in s or "X-Real-Ip" in s,
        "internal-allowlist": "internal-allowlist" in s,
        "router admin ports": re.search(r"admin\s+ports", s) is not None,
        "evidence or acceptance": re.search(r"evidence", s, re.I) is not None
        and re.search(r"accept", s, re.I) is not None,
        "measured, no longer an open question": re.match(r"Measured \d{4}-\d{2}-\d{2}\b", lead) is not None
        and re.search(r"not yet measured|open question", s, re.I) is None,
        "lead states the outcome: blocked": "**blocked**" in lead,
        "internal routers row reads 403": len(internal) == 2 and internal[1].startswith("403"),
        "plex positive-control row reads 200": len(control) == 2 and control[1].startswith("200"),
        "router admin ports row reads closed": len(admin) == 2 and admin[1].startswith("closed"),
        "source read by capture: rewritten to the WAN IP": "tcpdump" in s
        and re.search(r"rewrites the source to the WAN IP", s) is not None,
        "measured from a job container": re.search(r"container on VM 120", s) is not None,
        "re-check after a router change": re.search(r"re-check it\s+after any router replacement", s) is not None,
        "re-check loops include track (DEC-019)": len(loops) == 2
        and all(re.search(r"\btrack\b", ln) for ln in loops),
        "tunnel path: Access is the only gate": "cloudflared" in s
        and "172.16.0.0/12" in s
        and re.search(r"Access is the only gate", s) is not None
        and "cloudflareaccess.com" in s,
    }
    bad = [k for k, v in checks.items() if not v]
    return _report(not bad, f"hairpin section records the measured outcome and its evidence (missing: {bad})")


def test_compromise_body() -> bool:
    s = _section(_body(), "Compromise playbook")
    checks = {
        "pause the runner": re.search(r"pause\s+the\s+runner", s, re.I) is not None,
        "re-image": re.search(r"re-image", s, re.I) is not None,
        "runner-reimage named": "just runner-reimage" in s,
        # Polarity flip (Step 12f): the recipe landed in Step 10d, so the
        # section must no longer call it planned/missing, nor send the operator
        # to a by-hand replace, and the recipe it names must exist.
        "runner-reimage not called planned or missing": re.search(r"planned|does\s+not\s+exist", s, re.I) is None,
        "no by-hand tofu apply -replace": re.search(r"tofu\s+apply\s+-replace|by\s+hand", s, re.I) is None,
        "runner-reimage recipe exists in justfile": re.search(
            r"^runner-reimage\s+NAME\s*:", (REPO_ROOT / "justfile").read_text(), re.M
        )
        is not None
        if (REPO_ROOT / "justfile").is_file()
        else False,
        "delete and recreate / ID reset": re.search(r"delete\s+and\s+recreate", s, re.I) is not None
        and re.search(r"\bID\b", s) is not None,
        "rotate CI variables": re.search(r"rotate", s, re.I) is not None and "CI variables" in s,
        # Step 12 cross-check: a re-imaged VM has no runner until the play runs, both
        # tokens were on it, and its host key changed.
        "every runner's token on the VM": re.search(r"every runner on the VM", s) is not None,
        "host key removed": "ssh-keygen -R" in s,
        "converge before unpause": "just play-runner" in s
        and "changed=0" in s
        and "gitlab-runner verify" in s
        and re.search(r"Unpause the runner\s+only now", s) is not None,
        "NAME is the VM key, not a runner name": "just runner-reimage gitlab-runner-pve" in s,
    }
    bad = [k for k, v in checks.items() if not v]
    return _report(not bad, f"compromise-playbook section lists the four steps (missing: {bad})")


def test_reimage_body() -> bool:
    s = _section(_body(), "Routine re-image")
    checks = {
        "monthly": re.search(r"monthly", s, re.I) is not None,
        "on upgrades": re.search(r"upgrade", s, re.I) is not None,
        "SSH host key changes": re.search(r"host\s+key", s, re.I) is not None and re.search(r"chang", s) is not None,
        "includes the converge step": re.search(r"steps 2-4", s) is not None and re.search(r"steps 2-3", s) is None,
    }
    bad = [k for k, v in checks.items() if not v]
    return _report(not bad, f"routine-re-image section states cadence and host-key change (missing: {bad})")


def test_firewall_body() -> bool:
    s = _section(_body(), "Firewall")
    # Gate 2506 (2026-11-10) found pve's datacenter and node firewalls already on, so
    # stage 1 is the end state and Apply B (stage 2) is retired. The arms that pinned
    # Apply B and its datacenter-switch pre-flight (bridge-nf sysctl, conntrack count,
    # Plex baseline) are flipped to the claims the stage-1 procedure needs.
    checks = {
        "stage 1 is the default, stage 2 retired": "gitlab_runner_firewall_stage" in s
        and re.search(r"`1` \(the\s+default\)", s) is not None
        and re.search(r"Stage 2 is retired", s) is not None
        and re.search(r"Apply B|stage\s*=\s*2\b", s) is None,
        "root SSH session held open": re.search(r"root\s+SSH\s+session", s) is not None,
        "rollback pve-firewall stop": "pve-firewall stop" in s,
        "pre-flight: datacenter and node firewall already on": "cluster.fw" in s
        and "host.fw" in s
        and "grep -l '^enable: 1'" in s
        and re.search(r"lists both files", s) is not None
        and re.search(r"must list nothing", s) is None,
        "stop if the datacenter firewall is off": re.search(r"datacenter firewall is off, stop", s) is not None,
        "wait out pending changes": "pending changes" in s,
        "rollback targets 120.fw, never cluster.fw": "/etc/pve/firewall/120.fw" in s
        and re.search(r"Do not edit `cluster\.fw`", s) is not None,
        "flush control from one session opened before the flush": re.search(
            r"one SSH session opened before the\s+flush", s
        )
        is not None,
        "0 to change/destroy on the VM": re.search(r"0 to change", s) is not None,
        "verification: 9252 from CT 111": ":9252" in s and "CT 111" in s,
        "nft flush negative control": "nft flush ruleset" in s,
        "restore after flush": "systemctl restart ci-egress docker gitlab-runner" in s,
        "runner-reimage re-checks before unpause": "just runner-reimage" in s
        and "pve-firewall status" in s
        and re.search(r"unpause", s, re.I) is not None,
        "re-image converges with the play": "just play-runner" in s,
    }
    bad = [k for k, v in checks.items() if not v]
    return _report(not bad, f"firewall section states sequence, rollback, verification, re-image (missing: {bad})")


def test_register_body() -> bool:
    s = _section(_body(), "Register a runner")
    checks = {
        "project runner in the GitLab UI": re.search(r"project runner", s, re.I) is not None and "GitLab UI" in s,
        "untagged on": re.search(r"untagged", s, re.I) is not None,
        "locked": re.search(r"\blocked\b", s, re.I) is not None,
        "protected off": re.search(r"protected", s, re.I) is not None,
        "max timeout SET 5400-5700 s": re.search(r"5400\s*[-–]\s*5700\s*s", s) is not None
        and re.search(r"\bset\b", s, re.I) is not None,
        "description = runner name": re.search(r"description", s, re.I) is not None,
        "runner id recorded": re.search(r"runner\s+id", s, re.I) is not None,
        "ansible-vault edit": "ansible-vault edit" in s,
        "vault_gitlab_runner_tokens.<name>": "vault_gitlab_runner_tokens" in s,
        "vars entry in gitlab_runner_runners": "gitlab_runner_runners" in s
        and "group_vars/gitlab_runner/vars.yml" in s,
        "same commit": re.search(r"same\s+commit", s, re.I) is not None,
        "just play-runner": "just play-runner" in s,
        "token never in chat": re.search(r"never\s+(paste|enter)", s, re.I) is not None
        and re.search(r"chat|transcript", s, re.I) is not None,
        "drain timeout invariant": re.search(r"drain\s+timeout", s, re.I) is not None,
    }
    bad = [k for k, v in checks.items() if not v]
    return _report(not bad, f"register section states attributes, vault, vars, play (missing: {bad})")


def test_add_project_body() -> bool:
    s = _section(_body(), "Add a project")
    checks = {
        "path 1: new project runner": re.search(r"new project runner", s, re.I) is not None,
        "path 1: vars entry": "gitlab_runner_runners" in s,
        "path 1: vault key": "vault_gitlab_runner_tokens" in s,
        "path 1: play": "just play-runner" in s,
        "path 2: enable existing runner in UI": re.search(r"enable\s+(the|an)\s+existing", s, re.I) is not None
        and "GitLab UI" in s,
        "path 2: no repo change": re.search(r"no\s+repo\s+change", s, re.I) is not None,
        "both paths named": re.search(r"two\s+paths|either", s, re.I) is not None,
    }
    bad = [k for k, v in checks.items() if not v]
    return _report(not bad, f"add-a-project section gives both paths (missing: {bad})")


def test_rotate_body() -> bool:
    s = _section(_body(), "Rotate a token")
    checks = {
        "ID-based reset endpoint": "/runners/:id/reset_authentication_token" in s,
        "UI Reset token alternative": re.search(r"Reset token", s) is not None,
        "token-based reset forbidden (literal path absent)": re.search(r"/runners/reset_authentication_token", s) is None,
        "token-based reset named as never": re.search(r"never[^.]*token-based", s, re.I) is not None,
        "new token into vault": "ansible-vault edit" in s,
        "replaces that runner's key only": re.search(r"that\s+runner's value", s) is not None,
        "play": "just play-runner" in s,
        "runner id unchanged": re.search(r"runner\s+id[^.]*unchanged|unchanged[^.]*runner\s+id", s, re.I) is not None,
        "401 from verify means rotate": "401" in s and "gitlab-runner verify" in s and re.search(r"rotate", s, re.I) is not None,
        "old cache volumes orphaned, prune reclaims": re.search(r"orphan", s, re.I) is not None
        and "cache" in s
        and re.search(r"prune", s, re.I) is not None,
    }
    bad = [k for k, v in checks.items() if not v]
    return _report(not bad, f"rotate section uses the ID-based reset and states the effects (missing: {bad})")


def test_troubleshooting_body() -> bool:
    s = _section(_body(), "Troubleshooting")
    checks = {
        "journalctl": "journalctl -u gitlab-runner" in s,
        "verify": "gitlab-runner verify" in s,
        "401 means rotate": "401" in s and re.search(r"rotate", s, re.I) is not None,
        "offline runner": re.search(r"offline", s, re.I) is not None,
        "pending jobs": re.search(r"pending", s, re.I) is not None,
        "drain wait, no kill -9": re.search(r"drain", s, re.I) is not None and "kill -9" in s,
        "pre-render assert names missing vault key": re.search(r"pre-render\s+assert", s, re.I) is not None
        and "vault_gitlab_runner_tokens" in s,
        "never paste token": re.search(r"never\s+paste", s, re.I) is not None,
        # Step 12 cross-check: Steps 6 and 7 had no runbook entry.
        "dind smoke test (Step 6)": "just runner-smoke" in s and "tls-ok" in s,
        "LAN unreachable by design (Step 7)": re.search(r"cannot reach a LAN address", s) is not None
        and "ci_egress" in s,
    }
    bad = [k for k, v in checks.items() if not v]
    return _report(not bad, f"troubleshooting section covers offline, stuck, 401, assert (missing: {bad})")


def test_runner_vars_file() -> bool:
    f = REPO_ROOT / "ansible" / "group_vars" / "gitlab_runner" / "vars.yml"
    txt = f.read_text() if f.is_file() else ""
    live = [l for l in txt.splitlines() if l.strip() and not l.lstrip().startswith("#")]
    live_txt = "\n".join(l.split(" #", 1)[0].rstrip() for l in live)
    # Step 9 token step done (2026-11-10): the list is live, so pin each field of the
    # lumologic-pve entry instead of the [] placeholder.
    checks = {
        "file exists": bool(txt),
        "list is live, not the [] placeholder": "gitlab_runner_runners: []" not in live
        and re.search(r"^gitlab_runner_runners:$", live_txt, re.M) is not None,
        "live entry name: lumologic-pve": re.search(r"^  - name: lumologic-pve$", live_txt, re.M) is not None,
        "live entry host: gitlab-runner-pve": re.search(r"^    host: gitlab-runner-pve$", live_txt, re.M) is not None,
        "live entry project: lumologic/lumologic": re.search(r"^    project: lumologic/lumologic$", live_txt, re.M)
        is not None,
        "live entry id is a real runner id, not 0": re.search(r"^    id: [1-9][0-9]*$", live_txt, re.M) is not None,
        "no token value": re.search(r"glrt-|token\s*:", txt) is None,
    }
    bad = [k for k, v in checks.items() if not v]
    return _report(not bad, f"runner vars file declares the live lumologic-pve entry, no secret (missing: {bad})")


def test_clean_disk_body() -> bool:
    """Step 12 cross-check: the Step 8 section (system df, manual prune, Docuum, resize)."""
    s = _section(_body(), "Clean disk")
    mod = REPO_ROOT / "tofu" / "modules" / "dev_vm" / "main.tf"
    iface = re.search(r'interface\s*=\s*"(\w+)"', mod.read_text()) if mod.is_file() else None
    checks = {
        "docker system df": "docker system df" in s,
        "manual prune via the timer's unit": "systemctl start ci-docker-prune" in s,
        "Docuum's journal": "journalctl -u docuum" in s,
        "no image prune -a advice": re.search(r"deliberately no `image prune -a`", s) is not None,
        # The resized disk must be the one dev_vm creates.
        "qm resize names the module's disk": iface is not None and f"qm resize 120 {iface.group(1)} " in s,
        "disk_gb follows the resize": re.search(r"set `disk_gb`", s) is not None,
    }
    bad = [k for k, v in checks.items() if not v]
    return _report(not bad, f"clean-disk section covers df, prune, Docuum, resize (missing: {bad})")


def test_runners_cross_check() -> bool:
    """Step 12 cross-check: the runbook names every declared runner and VM key."""
    body = _body()
    intro = body.split("## Table of contents", 1)[0]
    vars_f = REPO_ROOT / "ansible" / "group_vars" / "gitlab_runner" / "vars.yml"
    names = re.findall(r"^  - name: ([\w-]+)", vars_f.read_text(), re.M) if vars_f.is_file() else []
    loc = REPO_ROOT / "tofu" / "locals.tf"
    m = re.search(r"^\s*gitlab_runners\s*=\s*\{(.*?)^  \}", loc.read_text(), re.M | re.S) if loc.is_file() else None
    vm_keys = re.findall(r'^\s*"([\w-]+)"\s*=\s*\{', m.group(1), re.M) if m else []
    reimage = re.findall(r"just runner-reimage ([a-z][\w-]*)", body)
    checks = {
        "vars declare runners and tofu declares VMs": bool(names) and bool(vm_keys),
        f"intro names every declared runner {names}": all(f"`{n}`" in intro for n in names),
        f"runner-reimage examples use a gitlab_runners key {vm_keys}": bool(reimage)
        and all(r in vm_keys for r in reimage),
    }
    bad = [k for k, v in checks.items() if not v]
    return _report(not bad, f"runbook matches the declared runners and VM keys (failing: {bad})")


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


def test_references_resolve() -> bool:
    """Step 12g cross-check: every `just` recipe and repo path the runbook names exists."""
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
        test_toc_lists_sections(),
        test_create_vm_body(),
        test_register_body(),
        test_add_project_body(),
        test_rotate_body(),
        test_troubleshooting_body(),
        test_runner_vars_file(),
        test_clean_disk_body(),
        test_runners_cross_check(),
        test_security_model_body(),
        test_hygiene_body(),
        test_compromise_body(),
        test_reimage_body(),
        test_firewall_body(),
        test_hairpin_body(),
        test_known_limits_body(),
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
