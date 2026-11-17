"""Shape tests for the YouTrack VM 112 root tofu wiring (youtrack-server Step 1, VM half).

Text-parsed (stdlib only): the `youtrack` map in tofu/locals.tf drives a
`for_each` call of modules/dev_vm in tofu/main.tf; the operator-keys
precondition is the shared `terraform_data.service_vm_operator_keys` (renamed
from the runner-specific name, kept in state by a `moved {}` block) and both
service VM modules depend on it; the root `youtrack` output feeds inventory.
The firewall half (tofu/youtrack_firewall.tf) is pinned by the test_fw_* claims.
"""

import pathlib
import re
import sys

REPO_ROOT = pathlib.Path(__file__).resolve().parent.parent
TOFU = REPO_ROOT / "tofu"


def _read(name: str) -> str:
    f = TOFU / name
    return f.read_text() if f.is_file() else ""


def _block(body: str, header: str) -> str:
    """Brace-balanced body of the first block whose header matches the regex."""
    m = re.search(header + r"\s*\{", body)
    if not m:
        return ""
    depth, i = 1, m.end()
    while i < len(body) and depth:
        depth += {"{": 1, "}": -1}.get(body[i], 0)
        i += 1
    return body[m.end():i - 1]


def _report(ok: bool, msg: str) -> bool:
    print(f"{'OK' if ok else 'FAIL'}: {msg}")
    return ok


def _call() -> str:
    return _block(_read("main.tf"), r'module\s+"youtrack"')


def test_map_entry_fields() -> bool:
    m = _block(_read("locals.tf"), r"\byoutrack\s*=")
    keys = re.findall(r'^\s*"([^"]+)"\s*=\s*\{', m, re.M)
    entry = _block(m, r'"youtrack-pve"\s*=')
    want = {
        "node": r'^\s*node\s*=\s*"pve"\s*$',
        "vm_id": r"^\s*vm_id\s*=\s*112\s*$",
        "ip_cidr": r'^\s*ip_cidr\s*=\s*"192\.168\.1\.112/24"\s*$',
        "cores": r"^\s*cores\s*=\s*2\s*$",
        "memory_mb": r"^\s*memory_mb\s*=\s*4096\s*$",
        "disk_gb": r"^\s*disk_gb\s*=\s*40\s*$",
    }
    bad = [k for k, rx in want.items() if not re.search(rx, entry, re.M)]
    return _report(not bad and keys == ["youtrack-pve"], f"youtrack map has exactly youtrack-pve with node/vm_id/ip_cidr/size (keys={keys}, bad={bad})")


def test_call_inputs() -> bool:
    call = _call()
    want = {
        "for_each": r"^\s*for_each\s*=\s*local\.youtrack\s*$",
        "source": r'^\s*source\s*=\s*"\./modules/dev_vm"\s*$',
        "name": r"^\s*name\s*=\s*each\.key\s*$",
        "os": r'^\s*os\s*=\s*"ubuntu26"\s*$',
        "template_id": r"^\s*template_id\s*=\s*local\.template_ids\.ubuntu26\s*$",
        "node": r"^\s*node\s*=\s*each\.value\.node\s*$",
        "vm_id": r"^\s*vm_id\s*=\s*each\.value\.vm_id\s*$",
        "cores": r"^\s*cores\s*=\s*each\.value\.cores\s*$",
        "memory_mb": r"^\s*memory_mb\s*=\s*each\.value\.memory_mb\s*$",
        "disk_gb": r"^\s*disk_gb\s*=\s*each\.value\.disk_gb\s*$",
        "ipv4_cidr": r"^\s*ipv4_cidr\s*=\s*each\.value\.ip_cidr\s*$",
        "ipv4_gateway": r"^\s*ipv4_gateway\s*=\s*local\.net\.gateway\s*$",
        "dns_servers": r"^\s*dns_servers\s*=\s*local\.net\.dns_servers\s*$",
        "dns_domain": r"^\s*dns_domain\s*=\s*local\.net\.dns_domain\s*$",
        "ssh_public_keys": r"^\s*ssh_public_keys\s*=\s*local\.operator_ssh_keys\s*$",
        "firewall": r"^\s*firewall\s*=\s*true\b",
    }
    bad = [k for k, rx in want.items() if not re.search(rx, call, re.M)]
    return _report(not bad, f"module youtrack inputs come from the entry / shared locals (bad={bad})")


