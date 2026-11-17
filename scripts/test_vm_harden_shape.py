"""Shape tests for ansible/roles/vm_harden (youtrack-server Step 1).

Shared VM hardening role: sshd drop-in, cloud-init drop-in removal, admin
password lock, optional needrestart excludes. Text-based, stdlib only.
"""

import pathlib
import re
import sys

REPO_ROOT = pathlib.Path(__file__).resolve().parent.parent
ROLE = REPO_ROOT / "ansible" / "roles" / "vm_harden"
FILES = ("defaults/main.yml", "tasks/main.yml", "handlers/main.yml", "templates/needrestart.conf.j2", "meta/main.yml")


def _read(rel: str) -> str:
    p = ROLE / rel
    return p.read_text() if p.is_file() else ""


def _report(ok: bool, msg: str) -> bool:
    print(f"{'OK' if ok else 'FAIL'}: {msg}")
    return ok


def test_layout() -> bool:
    missing = [f for f in FILES if not (ROLE / f).is_file()]
    return _report(not missing, f"role has its five files (missing: {missing})")


def test_sshd_dropin() -> bool:
    t = _read("tasks/main.yml")
    ok = (
        "dest: /etc/ssh/sshd_config.d/00-homelab-hardening.conf" in t
        and "# Managed by Ansible (roles/vm_harden). Sorts first, so it wins." in t
        and bool(re.search(r"^\s+PasswordAuthentication no$", t, re.M))
        and bool(re.search(r"^\s+KbdInteractiveAuthentication no$", t, re.M))
        and bool(re.search(r"^\s+PermitRootLogin no$", t, re.M))
        and "mode: \"0644\"" in t
    )
    return _report(ok, "tasks write 00-homelab-hardening.conf with the comment and all three directives")


def test_validate_and_notify() -> bool:
    t = _read("tasks/main.yml")
    validate = "validate: /usr/sbin/sshd -t -f %s" in t
    notifies = len(re.findall(r"notify:\s*Restart ssh\s*$", t, re.M)) >= 2
    return _report(validate and notifies, "drop-in is validated with sshd -t; both ssh tasks notify Restart ssh")


def test_cloud_init_removed() -> bool:
    t = _read("tasks/main.yml")
    ok = bool(re.search(r"path:\s*/etc/ssh/sshd_config\.d/50-cloud-init\.conf\s*\n(?:\s+\S.*\n)*?\s+state:\s*absent", t))
    return _report(ok, "50-cloud-init.conf is state: absent")


def test_user_locked() -> bool:
    t = _read("tasks/main.yml")
    ok = bool(re.search(r"name:\s*\"\{\{ vm_harden_admin_user \}\}\"\n\s+password_lock:\s*true", t))
    return _report(ok, "password_lock on vm_harden_admin_user")


def test_needrestart_gated() -> bool:
    t = _read("tasks/main.yml")
    stat_m = re.search(r"ansible\.builtin\.stat:\n\s+path:\s*/usr/sbin/needrestart\n\s+register:\s*(\w+)", t)
    reg = stat_m.group(1) if stat_m else None
    tmpl_m = re.search(r"ansible\.builtin\.template:\n(?:\s+\S.*\n)*?\s+dest:\s*/etc/needrestart/conf\.d/50-vm-harden\.conf\n((?:\s+\S.*\n?)*)", t)
    when_m = re.search(r"^\s+when:\s*(.+?)\s*$", tmpl_m.group(1), re.M) if tmpl_m else None
    want = f"vm_harden_needrestart_exclude | length > 0 and {reg}.stat.exists" if reg else None
    ok = bool(tmpl_m) and bool(when_m) and when_m.group(1) == want
    return _report(ok, "needrestart template (dest 50-vm-harden.conf) only when the list is non-empty and needrestart is installed")


def test_needrestart_template() -> bool:
    t = _read("templates/needrestart.conf.j2")
    ok = "for unit in vm_harden_needrestart_exclude" in t and "$nrconf{override_rc}" in t
    return _report(ok, "needrestart template renders one override_rc entry per unit")


def test_defaults() -> bool:
    d = _read("defaults/main.yml")
    ok = bool(re.search(r"^vm_harden_admin_user:\s*user\s*$", d, re.M)) and bool(re.search(r"^vm_harden_needrestart_exclude:\s*\[\]\s*$", d, re.M))
    return _report(ok, "defaults declare vm_harden_admin_user and vm_harden_needrestart_exclude")


def test_handler() -> bool:
    h = _read("handlers/main.yml")
    ok = bool(re.search(r"^- name: Restart ssh\n\s+ansible\.builtin\.service:\n\s+name: ssh\n\s+state: restarted", h, re.M))
    return _report(ok, "handler Restart ssh exists")


def test_meta_no_dependencies() -> bool:
    m = _read("meta/main.yml")
    return _report("galaxy_info:" in m and "dependencies:" not in m.replace("# dependencies", ""), "meta has galaxy_info and no dependencies")


def test_no_cross_role_src() -> bool:
    bad = [p.name for p in ROLE.rglob("*.yml") if re.search(r"\bsrc:\s*\S*roles/", p.read_text()) or "../" in p.read_text()]
    return _report(not bad, f"no cross-role src references (offenders: {bad})")


def main() -> int:
    results = [fn() for name, fn in sorted(globals().items()) if name.startswith("test_") and callable(fn)]
    passed = sum(results)
    total = len(results)
    if passed == total:
        print(f"PASS: {passed}/{total}")
        return 0
    print(f"FAIL: {total - passed}/{total} checks failed")
    return 1


if __name__ == "__main__":
    sys.exit(main())
