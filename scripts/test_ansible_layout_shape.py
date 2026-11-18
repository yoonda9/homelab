"""Shape tests for the ansible/ configuration layer (Step 4).

Per design §3 (repo layout), §4.3 (Ansible roles) and §Data Models
("Ansible inventory / group_vars") plus task-04 — verifies the ansible/
tree is wired together beside tofu/:

- ansible.cfg, site.yml, inventory/hosts.yml, group_vars/all/vars.yml,
  group_vars/all/vault.yml and roles/common/tasks/main.yml all exist;
- site.yml applies the `common` role;
- group_vars/all/vars.yml carries the required keys (domain, acme_resolver,
  public_services, internal_services);
- group_vars/all/vault.yml is Ansible-Vault-encrypted ($ANSIBLE_VAULT header);
- the secrets live under group_vars/all/ (scoped to the `all` group) and NOT
  at the top-level group_vars/vault.yml, which Ansible would map to a
  non-existent `vault` group so the vars would never load onto any host;
- ansible.cfg points its inventory at inventory/hosts.yml.

Dual-mode (module-level test_*()->bool + main()->int), stdlib only,
mirroring scripts/test_lxc_service_module_shape.py (mem-1781891042-4495).
Per mem-1781892715-142d the regexes anchor on the inner content
(the actual key/value), not just a section opener, so an empty stub
could not satisfy the check. The real gate is the standalone exit code.
"""

import pathlib
import re
import sys

REPO_ROOT = pathlib.Path(__file__).resolve().parent.parent
ANSIBLE = REPO_ROOT / "ansible"
PLEX_TASKS = ANSIBLE / "roles" / "plex" / "tasks" / "main.yml"
DOCKER_HOST_TASKS = ANSIBLE / "roles" / "docker_host" / "tasks" / "main.yml"
DOCKER_HOST_META = ANSIBLE / "roles" / "docker_host" / "meta" / "main.yml"
GEN_INVENTORY = REPO_ROOT / "scripts" / "gen_inventory.py"


def test_ansible_directory_exists() -> bool:
    ok = ANSIBLE.is_dir()
    print(f"{'OK' if ok else 'FAIL'}: ansible/ dir exists at {ANSIBLE}")
    return ok


def test_required_files_exist() -> bool:
    required = [
        "ansible.cfg",
        "site.yml",
        "inventory/hosts.yml",
        "group_vars/all/vars.yml",
        "group_vars/all/vault.yml",
        "roles/common/tasks/main.yml",
    ]
    missing = [f for f in required if not (ANSIBLE / f).is_file()]
    ok = not missing
    print(f"{'OK' if ok else 'FAIL'}: required ansible files present (missing={missing})")
    return ok


def test_secrets_scoped_to_all_group() -> bool:
    """Vault secrets must live under group_vars/all/ so they load onto every host.

    A file at group_vars/vault.yml maps to an Ansible group literally named
    `vault`; the inventory has no such group, so every vault_* var silently
    fails to load (empty CF_DNS_API_TOKEN / TUNNEL_TOKEN in the rendered .env).
    The fix is the canonical directory layout: group_vars/all/{vars,vault}.yml.
    This guards against the buggy top-level path being reintroduced.
    """
    stray = ANSIBLE / "group_vars" / "vault.yml"
    scoped = ANSIBLE / "group_vars" / "all" / "vault.yml"
    ok = scoped.is_file() and not stray.is_file()
    print(
        f"{'OK' if ok else 'FAIL'}: vault secrets scoped to group_vars/all/ "
        f"(all/vault.yml={scoped.is_file()} stray_top_level_vault={stray.is_file()})"
    )
    return ok


def test_cfg_points_at_inventory() -> bool:
    cfg = ANSIBLE / "ansible.cfg"
    if not cfg.is_file():
        print("FAIL: ansible.cfg points inventory at inventory/hosts.yml (ansible.cfg missing)")
        return False
    body = cfg.read_text()
    ok = re.search(r'(?m)^\s*inventory\s*=\s*\S*inventory/hosts\.yml', body) is not None
    print(f"{'OK' if ok else 'FAIL'}: ansible.cfg points inventory at inventory/hosts.yml")
    return ok


def test_site_applies_common_role() -> bool:
    site = ANSIBLE / "site.yml"
    if not site.is_file():
        print("FAIL: site.yml applies the common role (site.yml missing)")
        return False
    body = site.read_text()
    # Anchor on a roles: list that names common, not merely the word "common".
    has_roles = re.search(r'(?s)roles\s*:.*?\bcommon\b', body) is not None
    print(f"{'OK' if has_roles else 'FAIL'}: site.yml applies the common role")
    return has_roles


