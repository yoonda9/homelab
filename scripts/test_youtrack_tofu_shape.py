"""Shape tests for the YouTrack VM 112 root tofu wiring (youtrack-server Step 1, VM half).

Text-parsed (stdlib only): the `youtrack` map in tofu/locals.tf drives a
`for_each` call of modules/dev_vm in tofu/main.tf; the operator-keys
precondition is the shared `terraform_data.service_vm_operator_keys` (renamed
from the runner-specific name, kept in state by a `moved {}` block) and both
service VM modules depend on it; the root `youtrack` output feeds inventory.
The firewall half lives in the firewall task's additions to this file.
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


def main() -> int:
    results = [
        test_map_entry_fields(),
        test_call_inputs(),
        test_renamed_precondition_and_moved(),
        test_both_modules_depend_on_precondition(),
        test_root_output(),
    ]
    total, passed = len(results), sum(results)
    if passed == total:
        print(f"PASS: {passed}/{total}")
        return 0
    print(f"FAIL: {total - passed}/{total} checks failed")
    return 1


if __name__ == "__main__":
    sys.exit(main())
