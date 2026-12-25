"""Shape tests for the Plex CT 110 Proxmox firewall (docs/runbooks/plex-firewall.md).

Text-parsed (stdlib only). Pins the exact rule cells passed by tofu/plex_firewall.tf,
the drop list, rule order, options and enable-last ordering in modules/ct_firewall,
the stage gate, the NIC flag on module.plex only, and the runbook's rollback.
"""

import pathlib
import re
import sys

REPO_ROOT = pathlib.Path(__file__).resolve().parent.parent
TOFU = REPO_ROOT / "tofu"
PLEX_FW = TOFU / "plex_firewall.tf"
MODULE = TOFU / "modules" / "ct_firewall"
LXC = TOFU / "modules" / "lxc_service"
RUNBOOK = REPO_ROOT / "docs" / "runbooks" / "plex-firewall.md"
FW = "proxmox_virtual_environment_firewall_"


def _read(f: pathlib.Path) -> str:
    """File text without whole-line comments, so a commented-out line never counts."""
    return re.sub(r"(?m)^\s*#.*\n", "", f.read_text()) if f.is_file() else ""


def _block(body: str, header: str, pair: str = "{}") -> str:
    """Balanced body of the first bracket after a header matching the regex."""
    m = re.search(header + r"\s*" + re.escape(pair[0]), body)
    if not m:
        return ""
    depth, i = 1, m.end()
    while i < len(body) and depth:
        depth += {pair[0]: 1, pair[1]: -1}.get(body[i], 0)
        i += 1
    return body[m.end():i - 1]


def _has(body: str, line: str) -> bool:
    """True if a whole line equals `line`, ignoring alignment and a trailing comment."""
    want = re.sub(r"\s+", " ", line).strip()
    return any(re.sub(r"\s+", " ", re.sub(r"\s#.*$", "", x)).strip() == want for x in body.splitlines())


def _report(ok: bool, msg: str) -> bool:
    print(f"{'OK' if ok else 'FAIL'}: {msg}")
    return bool(ok)


def _call() -> str:
    return _block(_read(PLEX_FW), r'module\s+"plex_firewall"')


def _rules(key: str, addr: str) -> list:
    """(proto, address expression, dport) for each inline rule object, in order."""
    body = _block(_call(), key + r"\s*=\s*concat", "()")
    return re.findall(r'proto\s*=\s*"([^"]+)",\s*' + addr + r'\s*=\s*(.+?),\s*dport\s*=\s*"([^"]+)"', body)


def test_stage_variable() -> bool:
    v = _block(_read(PLEX_FW), r'variable\s+"plex_firewall_stage"')
    ok = _has(v, "type = number") and _has(v, "default = 1") and _has(v, "condition = contains([0, 1], var.plex_firewall_stage)")
    return _report(ok, "plex_firewall_stage is a number, default 1, exactly [0, 1]")


def test_module_call() -> bool:
    want = [
        'source = "./modules/ct_firewall"',
        "count = var.plex_firewall_stage >= 1 ? 1 : 0",
        "container_id = local.service_ids.plex",
        'ipv4 = split("/", local.net.plex_cidr)[0]',
        "depends_on = [module.plex]",
    ]
    missing = [w for w in want if not _has(_call(), w)]
    stray = re.findall(r'resource\s+"[^"]*firewall[^"]*"', _read(PLEX_FW))
    return _report(not missing and not stray, f"module call is stage-gated, targets CT 110 after module.plex (missing={missing}, ungated={stray})")


def test_nic_flag() -> bool:
    main = _read(TOFU / "main.tf")
    var = _block(_read(LXC / "variables.tf"), r'variable\s+"firewall"')
    nic = _block(_read(LXC / "main.tf"), r"network_interface")
    ok = (
        _has(var, "default = false")
        and _has(nic, "firewall = var.firewall")
        and _has(_block(main, r'module\s+"plex"'), "firewall = true")
        and not re.search(r"^\s*firewall\s*=", _block(main, r'module\s+"docker_host"'), re.M)
    )
    return _report(ok, "NIC firewall flag: default false, on for module.plex, not set for module.docker_host")


def test_allow_out() -> bool:
    got = _rules("allow_out", "dest")
    want = [
        ("udp", "local.net.gateway", "53"),
        ("tcp", "local.net.gateway", "53"),
        ("udp", "local.net.gateway", "5351"),
        ("udp", '"239.255.255.250"', "1900"),
        ("tcp", "a", "8008,8009"),
    ]
    body = _block(_call(), r"allow_out\s*=\s*concat", "()")
    gated = "length(var.plex_lan_cast_targets) == 0 ? [] : [" in body and "[for a in var.plex_lan_cast_targets : {" in body
    ok = got == want and gated and body.count("proto") == len(want)
    return _report(ok, f"allow_out is exactly DNS + NAT-PMP to the router, plus the gated cast rules (got={got}, gated={gated})")


def test_allow_in() -> bool:
    got = _rules("allow_in", "source")
    want = [
        ("tcp", '"192.168.1.0/24"', "32400"),
        ("tcp", 'split("/", local.net.docker_host_cidr)[0]', "9100"),
        ("udp", '"0.0.0.0/0"', "41641"),
        ("tcp", "a", "22"),
        ("udp", "a", "1024:65535"),
    ]
    body = _block(_call(), r"allow_in\s*=\s*concat", "()")
    loops = re.findall(r"for a in var\.(\w+) :", body)
    ok = got == want and loops == ["plex_ssh_sources", "plex_lan_cast_targets"] and body.count("proto") == len(want)
    return _report(ok, f"allow_in is exactly 32400 LAN, 9100 CT 111, 41641 any, 22 per operator, cast replies (got={got}, loops={loops})")