def test_group_vars_required_keys() -> bool:
    all_yml = ANSIBLE / "group_vars" / "all" / "vars.yml"
    if not all_yml.is_file():
        print("FAIL: group_vars/all/vars.yml carries required keys (vars.yml missing)")
        return False
    body = all_yml.read_text()
    checks = {
        "domain": re.search(r'(?m)^\s*domain\s*:\s*\S+', body),
        "acme_resolver": re.search(r'(?m)^\s*acme_resolver\s*:\s*\S+', body),
        "public_services": re.search(r'(?m)^\s*public_services\s*:', body),
        "internal_services": re.search(r'(?m)^\s*internal_services\s*:', body),
    }
    missing = [k for k, v in checks.items() if v is None]
    ok = not missing
    print(f"{'OK' if ok else 'FAIL'}: group_vars/all/vars.yml carries required keys (missing={missing})")
    return ok


def test_public_services_is_plex() -> bool:
    all_yml = ANSIBLE / "group_vars" / "all" / "vars.yml"
    if not all_yml.is_file():
        print("FAIL: public_services == [plex] (vars.yml missing)")
        return False
    body = all_yml.read_text()
    # plex must be the public service; tolerate inline (- plex / [plex]) styles.
    has_plex = re.search(r'(?s)public_services\s*:\s*(\[[^\]]*\bplex\b[^\]]*\]|(?:\s*#.*)?\n(?:\s*-\s*\w+\s*\n)*\s*-\s*plex\b)', body)
    ok = has_plex is not None
    print(f"{'OK' if ok else 'FAIL'}: public_services lists plex")
    return ok


def test_vault_is_encrypted() -> bool:
    vault = ANSIBLE / "group_vars" / "all" / "vault.yml"
    if not vault.is_file():
        print("FAIL: group_vars/all/vault.yml is Ansible-Vault-encrypted (vault.yml missing)")
        return False
    first_line = vault.read_text().splitlines()[0] if vault.read_text() else ""
    ok = first_line.startswith("$ANSIBLE_VAULT")
    print(f"{'OK' if ok else 'FAIL'}: group_vars/all/vault.yml is Ansible-Vault-encrypted ($ANSIBLE_VAULT header)")
    return ok


def test_common_role_idempotent() -> bool:
    """The common role must not lean on unguarded command/shell tasks.

    Any command/shell/raw use must be guarded by changed_when/creates/when
    so a second run reports no changes (idempotency, AC4).
    """
    tasks = ANSIBLE / "roles" / "common" / "tasks" / "main.yml"
    if not tasks.is_file():
        print("FAIL: common role tasks have no unguarded command/shell (main.yml missing)")
        return False
    body = tasks.read_text()
    unguarded = []
    # Find each command/shell/raw MODULE task and require a guard nearby. Anchor
    # on the FQCN module form (this repo mandates fqcn via ansible-lint) so a
    # module *parameter* named e.g. `shell: /usr/sbin/nologin` cannot match.
    for m in re.finditer(r'(?m)^\s*ansible\.builtin\.(command|shell|raw)\s*:', body):
        start = m.start()
        window = body[start:start + 600]
        if not re.search(r'changed_when|creates|removes|when\s*:', window):
            unguarded.append(m.group(1))
    ok = not unguarded
    print(f"{'OK' if ok else 'FAIL'}: common role has no unguarded command/shell/raw (found={unguarded})")
    return ok


def test_plex_role_tasks_exist() -> bool:
    ok = PLEX_TASKS.is_file()
    print(f"{'OK' if ok else 'FAIL'}: roles/plex/tasks/main.yml exists at {PLEX_TASKS}")
    return ok


def test_plex_installs_ihd_driver() -> bool:
    """The plex role must install the iHD (QSV) media driver, not i965 (design §6/§A)."""
    if not PLEX_TASKS.is_file():
        print("FAIL: plex role installs intel-media-va-driver-non-free (tasks/main.yml missing)")
        return False
    body = PLEX_TASKS.read_text()
    ok = "intel-media-va-driver-non-free" in body
    print(f"{'OK' if ok else 'FAIL'}: plex role installs the iHD driver (intel-media-va-driver-non-free)")
    return ok