def test_renamed_precondition_and_moved() -> bool:
    body = _read("main.tf")
    guard = _block(body, r'resource\s+"terraform_data"\s+"service_vm_operator_keys"')
    pre = _block(guard, r"\bprecondition")
    mv = _block(body, r"\bmoved")
    msg = re.search(r'error_message\s*=\s*"([^"]*)"', pre)
    ok = (
        re.search(r"length\(local\.operator_ssh_keys\)\s*>\s*0", pre) is not None
        and msg is not None
        and "gitlab-runner" not in msg.group(1)
        and re.search(r"\bfrom\s*=\s*terraform_data\.gitlab_runner_operator_keys\s*$", mv, re.M) is not None
        and re.search(r"\bto\s*=\s*terraform_data\.service_vm_operator_keys\s*$", mv, re.M) is not None
        and len(re.findall(r"gitlab_runner_operator_keys", re.sub(r"(?m)^\s*#.*$", "", body))) == 1  # only the moved.from
    )
    return _report(ok, "precondition renamed to service_vm_operator_keys (generic message) with a moved block from the old name")


def test_both_modules_depend_on_precondition() -> bool:
    rx = r"^\s*depends_on\s*=\s*\[\s*terraform_data\.service_vm_operator_keys\s*\]\s*$"
    gl = _block(_read("main.tf"), r'module\s+"gitlab_runner"')
    ok = re.search(rx, _call(), re.M) is not None and re.search(rx, gl, re.M) is not None
    return _report(ok, "modules gitlab_runner and youtrack both depend_on service_vm_operator_keys")


def test_root_output() -> bool:
    out = _block(_read("outputs.tf"), r'output\s+"youtrack"')
    ok = (
        re.search(r"for\s+k\s*,\s*m\s+in\s+module\.youtrack\s*:", out) is not None
        and re.search(r"\bipv4\s*=\s*m\.ipv4_configured\b", out) is not None
        and re.search(r"\bvm_id\s*=\s*m\.vm_id\b", out) is not None
    )
    return _report(ok, "root output youtrack maps each module instance to {ipv4, vm_id}")


FW_FILE = "youtrack_firewall.tf"
FW_TYPE = re.compile(r'resource\s+"(proxmox_(?:virtual_environment_)?[a-z_]*firewall[a-z_]*)"\s+"([^"]+)"\s*\{')


def _fw_resources() -> list:
    """(type, name, body) for every firewall resource in youtrack_firewall.tf."""
    text = _read(FW_FILE)
    out = []
    for m in FW_TYPE.finditer(text):
        depth, i = 1, m.end()
        while i < len(text) and depth:
            depth += {"{": 1, "}": -1}.get(text[i], 0)
            i += 1
        out.append((m.group(1), m.group(2), text[m.end():i - 1]))
    return out


def _fw(rtype: str, name: str) -> str:
    for t, n, b in _fw_resources():
        if t == "proxmox_virtual_environment_firewall_" + rtype and n == name:
            return b
    return ""


def test_fw_variable() -> bool:
    v = _block(_read(FW_FILE), r'variable\s+"youtrack_firewall_stage"')
    ok = (
        re.search(r"^\s*type\s*=\s*number\s*$", v, re.M) is not None
        and re.search(r"^\s*default\s*=\s*1\s*$", v, re.M) is not None
        and re.search(r"condition\s*=[^\n]*contains\(\s*\[\s*0\s*,\s*1\s*\]\s*,\s*var\.youtrack_firewall_stage\s*\)", v) is not None
    )
    return _report(ok, "variable youtrack_firewall_stage is a number, default 1, validated to exactly [0, 1]")


def test_fw_gating_and_names() -> bool:
    res = _fw_resources()
    gate = r"^\s*for_each\s*=\s*var\.youtrack_firewall_stage\s*>=\s*1\s*\?\s*local\.youtrack\s*:\s*\{\}\s*$"
    ungated = [f"{t}.{n}" for t, n, b in res if not re.search(gate, b, re.M)]
    names = sorted((t.rsplit("_", 1)[-1], n) for t, n, _b in res)
    want = [("ipset", "youtrack_ipfilter"), ("options", "youtrack"), ("rules", "youtrack")]
    collide = [n for _t, n, _b in res if n in ("vm", "ipfilter")]
    ok = bool(res) and not ungated and names == want and not collide
    return _report(ok, f"firewall resources: for_each over local.youtrack at stage >= 1, names exactly {want} (ungated={ungated}, names={names}, collide={collide})")


def _assign(body: str, key: str):
    m = re.search(r"^\s*" + key + r'\s*=\s*("[^"\n]*"|true|false)\s*$', body, re.M)
    return m.group(1) if m else None


def test_fw_options() -> bool:
    b = _fw("options", "youtrack")
    want = {"enabled": "true", "input_policy": '"DROP"', "output_policy": '"ACCEPT"', "macfilter": "true",
            "ipfilter": "true", "radv": "false", "dhcp": "false", "ndp": "false"}
    bad = {k: _assign(b, k) for k, v in want.items() if _assign(b, k) != v}
    return _report(not bad, f"options pin all eight cells (bad={bad})")


