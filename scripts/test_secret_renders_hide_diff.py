"""Every task that renders a vault secret into a file carries `diff: false`.

`ansible-playbook --diff` prints a template's before/after text. A template whose
Jinja reads a `vault_*` variable would put that secret on the operator's terminal
the first time the rendered file changes (gitlab-runner tokens, the CT 111 .env,
the blackbox Plex token). `diff: false` on the task hides the text but still reports
changed. Census over the templates, not a list of known tasks, so a new secret
template is held to the same rule. Text-based, stdlib only (PyYAML is not
guaranteed in the gate venv).
"""

import pathlib
import re
import sys

REPO_ROOT = pathlib.Path(__file__).resolve().parent.parent
ANSIBLE = REPO_ROOT / "ansible"
ROLES = ANSIBLE / "roles"

# A vault_ name inside a Jinja expression or statement; comments outside Jinja
# (env.j2 names its vault keys in `#` lines) do not count.
JINJA_VAULT = re.compile(r"\{[{%][^}]*?\bvault_\w+")
TASK_START = re.compile(r"^(\s*)- name:")
TEMPLATE_MODULE = re.compile(r"^\s*(ansible\.builtin\.)?template:\s*$")
SRC = re.compile(r"^\s*src:\s*[\"']?([^\"'\s]+)[\"']?\s*$")


def _report(ok: bool, msg: str) -> bool:
    print(f"{'OK' if ok else 'FAIL'}: {msg}")
    return ok


def secret_templates() -> set[tuple[str, str]]:
    found = set()
    for tpl in sorted(ROLES.glob("*/templates/**/*")):
        if tpl.is_file() and JINJA_VAULT.search(tpl.read_text(errors="replace")):
            role = tpl.relative_to(ROLES).parts[0]
            found.add((role, str(tpl.relative_to(ROLES / role / "templates"))))
    return found


def template_tasks() -> list[dict]:
    """Each template task in roles/*/tasks: role, file, name, src, and whether a
    task-level `diff: false` sits at the task's keyword indent."""
    tasks = []
    for path in sorted(ROLES.glob("*/tasks/**/*.yml")):
        role = path.relative_to(ROLES).parts[0]
        lines = path.read_text().splitlines()
        starts = [(i, len(m.group(1))) for i, line in enumerate(lines) if (m := TASK_START.match(line))]
        for n, (i, indent) in enumerate(starts):
            end = starts[n + 1][0] if n + 1 < len(starts) else len(lines)
            block = lines[i:end]
            if not any(TEMPLATE_MODULE.match(b) for b in block):
                continue
            src = next((m.group(1) for b in block if (m := SRC.match(b))), None)
            keyword_indent = " " * (indent + 2)
            hides = any(re.fullmatch(rf"{keyword_indent}diff:\s*false\s*(#.*)?", b) for b in block)
            tasks.append({
                "role": role,
                "file": str(path.relative_to(REPO_ROOT)),
                "name": lines[i].split("name:", 1)[1].strip(),
                "src": src,
                "hides": hides,
            })
    return tasks


def test_census_not_vacuous(secrets: set) -> bool:
    return _report(bool(secrets), f"census finds templates that render vault_* values ({sorted(secrets)})")


def test_every_secret_template_is_rendered(secrets: set, tasks: list) -> bool:
    rendered = {(t["role"], t["src"]) for t in tasks}
    orphans = sorted(s for s in secrets if s not in rendered)
    return _report(not orphans, f"every secret template is found as a template task's src (unmatched: {orphans})")


def test_secret_renders_hide_diff(secrets: set, tasks: list) -> bool:
    leaking = [f"{t['file']}: {t['name']} (src {t['src']})" for t in tasks if (t["role"], t["src"]) in secrets and not t["hides"]]
    return _report(not leaking, f"every task rendering a vault secret sets task-level diff: false (leaking: {leaking})")


def test_no_vault_alias_outside_vault_files() -> bool:
    """The census reads vault_ names in templates, so a var that copies a vault
    value under another name would slip past it. Hold vars files to no aliases."""
    candidates = [ANSIBLE / "site.yml"]
    for pattern in ("group_vars/**/*.yml", "host_vars/**/*.yml", "inventory/**/*.yml", "roles/*/defaults/**/*.yml", "roles/*/vars/**/*.yml"):
        candidates += sorted(ANSIBLE.glob(pattern))
    aliases = []
    for path in candidates:
        if not path.is_file() or path.name == "vault.yml":
            continue
        for no, line in enumerate(path.read_text(errors="replace").splitlines(), 1):
            if JINJA_VAULT.search(line):
                aliases.append(f"{path.relative_to(REPO_ROOT)}:{no}")
    return _report(not aliases, f"no vars file aliases a vault_* value under another name (found: {aliases})")


def main() -> int:
    secrets = secret_templates()
    tasks = template_tasks()
    results = [
        test_census_not_vacuous(secrets),
        test_every_secret_template_is_rendered(secrets, tasks),
        test_secret_renders_hide_diff(secrets, tasks),
        test_no_vault_alias_outside_vault_files(),
    ]
    passed = sum(results)
    print(f"{passed}/{len(results)} passed")
    return 0 if passed == len(results) else 1


if __name__ == "__main__":
    sys.exit(main())