def test_plex_vainfo_ihd_gate() -> bool:
    """The role must run vainfo AND assert the iHD driver — the QSV acceptance gate.

    Anchor on `iHD` appearing inside an assert/failed_when context (not merely the
    word) so a bare mention can't satisfy the check (mem-1781892715-142d).
    """
    if not PLEX_TASKS.is_file():
        print("FAIL: plex role has the vainfo->iHD acceptance gate (tasks/main.yml missing)")
        return False
    body = PLEX_TASKS.read_text()
    runs_vainfo = "vainfo" in body
    asserts_ihd = re.search(
        r'(?s)(ansible\.builtin\.assert|assert\s*:|failed_when)[\s\S]{0,400}?iHD', body
    ) is not None
    ok = runs_vainfo and asserts_ihd
    print(f"{'OK' if ok else 'FAIL'}: plex role runs vainfo and asserts the iHD driver (gate)")
    return ok


def test_plex_install_refreshes_after_repo() -> bool:
    """The 'Install Plex Media Server' apt task must refresh the cache after the repo.

    Root cause of the "No package matching 'plexmediaserver'" failure: the prior
    iHD-driver apt task freshly stamps the apt cache, so a cache_valid_time on the
    plexmediaserver install makes the apt module SKIP the refresh (it only updates
    when the cache is OLDER than the window) and the Plex deb822 repo added just
    above is never indexed. The fix: keep update_cache:true and DROP
    cache_valid_time on that task (same footgun as the docker-ce bug).

    Anchors on the install task BLOCK (from its `- name:` to the next task) and
    asserts it has update_cache:true and NO cache_valid_time, so a leftover
    cache_valid_time anywhere else in the file cannot mask a regression here.
    """
    if not PLEX_TASKS.is_file():
        print("FAIL: plex install task refreshes cache after repo (tasks/main.yml missing)")
        return False
    body = PLEX_TASKS.read_text()
    # Slice the 'Install Plex Media Server' task block: from its name line to the
    # next top-level task (- name:) or EOF.
    m = re.search(
        r'(?ms)^-\s+name:\s*Install Plex Media Server\b.*?(?=^-\s+name:|\Z)', body
    )
    if not m:
        print("FAIL: plex install task refreshes cache after repo ('Install Plex Media Server' task not found)")
        return False
    task = m.group(0)
    refreshes = re.search(r'(?m)^\s*update_cache\s*:\s*(?:true|yes)\b', task) is not None
    no_cvt = re.search(r'(?m)^\s*cache_valid_time\s*:', task) is None
    ok = refreshes and no_cvt
    print(
        f"{'OK' if ok else 'FAIL'}: plex install task refreshes cache after repo "
        f"(update_cache={refreshes} no_cache_valid_time={no_cvt})"
    )
    return ok


def test_plex_ihd_install_refreshes_after_repo() -> bool:
    """The iHD-driver apt task must refresh the cache after the non-free repo.

    Root cause of the "No package matching 'intel-media-va-driver-non-free'"
    failure: the prior python3-debian apt task freshly stamps the apt cache
    BEFORE the Debian non-free deb822 source is added, so a cache_valid_time on
    the 'Install the Intel iHD media driver and VA-API tooling' task makes the
    apt module SKIP the refresh (it only updates when the cache is OLDER than the
    window) and the non-free repo — where intel-media-va-driver-non-free lives —
    is never indexed. The fix: keep update_cache:true and DROP cache_valid_time
    on that task (same footgun as the plexmediaserver and docker-ce bugs).

    Anchors on the iHD-driver task BLOCK (from its `- name:` to the next task)
    and asserts it has update_cache:true and NO cache_valid_time, so a leftover
    cache_valid_time anywhere else in the file cannot mask a regression here.
    """
    if not PLEX_TASKS.is_file():
        print("FAIL: plex iHD-driver task refreshes cache after repo (tasks/main.yml missing)")
        return False
    body = PLEX_TASKS.read_text()
    # Slice the 'Install the Intel iHD media driver ...' task block: from its name
    # line to the next top-level task (- name:) or EOF.
    m = re.search(
        r'(?ms)^-\s+name:\s*Install the Intel iHD media driver\b.*?(?=^-\s+name:|\Z)', body
    )
    if not m:
        print("FAIL: plex iHD-driver task refreshes cache after repo ('Install the Intel iHD media driver' task not found)")
        return False
    task = m.group(0)
    refreshes = re.search(r'(?m)^\s*update_cache\s*:\s*(?:true|yes)\b', task) is not None
    no_cvt = re.search(r'(?m)^\s*cache_valid_time\s*:', task) is None
    ok = refreshes and no_cvt
    print(
        f"{'OK' if ok else 'FAIL'}: plex iHD-driver task refreshes cache after repo "
        f"(update_cache={refreshes} no_cache_valid_time={no_cvt})"
    )
    return ok