def test_setting_defaults() -> bool:
    text = _read(PLEX_FW)
    ssh = _block(text, r'variable\s+"plex_ssh_sources"')
    cast = _block(text, r'variable\s+"plex_lan_cast_targets"')
    ok = (
        _has(ssh, 'default = ["192.168.1.60", "192.168.1.219"]')
        and "length(var.plex_ssh_sources) > 0" in ssh
        and _has(cast, "default = []")
    )
    return _report(ok, "SSH defaults to .60 and .219 and cannot be empty; casting defaults to off")


def test_drop_list() -> bool:
    got = re.findall(r'dest\s*=\s*"([^"]+)"', _block(_read(MODULE / "main.tf"), r"drop_out\s*=", "[]"))
    want = ["10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16", "169.254.0.0/16", "100.64.0.0/10", "224.0.0.0/4", "255.255.255.255", "::/0"]
    return _report(got == want, f"outbound drops cover private, link-local, tailnet, multicast, broadcast and all IPv6 (got={got})")


def test_rule_order() -> bool:
    body = _block(_read(MODULE / "main.tf"), f'resource\\s+"{FW}rules"\\s+"this"')
    got = []
    for m in re.finditer(r'dynamic\s+"rule"', body):
        b = _block(body[m.start():], r'dynamic\s+"rule"')
        got.append(tuple((re.search(rf'^\s*{k}\s*=\s*"?([\w.]+)"?\s*$', b, re.M) or [None, None])[1] for k in ("for_each", "type", "action")))
    want = [("var.allow_out", "out", "ACCEPT"), ("local.drop_out", "out", "DROP"), ("var.allow_in", "in", "ACCEPT")]
    static = re.findall(r"^\s*rule\s*\{", body, re.M)
    return _report(got == want and not static, f"rule order is allow_out, drop_out, allow_in (got={got}, static={len(static)})")


def test_rule_cells_wired() -> bool:
    """Each allow rule passes its address and port through: a lost cell means 'any'."""
    body = _block(_read(MODULE / "main.tf"), f'resource\\s+"{FW}rules"\\s+"this"')
    blocks = [_block(body[m.start():], r'dynamic\s+"rule"') for m in re.finditer(r'dynamic\s+"rule"', body)]
    want = [("proto", "dest", "dport"), ("dest",), ("proto", "source", "dport")]
    missing = [(i, k) for i, (b, ks) in enumerate(zip(blocks, want)) for k in ks if not _has(b, f"{k} = rule.value.{k}")]
    return _report(len(blocks) == 3 and not missing, f"every rule passes its proto, address and port through (missing={missing})")


def test_options_and_enable_last() -> bool:
    main = _read(MODULE / "main.tf")
    opts = _block(main, f'resource\\s+"{FW}options"\\s+"this"')
    want = ["enabled = true", 'input_policy = "DROP"', 'output_policy = "ACCEPT"', "macfilter = true", "ipfilter = true",
            "radv = false", "dhcp = false", "ndp = false", f"depends_on = [{FW}rules.this]"]
    missing = [w for w in want if not _has(opts, w)]
    return _report(not missing, f"options pinned, and enabled only after the rules exist (missing={missing})")


def test_ipset() -> bool:
    b = _block(_read(MODULE / "main.tf"), f'resource\\s+"{FW}ipset"\\s+"ipfilter"')
    ok = _has(b, 'name = "ipfilter-net0"') and _has(_block(b, r"cidr"), "name = var.ipv4") and len(re.findall(r"cidr\s*\{", b)) == 1
    return _report(ok, "ipfilter-net0 holds only the container's own IPv4")


def test_runbook() -> bool:
    text = RUNBOOK.read_text() if RUNBOOK.is_file() else ""
    heads = re.findall(r"^## (.+)$", text, re.M)
    want = ["What this does not cover: the tailnet", "Settings", "Before", "Deploy", "Checks", "Rollback"]
    rollback = text.split("\n## Rollback\n")[-1]
    s0, s1 = text.find("TF_VAR_plex_firewall_stage=0 just apply"), text.find("\n   just apply\n")
    ok = (
        heads == want
        and "ssh root@192.168.1.50 'pvesh set /nodes/pve/lxc/110/firewall/options --enable 0'" in rollback
        and "plex_firewall_stage = 0" in rollback
        and 0 < s0 < s1
        and "**Stop if the plan replaces or destroys CT 110.**" in text
    )
    return _report(ok, f"runbook: sections, NIC flag before rules, replacement stop, rollback via pve (headings={heads})")


def test_no_public_addresses() -> bool:
    """The repo is public: no global IPv6 and no public IPv4 in the firewall files."""
    bad = []
    for f in [PLEX_FW, RUNBOOK, *sorted(MODULE.iterdir())]:
        text = f.read_text()
        bad += re.findall(r"\b[23][0-9a-f]{3}:[0-9a-f:]+", text)
        bad += [ip for ip in re.findall(r"\b\d+\.\d+\.\d+\.\d+\b", text)
                if not re.match(r"(192\.168|10|172\.16|169\.254|100\.64|224|239|0)\.|255\.255\.255\.255", ip)]
    return _report(not bad, f"no public addresses in the firewall files (found={bad})")


def main() -> int:
    results = [
        test_stage_variable(),
        test_module_call(),
        test_nic_flag(),
        test_allow_out(),
        test_allow_in(),
        test_setting_defaults(),
        test_drop_list(),
        test_rule_order(),
        test_rule_cells_wired(),
        test_options_and_enable_last(),
        test_ipset(),
        test_runbook(),
        test_no_public_addresses(),
    ]
    total, passed = len(results), sum(results)
    print(f"{'PASS' if passed == total else 'FAIL'}: {passed}/{total}")
    return 0 if passed == total else 1


if __name__ == "__main__":
    sys.exit(main())
