# just task runner for the proxmox-homelab pipeline.
#   just            # list recipes (default)
#   just <recipe>   # plan / apply / fmt / play / gen-inventory / test
#   just provision  # apply -> gen-inventory -> play (composite)
#
# `just` is the sole task interface — the former mise [tasks.*] were removed in
# the Step-4 cutover. Composite recipes chain the leaves via just's
# left-to-right dependency ordering (a non-zero recipe aborts the chain).
# `just` is provisioned by mise (mise.toml [tools]); recipe bodies call the
# tools directly (active-mise model, PATH).

# Auto-approve switch: `apply` stays interactive unless AUTO_APPROVE is set in
# the env (or the `approve` arg is passed explicitly).
AUTO := env_var_or_default("AUTO_APPROVE", "")

# List the available recipes.
default:
    @just --list

[working-directory: 'tofu']
plan:
    tofu plan

# Apply the Tofu plan. Interactive by default; pass `approve=1` (or set
# AUTO_APPROVE) to run unattended with `-auto-approve`. A preflight guard aborts
# the apply if PROXMOX_VE_API_TOKEN is set in the env — it would shadow the
# root@pam ticket and 403 the Plex CT device-passthrough create.
[working-directory: 'tofu']
apply approve=AUTO:
    python {{ justfile_directory() }}/scripts/preflight_tofu_auth.py
    tofu apply {{ if approve != "" { "-auto-approve" } else { "" } }}

[working-directory: 'tofu']
fmt:
    tofu fmt -recursive

[working-directory: 'ansible']
play:
    ansible-playbook site.yml

# Play only the gitlab_runner inventory group (VM 120); CT 110 / CT 111 are not
# touched. Extra ansible-playbook args pass through (e.g. `just play-runner --check --diff`).
# Run `just gen-inventory` first so the group is current.
[working-directory: 'ansible']
play-runner *ARGS:
    ansible-playbook site.yml --limit gitlab_runner {{ ARGS }}

# Play only the youtrack inventory group (VM 112); every other host is untouched.
# Extra ansible-playbook args pass through (e.g. `just play-youtrack --check`,
# `just play-youtrack -e youtrack_allow_upgrade=true`). Run `just gen-inventory` first.
[working-directory: 'ansible']
play-youtrack *ARGS:
    ansible-playbook site.yml --limit youtrack {{ ARGS }}

# Converge YouTrack's in-app baseline over REST. `--dry-run` is safe anywhere;
# a non-dry run is operator-only (needs YOUTRACK_ADMIN_TOKEN for that one command).
yt-bootstrap *ARGS: venv-sync
    python scripts/youtrack_bootstrap.py {{ ARGS }}

# acme_ca_server (group_vars/all/vars.yml) is ALREADY LE prod, so an ordinary
# `just play` renders the prod CA — but acme.json is keyed by resolver name
# (le-dns-cf), so if the store still holds an older (e.g. staging) cert Traefik
# reuses it and never re-issues. This runs the playbook with the gated reset
# (docker_host_acme_reset=true): stop Traefik -> empty acme.json at 0600 -> start.
#
# Force a fresh LE production wildcard (one-shot ACME reset; rate-limited 5/week).
[working-directory: 'ansible']
play-prod:
    ansible-playbook site.yml -e docker_host_acme_reset=true

# Install/refresh the pinned Galaxy roles AND collections (ansible/requirements.yml)
# into the vendored ansible/galaxy_roles/ dir (collections land under
# galaxy_roles/ansible_collections/). The result is committed so the offline gate
# (just test) and `just play` resolve them on disk with no network.
[working-directory: 'ansible']
galaxy:
    ansible-galaxy role install -r requirements.yml -p galaxy_roles
    ansible-galaxy collection install -r requirements.yml -p galaxy_roles

# Render ansible/inventory/hosts.yml from `tofu output` (runs from repo root).
gen-inventory:
    python scripts/gen_inventory.py

# Install the locked Python deps (PyYAML, pytest) into the mise venv (.venv).
# `test` depends on this so a fresh venv never fails with ModuleNotFoundError: yaml.
venv-sync:
    uv sync --locked

# Run the full offline backpressure gate (shape-tests + tofu + ansible).
test: venv-sync
    python scripts/run_gate.py

# --- Composite recipes (chains over the leaf recipes) ------------------------

# Provision infrastructure only (Tofu apply). Inherits apply's approve hatch.
infra approve=AUTO: (apply approve)

# Re-render the inventory from Tofu state, then run the Ansible playbook.
config: gen-inventory play

# Full provision: apply infra -> regenerate inventory -> run the playbook.
provision approve=AUTO: (apply approve) gen-inventory play

# Tear down the Tofu-managed infrastructure (interactive).
[working-directory: 'tofu']
destroy:
    tofu destroy

# --- Template recipes (Packer dev-VM builds) ---------------------------------
# The scripts validate `os` and exit non-zero on an unknown short-name, so the
# justfile forwards the arg unchanged — no re-validation here (avoids drift).

# Build one dev-VM template: `just build {ubuntu26|fedora|windows11}`.
build os:
    scripts/build_template.sh {{os}}

# Build all three dev-VM templates in sequence.
build-all: (build "ubuntu26") (build "fedora") (build "windows11")

# One-time cloud source-template bootstrap: `just bootstrap {ubuntu26|fedora}`.
bootstrap os:
    scripts/bootstrap_cloud_template.sh {{os}}

# --- Plex blip capture (design §4.3, C3) -------------------------------------

# One-shot Tier-0 "blip" evidence grab: read-only capture from CT 110 + the PVE
# host into a timestamped /tmp/plex-blip-<UTC-ISO>/ bundle with a manifest.json.
plex-blip-capture:
    scripts/plex_blip_capture.sh

# --- gitlab-runner re-image (Step 10d) ---------------------------------------

# Re-image one runner: `just runner-reimage gitlab-runner-1`. The VM and its
# firewall options/ipset/rules are replaced in ONE apply, so the new VM is never
# left without its firewall. Under stage 0 the firewall addresses match nothing
# (tofu warns, harmless). Interactive: review the plan before approving.
[working-directory: 'tofu']
runner-reimage NAME:
    tofu apply \
      -replace='module.gitlab_runner["{{NAME}}"]' \
      -replace='proxmox_virtual_environment_firewall_ipset.ipfilter["{{NAME}}"]' \
      -replace='proxmox_virtual_environment_firewall_options.vm["{{NAME}}"]' \
      -replace='proxmox_virtual_environment_firewall_rules.vm["{{NAME}}"]'

# --- gitlab-runner DinD-TLS smoke (Step 6b) ----------------------------------

# Run the installed DinD-TLS smoke on the runner VM(s): `just runner-smoke` uses
# gitlab_runner_smoke_tag (29); `just runner-smoke 27` pins the docker image tag.
# Prints `<version> tls-ok` and exercises both negative controls. Needs
# `just play-runner` first (smoke.yml installs the script; the play never runs it).
[working-directory: 'ansible']
runner-smoke TAG='':
    ansible gitlab_runner -b -m ansible.builtin.command -a "/usr/local/sbin/dind-tls-smoke {{TAG}}"