def _plex_task_block(body: str, name: str) -> str:
    """One `- name:` task block of a flat tasks file, up to the next task."""
    m = re.search(
        r'(?ms)^-\s+name:\s*' + re.escape(name) + r'\b.*?(?=^-\s+name:|\Z)',
        body,
    )
    return m.group(0) if m else ""


def _uncommented(text: str) -> str:
    """Drop full-line YAML comments so prose cannot satisfy or trip a key check."""
    return "\n".join(ln for ln in text.splitlines() if not ln.lstrip().startswith("#"))


def test_plex_repo_fully_verified() -> bool:
    """The Plex apt source is repo.plex.tv under PlexSign.v2.key, fully verified.

    Flipped 2026-11-18 from `test_plex_repo_trusted_scoped_to_plex`, which REQUIRED
    trusted:true on the Plex source: the v1 PlexSign.key bound its uid/subkey with
    SHA1, which trixie's sqv rejects, and downloads.plex.tv/repo/deb now answers
    404. PlexSign.v2.key (Ed25519, SHA-256 bindings) verifies the repo.plex.tv
    InRelease, so no source in the role may carry `trusted` at all.

    Arms: the repo task names repo.plex.tv; its signed_by equals the dest the key
    task writes; that key task fetches PlexSign.v2.key; no task line names the
    retired downloads.plex.tv/repo URI; no `trusted:` key anywhere in the role;
    the Debian non-free source keeps its signed_by; and the superseded-sources
    cleanup (removing the hand-added plex.list) comes BEFORE the repo task, so
    the two never sit side by side for an apt update.
    """
    if not PLEX_TASKS.is_file():
        print("FAIL: plex repo fully verified (tasks/main.yml missing)")
        return False
    body = PLEX_TASKS.read_text()
    code = _uncommented(body)

    repo = _uncommented(_plex_task_block(body, "Add the Plex apt repository"))
    key = _uncommented(_plex_task_block(body, "Add the Plex apt signing key"))
    debian = _uncommented(_plex_task_block(body, "Enable the Debian non-free components"))
    cleanup = _uncommented(_plex_task_block(body, "Remove superseded Plex apt sources and keys"))

    uri_ok = re.search(r'(?m)^\s*uris:\s*https://repo\.plex\.tv/deb/?\s*$', repo) is not None
    key_url_ok = re.search(
        r'(?m)^\s*url:\s*https://downloads\.plex\.tv/plex-keys/PlexSign\.v2\.key\s*$', key
    ) is not None
    dest = re.search(r'(?m)^\s*dest:\s*(\S+)\s*$', key)
    signed = re.search(r'(?m)^\s*signed_by:\s*(\S+)\s*$', repo)
    signed_by_key = bool(dest and signed and dest.group(1) == signed.group(1))
    no_legacy_uri = "downloads.plex.tv/repo" not in code
    trusted_lines = re.findall(r'(?m)^\s*trusted\s*:.*$', code)
    debian_signed = re.search(r'(?m)^\s*signed_by:\s*\S+', debian) is not None
    cleanup_ok = (
        "/etc/apt/sources.list.d/plex.list" in cleanup
        and re.search(r'(?m)^\s*state:\s*absent\s*$', cleanup) is not None
    )
    cleanup_at = body.find("- name: Remove superseded Plex apt sources and keys")
    repo_at = body.find("- name: Add the Plex apt repository")
    order_ok = 0 <= cleanup_at < repo_at

    ok = (uri_ok and key_url_ok and signed_by_key and no_legacy_uri
          and not trusted_lines and debian_signed and cleanup_ok and order_ok)
    print(
        f"{'OK' if ok else 'FAIL'}: plex repo fully verified (uri_repo_plex_tv={uri_ok} "
        f"key_v2={key_url_ok} signed_by_is_key_dest={signed_by_key} "
        f"no_legacy_uri={no_legacy_uri} trusted_lines={trusted_lines} "
        f"debian_signed={debian_signed} cleanup_plex_list={cleanup_ok} "
        f"cleanup_before_repo={order_ok})"
    )
    return ok


