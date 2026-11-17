"""Shape guard for the Python dependency declaration.

Ten shape tests import PyYAML, but the gate's `.venv` was created empty, so a
fresh worktree failed with `ModuleNotFoundError: No module named 'yaml'`.
PyYAML must therefore be DECLARED (not merely present on someone's machine):

- pyproject.toml `[project].dependencies` pins pyyaml EXACTLY (`==`, never
  `>=`/`~=`/unpinned), matching the repo's exact-pin convention;
- uv.lock has a `[[package]] name = "pyyaml"` at that same version;
- uv.lock's `homelab` package lists pyyaml among its dependencies, so
  `uv sync --locked` installs it.

Dual-mode (module-level test_*()->bool + main()->int), stdlib only (tomllib).
"""

import pathlib
import re
import sys
import tomllib

REPO_ROOT = pathlib.Path(__file__).resolve().parent.parent
PYPROJECT = REPO_ROOT / "pyproject.toml"
LOCK = REPO_ROOT / "uv.lock"


def _pinned_version():
    """Return the exact pyyaml version pinned in pyproject, or None."""
    deps = tomllib.loads(PYPROJECT.read_text())["project"].get("dependencies", [])
    for dep in deps:
        m = re.fullmatch(r"\s*pyyaml\s*==\s*(\d+(?:\.\d+)*)\s*", dep, re.IGNORECASE)
        if m:
            return m.group(1)
    return None


def _lock_packages():
    return {p["name"]: p for p in tomllib.loads(LOCK.read_text())["package"]}


def test_pyproject_pins_pyyaml_exactly() -> bool:
    ver = _pinned_version()
    if ver is None:
        print("FAIL: pyproject.toml [project].dependencies has no exact `pyyaml==X.Y.Z`")
        return False
    print(f"OK: pyproject.toml pins pyyaml=={ver}")
    return True


def test_lock_has_same_pyyaml_version() -> bool:
    ver = _pinned_version()
    pkg = _lock_packages().get("pyyaml")
    if pkg is None:
        print("FAIL: uv.lock has no [[package]] name = \"pyyaml\"")
        return False
    if pkg.get("version") != ver:
        print(f"FAIL: uv.lock pyyaml version {pkg.get('version')!r} != pinned {ver!r}")
        return False
    print(f"OK: uv.lock pyyaml version {ver} matches the pin")
    return True


def test_lock_homelab_depends_on_pyyaml() -> bool:
    home = _lock_packages().get("homelab")
    names = [d.get("name") for d in (home or {}).get("dependencies", [])]
    if "pyyaml" not in names:
        print(f"FAIL: uv.lock homelab dependencies {names} do not name pyyaml")
        return False
    print("OK: uv.lock homelab package depends on pyyaml")
    return True


def main() -> int:
    tests = [
        test_pyproject_pins_pyyaml_exactly,
        test_lock_has_same_pyyaml_version,
        test_lock_homelab_depends_on_pyyaml,
    ]
    results = [t() for t in tests]
    return 0 if all(results) else 1


if __name__ == "__main__":
    sys.exit(main())
