# Research: repo conventions VM 112 must fit

Read on 2026-11-17 at `860183a` (branch `youtrack-eval`). Each claim cites the file it came from. The 2026-11-04 notes in `../../2026-11-04-gitlab-runner/research/repo-conventions.md` describe the repo **before** the runner landed. Since then, `dev_vm` has gained static IPs and SSH keys, so read those notes for history only.

**Summary.** VM 112 can follow the path the gitlab-runner VM 120 already uses, almost line for line. That path is:

1. A `locals` entry.
2. `module "…" { source = "./modules/dev_vm" }`, with a static IP and the operator's keys.
3. A tofu output that `gen_inventory.py` turns into an inventory group, logging in as `user` with become.
4. A play per group in `site.yml`.
5. A role whose Docker install comes from `geerlingguy.docker`.
6. A `just play-<x>` recipe limited to that group.

The new work is on **CT 111**. YouTrack is the first non-Plex service that Traefik routes through the file provider to a backend that isn't on CT 111. It also adds the seventh host behind Cloudflare Access. Both changes touch large guard files, and both are operator-gated because they change live CT 111. Off the LAN, Cloudflare Access only lets browsers through. So whether YouTrack is reachable by **non-browser clients** off the LAN (GitLab.com webhooks, the mobile app, a remote MCP client) is a design decision, not a detail.

## Pipeline for VM 112

```mermaid
flowchart LR
  subgraph Tofu["tofu/ — just plan / just apply (operator gate)"]
    L["locals.tf<br/>new youtrack entry:<br/>vm_id 112, 192.168.1.112/24"] --> M["main.tf<br/>module youtrack → modules/dev_vm"]
    K["terraform_data operator-keys<br/>precondition (runner pattern)"] --> M
    M --> O["outputs.tf<br/>youtrack {ipv4, vm_id}"]
    FW["optional: per-VM PVE firewall<br/>(gitlab_runner_firewall.tf pattern)"] -.-> M
  end
  subgraph Ansible["ansible/ — just play-youtrack (operator gate)"]
    GI["scripts/gen_inventory.py<br/>+ youtrack group, ansible_user: user, become"] --> SITE["site.yml<br/>common on all → youtrack play"]
    SITE --> R["roles/youtrack<br/>harden · docker · youtrack · backup"]
    V["group_vars/all/vault.yml"] --> R
  end
  subgraph CT111["roles/docker_host on CT 111 (separate operator gate)"]
    DY["dynamic.yml.j2<br/>youtrack + youtrack-web routers,<br/>service → http://192.168.1.112:PORT"]
    PR["prometheus.yml.j2 / blackbox<br/>(optional monitoring)"]
    HP["homepage-services.yaml.j2"]
  end
  O --> GI
  R -. backend for .-> DY
  GATE["just test → scripts/run_gate.py<br/>54 scripts/test_*.py + tofu fmt/validate + ansible-lint"]
```

## Request paths that already exist (what YouTrack would inherit)

```mermaid
flowchart TB
  subgraph Clients
    LAN["LAN browser<br/>192.168.1.0/24"]
    TS["Tailnet device<br/>split-DNS → .111"]
    WAN["Off-tailnet browser"]
    BOT["Non-browser client off-LAN<br/>(gitlab.com webhook, mobile app, remote MCP)"]
  end
  CF["Cloudflare edge<br/>Access app per host: Google SSO + MFA,<br/>allow = one email"]
  subgraph CT111["CT 111 docker-host 192.168.1.111"]
    CFD["cloudflared<br/>(remotely-managed tunnel)"]
    T443["Traefik websecure :443<br/>router youtrack<br/>internal-allowlist + security-headers<br/>*.yoonnation.com LE wildcard"]
    T80["Traefik web :80<br/>router youtrack-web (tunnel twin)"]
  end
  YT["VM 112 192.168.1.112<br/>YouTrack container :PORT"]
  LAN --> T443
  TS --> T443
  WAN --> CF --> CFD --> T80
  BOT -- "blocked by Access<br/>unless bypass / service token" --x CF
  T443 --> YT
  T80 --> YT
```

## Findings

### 1. Building the VM: the `dev_vm` module as the runner uses it
- `tofu/locals.tf` `gitlab_runners` is a map keyed by VM name with `{node, vm_id, ip_cidr, cores, memory_mb, disk_gb}`. vmid = last octet is the convention (`service_ids` 110/111, runner 120). Nothing in `tofu/`, `ansible/`, `packer/` or `docs/` mentions **112 or .112 yet**. The runner's design had the operator confirm that .120 was free and outside the router's DHCP pool, and .112 needs the same check.
- `tofu/main.tf` `module "gitlab_runner"` passes `os = "ubuntu26"`, `template_id = local.template_ids.ubuntu26` (9100), `ipv4_cidr`, `ipv4_gateway`, `dns_servers`, `dns_domain`, `ssh_public_keys = local.operator_ssh_keys`, and `firewall = true`. A `terraform_data "gitlab_runner_operator_keys"` precondition fails the plan when no operator key is set, so the VM never boots with only the template's `user`/`password`. YouTrack needs the same guard, or a generalised one.
- `tofu/modules/dev_vm/main.tf`: one `scsi0` disk on `var.datastore_id` (default `local-lvm`); `ip_config` is static when `ipv4_cidr != ""`; `user_account` is created only when keys are given (`ssh_username` default `user`); `cpu_type` defaults to `host`. There is **no second data disk**. YouTrack's data would sit on the root disk on `local-lvm`, which bears on backups (topic 5).
- `tofu/outputs.tf` `gitlab_runners` returns `{name: {ipv4 = ipv4_configured, vm_id}}`, so the static address doesn't depend on the guest agent. `scripts/gen_inventory.py` renders each group as a hard-coded block. Runner hosts get `ansible_user: user` + `ansible_become: true`, with a static fallback IP when tofu has none. A `youtrack` group means one more output and one more block. `scripts/test_gen_inventory_shape.py` guards this file.

