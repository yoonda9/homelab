"""Shape tests for roles/tailscale_node (docs/runbooks/plex-tailscale.md).

The role installs tailscaled from the vendor repo and joins nothing: `tailscale up`
is the operator's, so no auth key may appear here. The TUN assert must run before the
install, or a guest without the device fails inside the package's own start.
"""

import pathlib
import sys

import yaml

ANSIBLE = pathlib.Path(__file__).resolve().parent.parent / "ansible"
ROLE = ANSIBLE / "roles" / "tailscale_node"


def _tasks() -> list:
    return yaml.safe_load((ROLE / "tasks" / "main.yml").read_text())


def _index(tasks: list, module: str, **want) -> int:
    for i, task in enumerate(tasks):
        args = task.get(f"ansible.builtin.{module}")
        if isinstance(args, dict) and all(args.get(k) == v for k, v in want.items()):
            return i
    return -1


def test_tun_asserted_before_install() -> bool:
    tasks = _tasks()
    stat = _index(tasks, "stat", path="/dev/net/tun")
    check = next((i for i, t in enumerate(tasks) if "ansible.builtin.assert" in t), -1)
    install = _index(tasks, "apt", name="tailscale", state="present")
    that = tasks[check]["ansible.builtin.assert"]["that"] if check >= 0 else []
    reads = "tailscale_node_tun.stat.exists" in that and tasks[stat].get("register") == "tailscale_node_tun"
    ok = 0 <= stat < check < install and reads
    print(f"{'OK' if ok else 'FAIL'}: /dev/net/tun asserted before install ({stat} < {check} < {install}, reads={reads})")
    return ok


def test_repo_is_verified() -> bool:
    tasks = _tasks()
    key = _index(tasks, "get_url", dest="/etc/apt/keyrings/tailscale.gpg")
    repo = _index(tasks, "deb822_repository", signed_by="/etc/apt/keyrings/tailscale.gpg")
    args = tasks[repo]["ansible.builtin.deb822_repository"] if repo >= 0 else {}
    url = yaml.safe_load((ROLE / "defaults" / "main.yml").read_text())["tailscale_node_repo"]
    ok = 0 <= key < repo and "trusted" not in args and url.startswith("https://pkgs.tailscale.com/")
    print(f"{'OK' if ok else 'FAIL'}: the Tailscale repo is signed_by its key, never trusted (url={url})")
    return ok


def test_no_join_and_no_key() -> bool:
    text = "\n".join(p.read_text() for p in ROLE.rglob("*.yml")).lower()
    modules = {k for t in _tasks() for k in t if k.startswith("ansible.builtin.")}
    found = [w for w in ("authkey", "auth_key", "auth-key", "tskey", "vault_") if w in text]
    runs = sorted(modules & {"ansible.builtin.command", "ansible.builtin.shell", "ansible.builtin.raw"})
    ok = not found and not runs
    print(f"{'OK' if ok else 'FAIL'}: the role joins nothing and names no key (found={found}, runs={runs})")
    return ok


def test_service_enabled() -> bool:
    ok = _index(_tasks(), "systemd", name="tailscaled", enabled=True, state="started") >= 0
    print(f"{'OK' if ok else 'FAIL'}: tailscaled enabled and started")
    return ok


def test_applied_to_plex_only_after_plex() -> bool:
    plays = yaml.safe_load((ANSIBLE / "site.yml").read_text())
    using = {p["hosts"]: p["roles"] for p in plays if "tailscale_node" in p.get("roles", [])}
    ok = using == {"plex": ["plex", "tailscale_node"]}
    print(f"{'OK' if ok else 'FAIL'}: site.yml applies tailscale_node to plex, after plex ({using})")
    return ok


def main() -> int:
    results = [
        test_tun_asserted_before_install(),
        test_repo_is_verified(),
        test_no_join_and_no_key(),
        test_service_enabled(),
        test_applied_to_plex_only_after_plex(),
    ]
    print(f"{'PASS' if all(results) else 'FAIL'}: {sum(results)}/{len(results)}")
    return 0 if all(results) else 1


if __name__ == "__main__":
    sys.exit(main())