# CT 110's /etc/apt/sources.list.d/plexmediaserver.sources as the pre-flip role
# wrote it (read off the host 2026-11-18): the file the baseline pre_task must catch.
_LEGACY_PLEX_SOURCE = """Architectures: amd64
Components: main
Enabled: yes
X-Repolib-Name: plexmediaserver
Signed-By: /etc/apt/keyrings/plex.asc
Suites: public
Trusted: yes
Types: deb
URIs: https://downloads.plex.tv/repo/deb
"""
# What the flipped role writes, and a Debian source beside it: the pre_task must
# leave both alone.
_LIVE_APT_SOURCES = (
    """Architectures: amd64
Components: main
Enabled: yes
X-Repolib-Name: plexmediaserver
Signed-By: /etc/apt/keyrings/plexmediaserver.v2.asc
Suites: public
Types: deb
URIs: https://repo.plex.tv/deb
""",
    """Types: deb
URIs: http://deb.debian.org/debian
Suites: trixie trixie-updates
Components: main contrib non-free non-free-firmware
Signed-By: /usr/share/keyrings/debian-archive-keyring.gpg
""",
)


def _find_contains_hits(pattern: str, read_whole_file: bool, text: str) -> bool:
    """ansible.builtin.find's `contains`, as ansible-core 2.21 applies it:
    re.search over the whole file with read_whole_file, else re.match per line
    (anchored at column 0)."""
    prog = re.compile(pattern)
    if read_whole_file:
        return prog.search(text) is not None
    return any(prog.match(line) for line in text.splitlines(keepends=True))


def test_legacy_plex_source_removed_before_baseline_apt() -> bool:
    """The baseline play REMOVES a retired downloads.plex.tv source in pre_tasks,
    before the common role's apt update_cache, and never marks a source Trusted.

    Flipped 2026-11-18 from `test_plex_source_trusted_before_baseline_apt`, which
    required a `Trusted: yes` injection there. The ordering hazard is unchanged:
    PLAY 1 (hosts: all) reaches the plex host before the plex play can rewrite
    its source. But a source on the retired repo now 404s, so trusting it no
    longer saves the apt update; it has to go.

    Arms: the first play is hosts: all with pre_tasks ahead of roles; a find over
    /etc/apt/sources.list.d, scoped to the plex group, whose `contains` CATCHES the
    real legacy file and SPARES the live sources under find's own matching rules
    (line mode is re.match: an unanchored-looking pattern silently matches
    nothing); a `state: absent` task loops that find's registered files; and no
    non-comment line of site.yml sets `Trusted: yes`.
    """
    site = ANSIBLE / "site.yml"
    if not site.is_file():
        print("FAIL: legacy plex source removed before baseline apt (site.yml missing)")
        return False
    body = site.read_text()

    plays = re.split(r'(?m)^-\s+name:', body)
    first_play = plays[1] if len(plays) > 1 else ""
    is_baseline = "hosts: all" in first_play and re.search(
        r'(?m)^\s*pre_tasks\s*:', first_play
    ) is not None
    m = re.search(r'(?ms)^\s*pre_tasks\s*:.*?(?=^\s*roles\s*:|\Z)', first_play)
    pre_tasks = _uncommented(m.group(0)) if m else ""

    # Each pre_task, split at its `- name:` line.
    tasks = re.split(r'(?m)^(?=\s*-\s+name:)', pre_tasks)
    find_block = next((t for t in tasks if "ansible.builtin.find:" in t), "")
    paths_ok = re.search(r'(?m)^\s*paths:\s*/etc/apt/sources\.list\.d\s*$', find_block) is not None
    scoped = re.search(
        r"""(?m)^\s*when:\s*["']'plex' in group_names["']\s*$""", find_block
    ) is not None
    reg = re.search(r'(?m)^\s*register:\s*(\w+)\s*$', find_block)
    raw = re.search(
        r"""(?m)^\s*contains:\s*(?:'((?:[^']|'')*)'|"([^"]*)"|(\S+))\s*$""", find_block
    )
    pattern = None
    if raw:
        if raw.group(1) is not None:
            pattern = raw.group(1).replace("''", "'")
        elif raw.group(2) is not None:
            pattern = raw.group(2)
        else:
            pattern = raw.group(3)
    whole = re.search(r'(?m)^\s*read_whole_file:\s*(?:true|yes)\s*$', find_block) is not None
    catches = bool(pattern) and _find_contains_hits(pattern, whole, _LEGACY_PLEX_SOURCE)
    spares = bool(pattern) and not any(
        _find_contains_hits(pattern, whole, t) for t in _LIVE_APT_SOURCES
    )
    remove_block = next((t for t in tasks if "ansible.builtin.file:" in t), "")
    removes = bool(reg) and re.search(
        r'(?m)^\s*state:\s*absent\s*$', remove_block
    ) is not None and re.search(
        r'(?m)^\s*loop:\s*"\{\{\s*' + re.escape(reg.group(1)) + r'\.files\b', remove_block
    ) is not None
    no_trust = re.search(r'(?mi)^[^#\n]*Trusted\s*:\s*yes', body) is None

    ok = is_baseline and paths_ok and scoped and catches and spares and removes and no_trust
    print(
        f"{'OK' if ok else 'FAIL'}: legacy plex source removed before baseline apt "
        f"(baseline_pre_tasks={is_baseline} paths={paths_ok} plex_scoped={scoped} "
        f"pattern={pattern!r} read_whole_file={whole} catches_legacy={catches} "
        f"spares_live={spares} removes_found={removes} no_trusted_injection={no_trust})"
    )
    return ok