### 2. Configuring it: Ansible
- `ansible/site.yml`: play 1 runs `common` on `all`, then each group gets a play with one role. The runner play is `hosts: gitlab_runner`, `become: true`, `roles: [gitlab_runner]`.
- `roles/gitlab_runner/tasks/harden.yml` is the Ubuntu-VM hardening the template needs: an sshd drop-in `00-homelab-hardening.conf` (`PasswordAuthentication no`, `PermitRootLogin no`, validated with `sshd -t`), deletion of `50-cloud-init.conf` (which turns passwords back on), and `password_lock` on the admin user. **It lives inside the runner role.** A second VM either copies it or pulls it out into a shared role, which is a refactor touching `test_gitlab_runner_role_shape.py`.
- Docker comes from the `geerlingguy.docker` 8.0.0 meta dependency, with `docker_packages_state: present`, `docker_daemon_options: {}` and `docker_users: []`. The role templates its own `daemon.json` for bounded `json-file` logs (`roles/gitlab_runner/meta/main.yml`; the docker-host commit `3f69dcb` set the bounded-log convention). The meta's platforms list `Ubuntu resolute`.
- `justfile` has `play-runner` (`ansible-playbook site.yml --limit gitlab_runner`) so iterating on one VM never touches CT 110 or 111. YouTrack wants a `play-youtrack` twin; `test_justfile_shape.py` guards recipes.
- Conventions (from the runner work): exact version pins, image tags never floating (`test_no_floating_service_image_tags` enforces this on CT 111's compose), idempotent tasks, `ansible-lint --offline --profile production`, and "why" comments that cite measurements.

### 3. Routing it: Traefik on CT 111
- `roles/docker_host/templates/dynamic.yml.j2` (file provider) holds the shared middlewares and the routers that aren't Docker. Plex is the model for a non-Docker backend: `routers.plex` → `service: plex` → `loadBalancer.servers[].url: "{{ docker_host_plex_url }}"`. YouTrack would be the second file-provider backend and the **first on another VM**.
- Every internal router carries `internal-allowlist@file` (`192.168.1.0/24`, `100.64.0.0/10`, `fd7a:115c:a1e0::/48`, `172.16.0.0/12`) **and** `security-headers@file`. Each also has a `<svc>-web` twin on the `web` entrypoint with no `tls`, for the Cloudflare tunnel (the `traefik-dashboard-web` comment says "cloudflared → http://traefik:80").
- `security-headers` sets `frameDeny: true` (X-Frame-Options DENY) and HSTS with subdomains. **Topic 4 needs to check this against YouTrack**: whether any YouTrack page frames itself, such as Hub login or embeddable widgets.
- TLS: `acme_resolver: le-dns-cf` (DNS-01) and a wildcard `*.yoonnation.com` cert on the `traefik-dashboard` router (`group_vars/all/vars.yml`, `dynamic.yml.j2`). **`youtrack.yoonnation.com` is already covered, so no new certificate is issued.**
- Guards a new router has to get past (`scripts/test_traefik_config_shape.py`, about 10k lines): `INTERNAL_SERVICES = EXTRAS + ["traefik","whoami"]`, compared against the `internal_services` list in `group_vars/all/vars.yml` (`test_internal_services_lists_all_internal`); `EXPECTED_WEB_TWINS` (`test_tunnel_web_routers_present`, `test_web_twins_double_their_websecure_sibling`); `test_public_services_is_exactly_plex` / `test_plex_public_router_present` ("Plex is the only public router"); and `test_templates_render_line_for_line`. Each one is an **extension in the same commit**, never a deletion (see memory: polarity flips).

### 4. Exposure: Cloudflare Access + Tailscale split DNS
- `docs/runbooks/cloudflare-access.md`: one **self-hosted Access app per hostname** (never a wildcard, so Plex stays ungated), Google + OTP with MFA, and a single Allow policy for **one email**. The ordering rule matters: create the Access app **before** publishing the tunnel ingress. All of this is set up by hand in the Zero Trust dashboard, and the repo holds only `TUNNEL_TOKEN`.
  - **Implication for a team of 2:** the second person needs an entry in the youtrack Access policy, or has to be on the tailnet.
  - **Implication for non-browser clients:** Access answers anything without a session cookie with a login redirect. That blocks gitlab.com webhooks, the YouTrack mobile apps and off-LAN API/MCP clients, unless they get an Access **bypass** rule (for example by path) or a **service token**. Topics 6, 7 and 9 have to settle this.
  - **Drift to check live:** the runbook's Step B says the ingress service is `https://traefik:443`, while `dynamic.yml.j2` and `compose.yml.j2` describe the tunnel as `http://traefik:80` with `-web` twins. One of them is out of date, and the live Zero Trust config decides which router YouTrack's tunnel traffic actually hits.
- `docs/runbooks/tailscale-split-dns.md`: tailnet devices resolve the named dashboard hosts to `192.168.1.111` directly, through **per-host** overrides, with Plex deliberately left out. A `youtrack` entry is one more manual override.
- `group_vars/all/vars.yml` `public_services: [plex]` / `internal_services: [...]` is documentation, but guarded. YouTrack goes into `internal_services` unless it is deliberately made public.

### 5. Network containment (optional pattern)
- `tofu/gitlab_runner_firewall.tf`: pve's datacenter firewall is already on (`policy_in DROP`). Per-VM `firewall_options`, `ipset ipfilter-net0` and `firewall_rules` take effect for a VM as soon as they exist, and they're gated by `var.gitlab_runner_firewall_stage`. `dev_vm`'s `firewall = true` only marks the NIC. With no per-VM options it does nothing.
- For YouTrack the natural set is: inbound YouTrack's port **only from .111** (Traefik), SSH from the LAN, and a metrics scrape from .111. It's optional, but it's the difference between "only reachable through Traefik's allowlist and Access" and "reachable from any LAN host on its HTTP port".

### 6. Monitoring
- `roles/docker_host/templates/prometheus.yml.j2` scrapes Prometheus, node-exporter (CT 111), cAdvisor, Traefik, pve-exporter, plex-exporter, plex-node-exporter (`192.168.1.110:9100`) and three blackbox Plex probes. `host-disk-rules.yml.j2` holds the root-filesystem alerts.
- The runner design's monitoring step (its Q4) **has not landed**: no gitlab-runner job is in `prometheus.yml.j2`. The pattern for another host (node-exporter + a scrape job + the disk alert) is therefore only proven on CT 110.
- `test_blackbox_modules_are_the_three_plex_probes` pins **exactly three** blackbox modules. A YouTrack HTTP probe means widening that guard on purpose.
- Homepage tiles (`homepage-services.yaml.j2`, `test_homepage_monitors_target_internal_urls`) and Uptime-Kuma are the lighter options.

### 7. Secrets
- A single vault file, `ansible/group_vars/all/vault.yml`, with `vault_*` names, decrypted on the controller through `ANSIBLE_VAULT_PASSWORD` (mise). Likely YouTrack secrets are the initial admin password (if the setup is scripted), SMTP credentials, and any token the playbook itself uses, such as for API-driven setup (topic 8). Agent API/MCP tokens belong in each agent's client config, not in this repo.

### 8. Backups: nothing exists yet
- No role, timer or runbook in the repo backs anything up. Plex's state survives a rebuild because it's bind-mounted from the host's ZFS pool (`/tank/Server/AppData/plex`, `tofu/main.tf`). That's an LXC feature a **VM can't use**. VM 112 needs its own way to get data off the VM: YouTrack's built-in backups plus a copy to `/tank` over NFS, SMB, rsync or virtiofs, and/or PVE `vzdump`. That's topic 5.

### 9. Operator gates and hazards (from memory and runbooks)
- Operator gates: `tofu apply` (`just apply` / `provision`), any playbook run against a live host, and anything that changes CT 111 (Traefik, Prometheus). Always use a `--limit` recipe. Plain `just play` touches CT 110 and CT 111 as well.
- Backticks inside a bash `echo` or a `ralph emit` payload are command substitution. That once ran `just play` against live CT 110, so keep prose in heredocs.
- Docker's "Up" status can't be trusted after the disk fills (CT 111, 2026-10-12). Probe the application's health endpoint instead.

## Key constraints for the design
1. Copy the runner's tofu shape: a `youtrack` locals entry (vmid 112, `192.168.1.112/24`, after the operator confirms the address is free), `dev_vm` with keys and a static IP, an operator-keys precondition, and an output, plus the matching `gen_inventory.py` group.
2. Hardening has to run before the VM counts as done. Decide between copying `harden.yml` and extracting a shared role.
3. Docker through `geerlingguy.docker`, a pinned image tag, and bounded logs.
4. Traefik: a file-provider router and `-web` twin with a `service.url` variable, and `internal_services` plus the guard sets extended in the same commit. That's a CT 111 operator gate.
5. Exposure has to be decided per client type: browsers (Access works), webhooks / mobile / remote MCP (Access blocks them), and the second user (Access policy or tailnet).
6. Data has to get off the VM, because `local-lvm` on a single root disk has no backup today.
7. A `play-youtrack` limit recipe and new `test_youtrack_*_shape.py` guards, matching the runner.
