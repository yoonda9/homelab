"""Shape tests for ansible/roles/youtrack (youtrack-server Step 2).

Skeleton slice: defaults (every design §5.2 variable) and the meta dependency on
geerlingguy.docker. Later rows add tasks, compose and guard-logic checks.
Text-based, stdlib only (PyYAML is not guaranteed in the gate venv).
"""

import pathlib
import re
import sys

REPO_ROOT = pathlib.Path(__file__).resolve().parent.parent
ROLE = REPO_ROOT / "ansible" / "roles" / "youtrack"

PIN_RE = r"jetbrains/youtrack:\d+\.\d+\.\d+@sha256:[0-9a-f]{64}"


def _read(rel: str) -> str:
    p = ROLE / rel
    return p.read_text() if p.is_file() else ""


def _report(ok: bool, msg: str) -> bool:
    print(f"{'OK' if ok else 'FAIL'}: {msg}")
    return ok


def _default(name: str) -> str | None:
    m = re.search(rf"^{re.escape(name)}:[ \t]*(.*)$", _read("defaults/main.yml"), re.M)
    return m.group(1).strip() if m else None


def test_layout() -> bool:
    missing = [f for f in ("defaults/main.yml", "meta/main.yml") if not (ROLE / f).is_file()]
    return _report(not missing, f"role has defaults and meta (missing: {missing})")


def test_every_variable_in_defaults() -> bool:
    names = [
        "youtrack_image", "youtrack_root", "youtrack_uid", "youtrack_gid",
        "youtrack_base_url", "youtrack_listen_port", "youtrack_jvm_options",
        "youtrack_stop_grace", "youtrack_allow_upgrade",
        "youtrack_upgrade_backup_max_age_min", "vm_harden_needrestart_exclude",
    ]
    missing = [n for n in names if _default(n) is None]
    return _report(not missing, f"defaults/main.yml defines every §5.2 variable (missing: {missing})")


def test_image_pinned_by_tag_and_digest() -> bool:
    v = _default("youtrack_image") or ""
    return _report(bool(re.fullmatch(rf"[\"']?{PIN_RE}[\"']?", v)), "youtrack_image carries both a version tag and a sha256 digest")


def test_scalar_values() -> bool:
    want = {
        "youtrack_root": "/srv/youtrack",
        "youtrack_uid": "13001",
        "youtrack_gid": "13001",
        "youtrack_base_url": "https://youtrack.yoonnation.com",
        "youtrack_listen_port": "8080",
        "youtrack_stop_grace": "60s",
        "youtrack_allow_upgrade": "false",
        "youtrack_upgrade_backup_max_age_min": "60",
    }
    bad = {k: _default(k) for k, v in want.items() if (_default(k) or "").strip("\"'") != v}
    return _report(not bad, f"defaults carry the §5.2 values (wrong: {bad})")


def test_jvm_options_and_needrestart() -> bool:
    t = _read("defaults/main.yml")
    jvm = re.search(r"^youtrack_jvm_options:\s*\n((?:[ \t]+-.*\n?)+)", t, re.M)
    j = jvm.group(1) if jvm else ""
    jvm_ok = "-Ddisable.configuration.wizard.on.upgrade=true" in j and "-Djetbrains.hub.auth.login.throttling.enabled=true" in j
    nr = _default("vm_harden_needrestart_exclude") or ""
    nr_ok = bool(re.search(r"docker", nr) and re.search(r"containerd", nr)) or bool(
        re.search(r"^vm_harden_needrestart_exclude:[^\n]*\n\s+- docker\s*\n\s+- containerd", t, re.M)
    )
    return _report(jvm_ok and nr_ok, "both -J options and the docker/containerd needrestart exclusions are defaults")


def test_meta_depends_on_geerlingguy_docker() -> bool:
    m = _read("meta/main.yml")
    ok = (
        "role: geerlingguy.docker" in m
        and re.search(r"docker_packages_state:\s*present", m)
        and re.search(r"docker_daemon_options:\s*\{\}", m)
        and re.search(r"docker_restart_handler_state:\s*started", m)
        and re.search(r"docker_users:\s*\[\]", m)
    )
    return _report(bool(ok), "meta/main.yml depends on geerlingguy.docker with the runner's four parameters")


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