def test_plex_render_video_groups_non_unique() -> bool:
    """The render/video group tasks must set non_unique:true so a re-run converges.

    Root cause (mem-1782150377-4384): the render-group task hard-pins gid=993 with no
    collision handling. On a second `just play`, the earlier package installs in this
    role may already have created `render` at a non-993 system GID while GID 993 is held
    by another auto-allocated group ("play already ran once" — host GIDs allocate
    descending from 999). ansible then runs `groupmod -g 993 render`, which aborts with
    "groupmod: GID '993' already exists" (changed=false) and never converges. The fix
    adds non_unique:true so the group is forced onto the host GID even when shared; the
    repro confirmed the same task with non_unique:true succeeds under the collision. The
    symmetric video task (gid=44) needs the same treatment.

    Slices each group task by its `- name:` block so a non_unique on the wrong task (or
    elsewhere in the file) cannot satisfy this check.
    """
    if not PLEX_TASKS.is_file():
        print("FAIL: plex render/video groups non_unique (tasks/main.yml missing)")
        return False
    body = PLEX_TASKS.read_text()

    def _block(name: str) -> str:
        m = re.search(
            r'(?ms)^-\s+name:\s*' + re.escape(name) + r'\b.*?(?=^-\s+name:|\Z)',
            body,
        )
        return m.group(0) if m else ""

    render_task = _block("Ensure the render group maps to the host render GID")
    video_task = _block("Ensure the video group maps to the host video GID")
    non_unique_re = re.compile(r'(?m)^\s*non_unique\s*:\s*(?:true|yes)\b')

    render_non_unique = bool(render_task) and non_unique_re.search(render_task) is not None
    video_non_unique = bool(video_task) and non_unique_re.search(video_task) is not None
    ok = render_non_unique and video_non_unique
    print(
        f"{'OK' if ok else 'FAIL'}: plex render/video groups non_unique "
        f"(render_non_unique={render_non_unique} video_non_unique={video_non_unique})"
    )
    return ok


def test_site_applies_plex_play() -> bool:
    site = ANSIBLE / "site.yml"
    if not site.is_file():
        print("FAIL: site.yml has a plex play (site.yml missing)")
        return False
    body = site.read_text()
    # A play targeting hosts: plex whose roles list names plex.
    ok = re.search(r'(?s)hosts\s*:\s*plex\b.*?roles\s*:.*?\bplex\b', body) is not None
    print(f"{'OK' if ok else 'FAIL'}: site.yml has a plex play (hosts: plex, roles: [plex])")
    return ok


def test_gen_inventory_renders_plex_group() -> bool:
    """gen_inventory.py must read the Step-7 plex_* outputs and emit a plex group node."""
    if not GEN_INVENTORY.is_file():
        print("FAIL: gen_inventory.py renders a plex group (gen_inventory.py missing)")
        return False
    body = GEN_INVENTORY.read_text()
    reads_outputs = "plex_ipv4" in body and "plex_name" in body
    emits_group = "plex:" in body
    ok = reads_outputs and emits_group
    print(f"{'OK' if ok else 'FAIL'}: gen_inventory.py renders a plex group from plex_* outputs")
    return ok


