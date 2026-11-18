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
    missing = [f for f in ("defaults/main.yml", "meta/main.yml", "tasks/main.yml") if not (ROLE / f).is_file()]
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


def test_dirs_task() -> bool:
    t = _read("tasks/dirs.yml")
    main = _read("tasks/main.yml")
    subdirs = all(d in t for d in ("data", "conf", "logs", "backups"))
    modes = bool(re.search(r"mode:\s*[\"']0750[\"']", t))
    owner = "youtrack_uid" in t and "youtrack_gid" in t
    no_acl = not re.search(r"ansible\.posix\.acl|setfacl|^\s*acl:", t, re.M)
    wired = bool(re.search(r"import_tasks:\s*dirs\.yml", main))
    ok = subdirs and modes and owner and no_acl and wired
    return _report(ok, "dirs.yml makes data/conf/logs/backups 0750 as youtrack_uid:gid, no ACL, wired from main.yml")


def test_compose_template() -> bool:
    c = _read("templates/compose.yml.j2")
    t = _read("tasks/compose.yml")
    main = _read("tasks/main.yml")
    checks = {
        "image var": "image: \"{{ youtrack_image }}\"" in c,
        "container_name": "container_name: youtrack" in c,
        "grace var": "stop_grace_period: \"{{ youtrack_stop_grace }}\"" in c,
        "port": bool(re.search(r"ports:\s*\[?.*\{\{ youtrack_listen_port \}\}:8080", c, re.S)),
        "four mounts": all(
            re.search(rf"{{{{ youtrack_root }}}}/{d}:/opt/youtrack/{d}\b", c) for d in ("data", "conf", "logs", "backups")
        ),
        "bounded logs": "json-file" in c and 'max-size: "10m"' in c and 'max-file: "3"' in c,
        "restart": "restart: unless-stopped" in c,
        "renders to root": "compose.yml.j2" in t and "{{ youtrack_root }}/compose.yml" in t,
        "wired": bool(re.search(r"import_tasks:\s*compose\.yml", main)),
    }
    bad = [k for k, v in checks.items() if not v]
    return _report(not bad, f"compose template matches §5.3 (failing: {bad})")


def test_upgrade_guard_task() -> bool:
    t = _read("tasks/upgrade_guard.yml")
    main = _read("tasks/main.yml")
    checks = {
        "helper exists": (ROLE / "files" / "upgrade_guard.py").is_file(),
        "pin passed": "--pin '{{ youtrack_image }}'" in t,
        "stamp under root": "{{ youtrack_root }}/.deployed-image" in t,
        "backups dir": "{{ youtrack_root }}/backups" in t,
        "max age var": "youtrack_upgrade_backup_max_age_min" in t,
        "allow var": "youtrack_allow_upgrade" in t,
        "runs in check mode, never changed": "check_mode: false" in t and "changed_when: false" in t,
        "wired": bool(re.search(r"import_tasks:\s*upgrade_guard\.yml", main)),
        "tar -tzf": "tar" in _read("files/upgrade_guard.py") and "-tzf" in _read("files/upgrade_guard.py"),
    }
    bad = [k for k, v in checks.items() if not v]
    return _report(not bad, f"upgrade_guard.yml wires the helper with the stamp, backups and allow flag (failing: {bad})")


def test_main_order() -> bool:
    main = _read("tasks/main.yml")
    names = re.findall(r"import_tasks:\s*(\w+)\.yml", main)
    order = ["dirs", "upgrade_guard", "compose", "configure", "run"]
    return _report(names == order, f"main.yml imports tasks in design order (got {names})")