def test_fw_ipset() -> bool:
    b = _fw("ipset", "youtrack_ipfilter")
    cidr = _block(b, r"cidr")
    ok = (
        _assign(b, "name") == '"ipfilter-net0"'
        and re.search(r"^\s*name\s*=\s*split\(\"/\",\s*each\.value\.ip_cidr\)\[0\]\s*$", cidr, re.M) is not None
        and re.search(r"depends_on\s*=\s*\[\s*module\.youtrack\s*\]", b) is not None
    )
    return _report(ok, "ipset ipfilter-net0 holds the VM's own IP and depends on module.youtrack")


def _rules() -> list:
    """Ordered list of dicts (cells) for each rule block in the rules resource."""
    b = _fw("rules", "youtrack")
    out = []
    for m in re.finditer(r"^\s*rule\s*\{", b, re.M):
        body = _block(b[m.start():], r"rule")
        out.append({k: v.strip('"') if v.startswith('"') else v
                    for k, v in re.findall(r"^\s*([a-z_]+)\s*=\s*(.+?)\s*$", body, re.M)})
    return out


def test_fw_rules_egress() -> bool:
    rules = _rules()
    out = [r for r in rules if r.get("type") == "out"]
    dns_ok = (
        len(out) >= 2
        and (out[0].get("action"), out[0].get("proto"), out[0].get("dport"), out[0].get("dest")) == ("ACCEPT", "udp", "53", "local.net.gateway")
        and (out[1].get("action"), out[1].get("proto"), out[1].get("dport"), out[1].get("dest")) == ("ACCEPT", "tcp", "53", "local.net.gateway")
    )
    first_drop = next((i for i, r in enumerate(out) if r.get("action") == "DROP"), -1)
    accepts = [r for r in out if r.get("action") == "ACCEPT"]
    leaks = [r for r in accepts if "192.168.1.111" in r.get("dest", "") or "docker_host" in r.get("dest", "")]
    drops = [r.get("dest") for r in out if r.get("action") == "DROP"]
    want = {"10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16", "169.254.0.0/16", "100.64.0.0/10", "224.0.0.0/4", "255.255.255.255", "::/0"}
    ok = dns_ok and first_drop == 2 and len(accepts) == 2 and not leaks and set(drops) == want and len(drops) == len(want)
    return _report(ok, f"egress: both DNS ACCEPTs precede the DROPs, drops == the eight, no ACCEPT to .111 (drops={drops}, leaks={leaks})")


def test_fw_rules_ingress() -> bool:
    ins = [r for r in _rules() if r.get("type") == "in"]
    got = [(r.get("action"), r.get("proto"), r.get("dport"), r.get("source")) for r in ins]
    want = [("ACCEPT", "tcp", "22", "192.168.1.0/24"),
            ("ACCEPT", "tcp", "8080", 'split("/", local.net.docker_host_cidr)[0]')]
    return _report(got == want, f"ingress exactly 22 from the LAN and 8080 from the docker host (got={got})")


def test_fw_no_9100_no_pve_wide() -> bool:
    text = re.sub(r"(?m)^\s*#.*$", "", _read(FW_FILE))
    found = []
    for f in sorted(TOFU.rglob("*.tf")):
        if ".terraform" in f.parts:
            continue
        found += re.findall(r'resource\s+"(proxmox_(?:virtual_environment_)?(?:node_firewall|cluster_firewall|firewall_options_cluster))"', f.read_text())
    ok = "9100" not in text and not found
    return _report(ok, f"no 9100 in the firewall file; no datacenter/node firewall resource under tofu/ (found={found})")


def test_docker_host_cidr() -> bool:
    ok = re.search(r'^\s*docker_host_cidr\s*=\s*"192\.168\.1\.111/24"\s*$', _read("locals.tf"), re.M) is not None
    return _report(ok, "locals.tf docker_host_cidr is 192.168.1.111/24 (the 8080 source)")


def main() -> int:
    results = [
        test_map_entry_fields(),
        test_call_inputs(),
        test_renamed_precondition_and_moved(),
        test_both_modules_depend_on_precondition(),
        test_root_output(),
        test_fw_variable(),
        test_fw_gating_and_names(),
        test_fw_options(),
        test_fw_ipset(),
        test_fw_rules_egress(),
        test_fw_rules_ingress(),
        test_fw_no_9100_no_pve_wide(),
        test_docker_host_cidr(),
    ]
    total, passed = len(results), sum(results)
    if passed == total:
        print(f"PASS: {passed}/{total}")
        return 0
    print(f"FAIL: {total - passed}/{total} checks failed")
    return 1


if __name__ == "__main__":
    sys.exit(main())