def test_docker_install_delegated_to_geerlingguy_role() -> bool:
    """docker_host delegates Docker install to the upstream geerlingguy.docker role.

    Step 2 (wire-role) replaced the former custom install -- keyring dir,
    python3-debian, Docker GPG, a deb822 Docker repo, an apt install of
    `docker_host_packages`, and the systemd enable -- with the vendored
    geerlingguy.docker role (pinned in requirements.yml, resolved offline via
    roles_path). This asserts the NEW reality:

    1. geerlingguy.docker is wired -- as a meta dependency (meta/main.yml) OR an
       include_role in tasks/main.yml -- WITH the compose-plugin var mapping
       (docker_install_compose_plugin: true) so `docker compose` is present for
       the Traefik stack rendered by this role's own tasks.
    2. the custom install primitives are ABSENT from tasks/main.yml: no
       'Install Docker CE' task, no deb822 Docker repo, no `docker_host_packages`
       reference, no python3-debian prereq.

    Anchors on the actual wiring + var lines (a role/name key, not a comment) and
    on the absence of the old primitives, so neither a stub nor a leftover comment
    can satisfy it (mem-1781892715-142d).
    """
    for path in (DOCKER_HOST_TASKS, DOCKER_HOST_META):
        if not path.is_file():
            print(f"FAIL: docker install delegated to geerlingguy.docker ({path.name} missing)")
            return False
    tasks = DOCKER_HOST_TASKS.read_text()
    # The role may be wired via a meta dependency or an include_role in tasks; scan both.
    wiring = DOCKER_HOST_META.read_text() + "\n" + tasks

    # 1a. geerlingguy.docker referenced on a role/name key (meta dep short form
    #     "- role: geerlingguy.docker" or include_role's "name: geerlingguy.docker"),
    #     not merely named in a comment.
    role_wired = re.search(
        r'(?m)^\s*(?:-\s+role|name)\s*:\s*["\']?geerlingguy\.docker(?:["\']|\s|$)', wiring
    ) is not None
    # 1b. the compose-plugin var mapping travels with the wiring.
    compose_plugin = re.search(
        r'(?m)^\s*docker_install_compose_plugin\s*:\s*(?:true|yes)\b', wiring
    ) is not None

    # 2. the custom install primitives are gone from tasks/main.yml.
    no_install_task = re.search(r'(?mi)^-\s+name:\s*Install Docker CE', tasks) is None
    no_docker_repo = "deb822_repository" not in tasks
    no_packages_var = "docker_host_packages" not in tasks
    no_python3_debian = "python3-debian" not in tasks
    custom_gone = no_install_task and no_docker_repo and no_packages_var and no_python3_debian

    # 3. the galaxy_info description no longer claims THIS role installs Docker CE
    #    (Step 3 doc alignment): the install is delegated to geerlingguy.docker, so
    #    a description advertising the role's own "Install Docker CE" is misleading.
    #    Anchored on the `description:` value line so the migration comment block
    #    (which names the FORMER custom install) cannot satisfy or redden it.
    desc_match = re.search(r'(?m)^\s*description:\s*(.+)$', DOCKER_HOST_META.read_text())
    desc = desc_match.group(1) if desc_match else ""
    description_aligned = "Install Docker CE" not in desc

    ok = role_wired and compose_plugin and custom_gone and description_aligned
    print(
        f"{'OK' if ok else 'FAIL'}: docker install delegated to geerlingguy.docker "
        f"(role_wired={role_wired} compose_plugin={compose_plugin} "
        f"custom_install_gone={custom_gone} description_aligned={description_aligned} "
        f"[install_task={not no_install_task} "
        f"deb822={not no_docker_repo} packages_var={not no_packages_var} "
        f"python3_debian={not no_python3_debian}])"
    )
    return ok