def test_run_task() -> bool:
    t = _read("tasks/run.yml")
    compose = _read("tasks/compose.yml")
    checks = {
        "inspects State.Running": "State.Running" in t,
        "compares image": "Config.Image" in t and "{{ youtrack_image }}" in t,
        "config drift from compose render": "youtrack_compose_render" in t and "youtrack_compose_render" in compose,
        "configure drift": "youtrack_configure_wanted" in t,
        "compose up -d": "compose.yml up -d" in t,
        "waits 200/302/401": "status_code: [200, 302, 401]" in t and "status in [200, 302, 401]" in t and "127.0.0.1:{{ youtrack_listen_port }}" in t,
        "retries": "retries:" in t and "until:" in t,
        "stamp written": "{{ youtrack_root }}/.deployed-image" in t and "content: " in t,
        "stamp after wait": t.find("until:") != -1 and t.find(".deployed-image") > t.find("until:"),
        "wired": bool(re.search(r"import_tasks:\s*run\.yml", _read("tasks/main.yml"))),
    }
    bad = [k for k, v in checks.items() if not v]
    return _report(not bad, f"run.yml matches design 4.4 row 5 (failing: {bad})")


def test_configure_task() -> bool:
    t = _read("tasks/configure.yml")
    main = _read("tasks/main.yml")
    checks = {
        "stamp under conf/": "{{ youtrack_root }}/conf/.homelab-configure-args" in t,
        "stamp not at root": not re.search(r"\{\{ youtrack_root \}\}/\.homelab-configure-args", t),
        "jvmoptions trigger": "{{ youtrack_root }}/conf/youtrack.jvmoptions" in t,
        "base url arg": "--base-url={{ youtrack_base_url }}" in t,
        "both -J via var": "youtrack_jvm_options" in t and "-J" in t,
        "runs the pinned image": "docker run --rm" in t and "{{ youtrack_root }}/conf:/opt/youtrack/conf" in t and "{{ youtrack_image }}" in t and " configure" in t,
        "no D11 switch": "single_call" not in t and "D11" not in t and _default("youtrack_configure_single_call") is None,
        "exactly one configure run": len(re.findall(r"docker run --rm", t)) == 1
            and re.search(r"configure \{\{ youtrack_configure_base_args \}\} \{\{ youtrack_configure_jvm_args \}\}", t) is not None,
        "graceful stop": "compose.yml stop -t {{ youtrack_stop_grace" in t and not re.search(r"docker\s+(kill|rm\s+-f)", t),
        "stamp written": "copy:" in t or "ansible.builtin.copy" in t,
        "wired": bool(re.search(r"import_tasks:\s*configure\.yml", main)),
    }
    bad = [k for k, v in checks.items() if not v]
    return _report(not bad, f"configure.yml matches design 4.4 row 4 (failing: {bad})")


def test_configure_removes_stale_jvmoptions() -> bool:
    """configure -J options accumulate (measured on VM 112); a dropped entry stays active
    unless youtrack.jvmoptions is deleted before the run, after the stop, under the same guard."""
    t = _read("tasks/configure.yml")
    tasks = re.split(r"(?m)^- name:", t)[1:]
    rm = [i for i, b in enumerate(tasks)
          if re.search(r"state:\s*absent", b) and "{{ youtrack_root }}/conf/youtrack.jvmoptions" in b
          and "youtrack_configure_wanted | bool" in b]
    run = [i for i, b in enumerate(tasks) if "docker run --rm" in b]
    stop = [i for i, b in enumerate(tasks) if "compose.yml stop" in b]
    ok = bool(rm and run and stop) and stop[0] < rm[0] < run[0]
    return _report(ok, f"configure.yml deletes stale jvmoptions between stop and run (rm={rm}, stop={stop}, run={run})")


def test_no_ungraceful_docker_stop() -> bool:
    bad = []
    for f in sorted((ROLE / "tasks").glob("*.yml")):
        for line in f.read_text().splitlines():
            if re.search(r"docker\s+stop\b", line) and "-t 60" not in line and "-t {{" not in line:
                bad.append(f"{f.name}: {line.strip()}")
    return _report(not bad, f"no docker stop without -t 60 (bad: {bad})")


def test_listen_port_equals_firewall_dport() -> bool:
    port = _default("youtrack_listen_port")
    fw = (REPO_ROOT / "tofu" / "youtrack_firewall.tf").read_text()
    m = re.search(r'dport\s*=\s*"(\d+)"\s*\n\s*comment\s*=\s*"youtrack from traefik', fw)
    return _report(bool(port) and bool(m) and m.group(1) == port,
                   f"youtrack_listen_port ({port}) equals the traefik ingress dport in youtrack_firewall.tf ({m and m.group(1)})")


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