def test_acme_reset_task_does_not_preserve_mtime() -> bool:
    """The Step-7 production ACME-store reset must NOT preserve mtime.

    A `caServer` staging->prod flip does not re-issue on its own: acme.json is keyed
    by resolver name (le-dns-cf), so Traefik keeps the staging cert and the
    `Restart traefik` handler preserves the file (mem-1784041371-6058). To force a
    prod re-issue the gated reset task must EMPTY the store (remove + recreate at
    0600). The existing 'Create the ACME certificate store' task deliberately uses
    `modification_time: preserve` so a normal run never wipes live certs -- so
    copy-pasting that attribute onto the reset task would silently defeat the flip.
    This asserts the reset block recreates acme.json at 0600 and does NOT carry
    `modification_time: preserve`.

    Slices the reset block by its `- name:` header so the existing preserve-mtime
    touch task elsewhere in the file cannot satisfy or redden this check
    (mem-1781892715-142d).
    """
    if not DOCKER_HOST_TASKS.is_file():
        print("FAIL: acme reset task does not preserve mtime (docker_host tasks/main.yml missing)")
        return False
    body = DOCKER_HOST_TASKS.read_text()
    m = re.search(
        r'(?ms)^-\s+name:\s*Reset the ACME store for the production flip\b.*?(?=^-\s+name:|\Z)',
        body,
    )
    if not m:
        print("FAIL: acme reset task does not preserve mtime ('Reset the ACME store' block not found)")
        return False
    block = m.group(0)
    recreates = "acme.json" in block and re.search(r'(?m)^\s*mode:\s*"?0600', block) is not None
    no_preserve = re.search(r'(?m)^\s*modification_time\s*:\s*preserve\b', block) is None
    ok = recreates and no_preserve
    print(
        f"{'OK' if ok else 'FAIL'}: acme reset task recreates acme.json at 0600 without "
        f"preserving mtime (recreates={recreates} no_preserve={no_preserve})"
    )
    return ok


def test_site_applies_youtrack_play() -> bool:
    """site.yml carries a youtrack play whose roles are [vm_harden, youtrack] (vm_harden first) and which passes
    vm_harden_needrestart_exclude [docker, containerd], after the
    `hosts: all` and `hosts: gitlab_runner` plays.

    Anchored on the play's own hosts/become/roles lines (per-play slice), so a
    comment that merely mentions youtrack or vm_harden cannot satisfy it.
    """
    site = ANSIBLE / "site.yml"
    if not site.is_file():
        print("FAIL: site.yml has a youtrack play (site.yml missing)")
        return False
    body = site.read_text()
    plays = re.split(r"(?m)^- name:", body)[1:]
    play_ok = any(
        re.search(r"(?m)^\s+hosts:\s*youtrack\s*$", pl)
        and re.search(r"(?m)^\s+become:\s*true\s*$", pl)
        and re.search(r"(?m)^\s+roles:\s*\n\s+-\s+vm_harden\s*\n\s+-\s+youtrack\s*$", pl)
        and re.search(
            r"(?m)^\s+vm_harden_needrestart_exclude:\s*\n\s+-\s+docker\s*\n\s+-\s+containerd\s*$", pl
        )
        for pl in plays
    )
    first_all = re.search(r"(?m)^\s+hosts:\s*all\s*$", body)
    runner = re.search(r"(?m)^\s+hosts:\s*gitlab_runner\s*$", body)
    yt = re.search(r"(?m)^\s+hosts:\s*youtrack\s*$", body)
    ordered = bool(first_all and runner and yt) and first_all.start() < runner.start() < yt.start()
    ok = play_ok and ordered
    print(
        f"{'OK' if ok else 'FAIL'}: site.yml has a youtrack play (become, roles vm_harden then youtrack, needrestart exclude) "
        f"after the all and gitlab_runner plays (play={play_ok} ordered={ordered})"
    )
    return ok


def main() -> int:
    results = [
        test_ansible_directory_exists(),
        test_required_files_exist(),
        test_secrets_scoped_to_all_group(),
        test_cfg_points_at_inventory(),
        test_site_applies_common_role(),
        test_group_vars_required_keys(),
        test_public_services_is_plex(),
        test_vault_is_encrypted(),
        test_common_role_idempotent(),
        test_plex_role_tasks_exist(),
        test_plex_installs_ihd_driver(),
        test_plex_vainfo_ihd_gate(),
        test_plex_install_refreshes_after_repo(),
        test_plex_ihd_install_refreshes_after_repo(),
        test_plex_repo_fully_verified(),
        test_legacy_plex_source_removed_before_baseline_apt(),
        test_plex_render_video_groups_non_unique(),
        test_site_applies_plex_play(),
        test_gen_inventory_renders_plex_group(),
        test_docker_install_delegated_to_geerlingguy_role(),
        test_acme_reset_task_does_not_preserve_mtime(),
        test_site_applies_youtrack_play(),
    ]
    total, passed = len(results), sum(results)
    if passed == total:
        print(f"PASS: {passed}/{total}")
        return 0
    print(f"FAIL: {total - passed}/{total} checks failed")
    return 1


if __name__ == "__main__":
    sys.exit(main())
