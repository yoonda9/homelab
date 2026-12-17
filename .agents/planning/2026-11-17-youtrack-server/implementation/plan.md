# Implementation Plan: YouTrack Server on VM 112

Revision 3 (2026-11-17). Revision 2 reordered the plan after the fresh-context review. Revision 3 drops the backup steps and makes the second person optional (design Appendix F).

**Deferred, not in this plan:** the backup phase (design Appendix G): the vzdump to `/tank`, backup-health alerting and the restore drill. Only YouTrack's built-in daily archive is set up here (Step 5). Go-live doesn't wait for the backup phase; that phase will be planned on its own later.

This plan comes from [../design/detailed-design.md](../design/detailed-design.md):
- Requirement IDs (`R*`), exit criteria (`X1`–`X7`, §2.10), console steps (`C1`–`C10`) and § references all point into the design.
- The design, `../idea-honing.md` and `../research/` stay available during implementation and aren't repeated here.

**Every step is test-driven:**
- Offline guards are written with or before the code.
- A guard only counts once it has gone **red against a mutated artifact** whose claim is false (design §7.1).
- Restore mutants from copied snapshots (`/bin/cp -f`), never with `git checkout`.
- Every step ends with `just test`, `just fmt` and `tofu plan` green.

## Operator gates (R9.1)

- **⛔ marks a gated action:**
  - a `tofu apply`
  - any play or change touching **CT 111**, **VM 120** or the **pve host**
  - anything needing a token or secret, including **every non-dry-run `just yt-bootstrap`**, which is operator-only so the one-time output never reaches a loop log
  - an outside-console step (Cloudflare, Tailscale, GitLab, the YouTrack wizard and admin UI, Uptime-Kuma)

  The loop doesn't run these. Ralph's `human.interact` isn't wired up here, so the loop **files the gate as a task** and keeps working on deploy-independent rows. It parks only when the whole ready set is gated.
- **Not gated during the evaluation:** `just play-youtrack` (VM 112 only), `just yt-bootstrap --dry-run`, and in-VM read-only checks. That freedom **ends at go-live**: once the operator records the go-live decision (Step 9 exit review), `just play-youtrack` is ⛔ gated like any play touching a live service, operator-run only. The runbook's "Go-live checklist" states the same. **Live since 2026-12-17 (DEC-020): `just play-youtrack` is now ⛔ operator-run only.**
- **No deploy leakage:**
  - `docker_host` changes (Step 3) and the `gitlab_runner` adoption (Step 8) reach live hosts on any unrestricted `just play`. Their code lands **together with** the approved gate, never ahead of it.
  - Tofu HCL may land early, because `tofu apply` is itself gated.
  - Inventory changes that add a host land only after the apply that creates it.
- **Proof first:** no role code for Step 3 or later lands until Step 2's container has passed its live check.

## Checklist

- [ ] **Step 1:** VM 112 infrastructure: new `vm_harden` role (VM 112 only), tofu entry with a `moved` precondition rename, named firewall resources, runner guards narrowed, inventory, `play-youtrack *ARGS`, runbook skeleton; ⛔ `tofu apply`
- [ ] **Step 2:** `youtrack` role core: defaults, task order, upgrade guard with a `.deployed-image` stamp, configure stamp in `conf/`, `State.Running`. The container answers in wizard state
- [ ] **Step 3:** ⛔ Traefik route on CT 111; ⛔ wizard and settings (C5). **End-to-end: the operator uses YouTrack through its hostname on the LAN** (X1; C4a dropped, DEC-004; the ts.net node C4c is a later gate row, DEC-007)
- [ ] **Step 4:** ⛔ Off-LAN access and identity: Access app + Protect with Access (C1), OIDC SaaS app (C2), OIDC module and break-glass (C6), Access-guard and liveness monitors (C10)
- [ ] **Step 5:** REST bootstrap (`just yt-bootstrap`): built-in daily backup schedule, groups and membership, roles, `agent`, HOMELAB + LUMO, Epics boards; ⛔ operator-run with a session token. First archive recorded (X5)
- [ ] **Step 6:** ⛔ Agent tokens (C7) and Claude Code over MCP (X3)
- [ ] **Step 7:** ⛔ GitLab: VCS integration + Import commits (C8), Service Auth webhook path (C3), link integration, PAT rotation rehearsal (X4)
- [ ] **Step 8:** ⛔ VM 120 adopts `vm_harden` (`--check --diff` shows only the comment line, then `changed=0`)
- [ ] **Step 9:** Runbook completion (including the "Add the second person" procedure, written and guarded but run only if they join), §8 D measurements, gate list updated for go-live, exit review (X1–X7, operator only)

---

## Step 1: VM 112 infrastructure (R1.1, R2.6, R3.3; design §4.1–4.3, §4.8)

**Objective.** VM 112 exists with operator keys, a static IP and its staged Proxmox firewall. It is reachable by Ansible as group `youtrack` (host `youtrack-pve`) and hardened by the new shared `vm_harden` role. VM 120 is untouched.

**Guidance.**
- **`roles/vm_harden`** (§4.3):
  - drop-in, cloud-init removal, password lock, `Restart ssh` handler
  - optional `vm_harden_needrestart_exclude`
  - used only by the new `youtrack` play in this step; `gitlab_runner` is untouched until Step 8
- **Tofu:**
  - `local.youtrack` (`youtrack-pve`)
  - `module "youtrack"`
  - the precondition renamed to `terraform_data.service_vm_operator_keys` with a **`moved {}` block** and a generic message; `gitlab_runner` and `youtrack` `depends_on` it
  - the `youtrack` output
  - `tofu/youtrack_firewall.tf` with **distinct resource names** (`youtrack_ipfilter`, `youtrack`, `youtrack`), all eight options, and the §4.1 rule order: no `.111` egress, link-local DROP, in 8080 from `.111`
- **Runner guards narrowed** (§4.1): `test_gitlab_runner_firewall_shape.py` and `test_gitlab_runner_tofu_shape.py` scope their claims to the runner's resources and file. Repo-wide pve-switch claims stay repo-wide. The precondition-name pin is re-pointed. Polarity is kept; no claim is deleted.
- **`scripts/gen_inventory.py`:** the `youtrack` group (fallback `.112`).
- **`site.yml`:** play `hosts: youtrack` with `[vm_harden]`. The `youtrack` role joins in Step 2.
- **`justfile`:** `play-youtrack *ARGS` (`--limit youtrack`).
- **Runbook:** `docs/runbooks/youtrack.md` skeleton with the §4.9 headings, plus `scripts/test_youtrack_runbook_shape.py`.

**Tests (first).**
- **`test_youtrack_tofu_shape.py`:**
  - the map key, vmid, address and size; the module arguments
  - the renamed precondition and its `moved` block, with both modules depending on it
  - the output
  - resource **names**, all eight options, and rule **cells pinned by identity**: DNS ACCEPT before the DROPs, `169.254.0.0/16` present, **no ACCEPT to `192.168.1.111`** in egress, in 8080 from `.111` only (no 9100 until the backup phase)
  - stage gating; no pve-wide firewall resource
- **`test_vm_harden_shape.py`:** drop-in lines, `sshd -t` validation, cloud-init removal, password lock, the needrestart file rendered only for a non-empty list.
- **Extended:**
  - `test_gen_inventory_shape.py`: the youtrack host with fallback
  - `test_justfile_shape.py`: `*ARGS` and `--limit youtrack`
  - `test_ansible_layout_shape.py`: the play exists
- **Mutation proof**, for example:
  - an ACCEPT to `.111:443` in egress → red
  - removing the `moved` block → red
  - renaming a youtrack resource to `vm` → red (collision or name pin)
  - the runner guards still red on a mutated *runner* firewall resource

**Integration.** Mirrors VM 120's path. The runner keeps its state, names and `runner-reimage`.

**Demo.**
- `.112` is free and outside DHCP (confirmed 2026-11-17). ⛔ `just apply`. The plan shows **only** VM 112, its ipset, options and rules (the `moved` block produces no `terraform_data` churn).
- Then `just gen-inventory`, then `just play-youtrack` twice; the second run is `changed=0`.
- `ssh user@192.168.1.112` works by key, and a password login is refused.
- From VM 112, `curl -m5 https://192.168.1.111` times out.
- From a LAN host other than .111, `nc -zv 192.168.1.112 8080` is filtered.

---

## Step 2: `youtrack` role core (R1.2–R1.4, R1.6, R1.7; design §4.4, §5.2, §5.3)

**Objective.** The pinned YouTrack container runs on VM 112, configured **before its first start**, in wizard state, and protected from accidental upgrades and downgrades.

**Guidance.**
- **Role `youtrack`:**
  - every §5.2 variable lives in `defaults/main.yml`
  - `meta/main.yml` depends on `geerlingguy.docker` with the runner's parameters, including `docker_restart_handler_state: started`
  - task order: `dirs` → `upgrade_guard` → `compose` → `configure` → `run` (§4.4); `health` is deferred (design Appendix G)
  - pass `vm_harden_needrestart_exclude: [docker, containerd]`
- **`upgrade_guard`:** a version compare against `/srv/youtrack/.deployed-image` (missing → pass; older → fail; newer → requires `youtrack_allow_upgrade` + a fresh, `tar -tzf`-valid, non-partial archive).
- **`configure`:** the stamp `/srv/youtrack/conf/.homelab-configure-args`, plus re-run when `conf/youtrack.jvmoptions` is missing.
  - **Measure first (§8 D11):** whether `configure` accepts `--base-url` and `-J` options in one call; use two calls if not.
  - Graceful stop only.
- **`run`:** acts when the container is missing, not `State.Running`, or its image/config differs. It waits for 200/302/401, then writes `.deployed-image`.
- **`site.yml`:** the `youtrack` play becomes `[vm_harden, youtrack]`.

**Tests (first).**
- **`test_youtrack_role_shape.py`:**
  - the task order
  - tag + digest
  - dirs 13001/0750, no ACL
  - compose grace 60s, bounded logs, 8080, four mounts
  - the configure args (base URL + both `-J`), with the stamp path **under `conf/`** and the jvmoptions trigger
  - `State.Running` in `run`
  - the guard's three branches and the decrease refusal
  - no `docker stop` without `-t 60`
  - all variables in defaults
  - cross-file equalities: listen port = firewall dport; the inventory fallback = tofu `ip_cidr`
- **Guard-logic unit test** (a small Python helper or a templated script, whichever the role uses): equal/older/newer × allow × backup state.
- **Mutation proof:** drop the digest; set `stop_grace_period: 10s`; move the stamp to `/srv/youtrack/`; reorder the guard after compose. Each one reds.

**Integration.** The first payload on the Step 1 host, through the same `play-youtrack`.

**Demo** (`play-youtrack` is free during the eval):
- Two plays; the second is `changed=0`.
- On VM 112:
  - `docker inspect youtrack` shows the pinned digest, `StopTimeout` 60, `Running`
  - `cat /srv/youtrack/conf/.homelab-configure-args` and `conf/youtrack.jvmoptions` show the arguments
  - `cat /srv/youtrack/.deployed-image` shows the pin
  - `docker logs youtrack` shows the wizard URL
- **Measure §8 D4 now, in wizard state:** `curl -s http://127.0.0.1:8080/api/config?fields=version`. Record it.
- **Guard demo, in a scratch run:**
  - a pin edited to an older build → fails "refusing downgrade"
  - a newer build without allow → fails with the runbook pointer
  - `docker stop -t 60 youtrack`, then a play → started again
- **Don't open the wizard yet;** it must be done through the hostname (Step 3).

---

## Step 3: ⛔ Traefik route, first-run wizard (R1.4–R1.6, R2.2, R2.5, R2.7, R3.3; design §4.5, C5)

**Objective.** `https://youtrack.yoonnation.com` serves YouTrack through Traefik on CT 111, with SAMEORIGIN headers. The operator finishes the wizard through that hostname from a LAN machine with a hosts entry. **This is the end-to-end milestone.**

**Guidance.**
- **`docker_host`:**
  - `docker_host_youtrack_url` in defaults
  - in `dynamic.yml.j2`: the `youtrack-headers` middleware, the `youtrack` and `youtrack-web` routers, and the `youtrack` service
- **`group_vars/all/vars.yml`:** `internal_services` += `youtrack`.
- **Don't change** the `websecure` timeouts or the TLS options.
- Code lands **with** the ⛔ CT 111 gate. Apply with `ansible-playbook site.yml --limit docker_host`. The file provider hot-reloads.
- **C4a dropped (DEC-004):** no split DNS; the LAN machine carries the hosts entry `192.168.1.111 youtrack.yoonnation.com`.
- **C4c (DEC-007):** a tagged Tailscale device on CT 111 hosting the Service `svc:youtrack` (`youtrack.comet-wrasse.ts.net`, DEC-009), with the Host rule on the youtrack router, lands as the gate row `gate-tsnet-node` (code with the gate; docker_host reaches CT 111 on any unrestricted play). Measures: Host preservation, the Hub URL list (D8), the tailnet ACL (D15). Its demo includes **the operator's phone**: the YouTrack app pointed at `https://youtrack.comet-wrasse.ts.net` logs in ("Log in with Browser"), because the app cannot pass Cloudflare Access (§8 D6 measured; DEC-012 un-defers this gate).
- **⛔ C5:**
  - the wizard through the hostname: base URL, the **`yoonda` admin** (display name David, the Access email; login, password and TOTP recovery codes to the vault; DEC-008), guest off, statistics off, **Free Plan** before any user exists
  - TOTP for the admin
  - check that *Update Info* shows the update check on and that JetBrains AI is off

**Tests (first).** Extend `scripts/test_traefik_config_shape.py`:
- `INTERNAL_SERVICES` += `"youtrack"`; `EXPECTED_WEB_TWINS` += `"youtrack-web"`
- `youtrack-headers` has `customFrameOptionsValue: SAMEORIGIN` and no `frameDeny`, plus HSTS and XFP https
- both routers carry `internal-allowlist@file` + `youtrack-headers@file` and **never** `security-headers@file`
- the router has `tls.certResolver`
- **cross-file:**
  - the router `Host()` equals `youtrack_base_url`'s host (role defaults)
  - the service variable equals `http://<tofu ip>:<listen port>`
- `public_services` is still exactly `[plex]`

Mutation proof: `frameDeny: true` in `youtrack-headers`; `security-headers@file` stacked on the router; a host typo in `Host()`. Each one reds.

**Integration.** Ties Step 2's backend to the existing edge. The wildcard cert already covers the hostname.

**Demo.**
- From a LAN machine (hosts entry), `curl -sI https://youtrack.yoonnation.com/` shows `X-Frame-Options: SAMEORIGIN` and `Strict-Transport-Security`.
- The browser loads YouTrack. *License Details* shows **Free**. Update Info is present. AI is off.
- `curl -H 'X-Forwarded-Host: evil.example' …`: generated links still use the real host.
- **Measure and record** (§8 D4, D7, D8): `/api/config` without auth after setup, whether the Free key has a date, the Hub base-URL list, and whether "Create Admin Username" renamed or added an account.

---

## Step 4: ⛔ Off-LAN access and identity (R2.1, R3.1–R3.3, R7.7; design §3.2, C1, C2, C6, C10)

**Objective.** The operator signs in through Cloudflare (OIDC) on and off the LAN. Break-glass works with Cloudflare out of the path. A deleted or mistyped Access app fails **closed** and turns a monitor red.

**Guidance.**
- **⛔ C1:**
  1. the Access app (the operator's email) first
  2. then the tunnel public hostname `youtrack` → `http://traefik:80`
  3. then **Protect with Access** (team name + this app's AUD)
- **⛔ C2:** the OIDC SaaS app. If the Free plan lacks it, record that and take R3.2.
- **⛔ C6:**
  - the OIDC module (email-verified mapping, *User creation* off)
  - registration off, throttling on, email verification off, SMTP disabled
  - no separate human account: `yoonda` from C5 is the operator's (DEC-008)
  - "2FA Required" on `agents` only (that group comes from Step 5; set it after Step 5's run if it doesn't exist yet)
- **⛔ C10:**
  - the **Access-guard** monitor (expects a 30x to `cloudflareaccess.com`, no follow)
  - the **liveness** monitor on `http://192.168.1.112:8080/`, or `/api/config?fields=version` if Steps 2–3 showed that's unauthenticated
- **Code:** the runbook sections "Identity", "Break-glass" (the hosts entry `youtrack.yoonnation.com → 192.168.1.111`, the admin + TOTP form, the fallback R3.2) and the Access-guard meaning.

**Tests (first).** `test_youtrack_runbook_shape.py` pins:
- the break-glass hosts-entry line and the `yoonda` admin + TOTP step
- the "Protect with Access" step and its ordering after app creation
- the R3.2 fallback reference

Mutation proof on removed lines.

**Integration.** Uses Step 3's route and its `youtrack-web` twin (the tunnel enters on `:80`).

**Demo.**
- **Off-LAN:** `curl -sI https://youtrack.yoonnation.com` → a redirect to Access. The browser goes Google + MFA, then a near-silent OIDC login.
- **The operator on the LAN (hosts entry):** OIDC works. The C2 OIDC app also carries `https://youtrack.comet-wrasse.ts.net` as a second redirect URL (DEC-007), exercised after the ts.net gate row.
- **Fail-closed drill:** temporarily disable the youtrack Access app's policy → the tunnel answers **403** at cloudflared and the Access-guard monitor goes **red**. Restore it → green.
- **Liveness:** `docker stop -t 60 youtrack` → the liveness monitor goes red. `just play-youtrack` → it's started again → green.
- **Break-glass:** with the Cloudflare team domain blocked in a hosts file, the admin + TOTP login works.
- **The operator's phone:** measured 2026-11-18, the YouTrack app cannot pass Access (§8 D6: 302 to the team domain on `/api/config` and Hub's OAuth endpoints). Its login check moves to `gate-tsnet-node` (Step 3 C4c, DEC-012).
- **Measure:** OIDC→account linking by email, `email_verified` (§8 D2); throttling scope (§8 D12).

---

## Step 5: REST bootstrap (R5.1, R5.2, R6.1, R6.2, R7.1, R8.1–R8.3; design §4.6, §5.4)

**Objective.** `just yt-bootstrap` converges YouTrack's in-app baseline from the YAML in the repo. A second run changes nothing, and the bot can't gain delete rights through team membership.

**Guidance.**
- **YAML:** add the `youtrack_bootstrap:` block (§5.4) to `ansible/group_vars/youtrack/vars.yml`, with the operator's login `yoonda` from C5 (the list takes a second login later, unchanged code). One space after each colon.
- **`scripts/youtrack_bootstrap.py`** (§4.6, steps 1–9):
  - the token from `YOUTRACK_ADMIN_TOKEN` in that command's environment, or a hidden prompt; refuses empty or `CHANGEME`
  - a drift table, exit 0 or 2, `--dry-run`
  - **never DELETE**, never create humans, never print the `agent` password, never add `agents` to a team
- **`justfile`:** `yt-bootstrap *ARGS: venv-sync`.
- **Don't add the token** to `mise.local.toml` or its example.
- **Runbook:** the "Bootstrap" section (mint a session token → run → delete the token).

**Tests (first).** `scripts/test_youtrack_bootstrap.py`, against an in-process fake YouTrack (`http.server`) that records calls:
- the first run issues exactly the expected POSTs
- **a second run issues zero POSTs**
- no DELETE for any input
- a missing human login → exit 2 with no create
- `agents` never posted to a project team
- the agent password never appears on stdout or stderr
- `CHANGEME` or an empty token → a clean error before any request
- `--dry-run` → no writes

Plus `test_justfile_shape.py` (the recipe, `*ARGS`, the `venv-sync` dependency) and a repo grep guard: no `YOUTRACK_ADMIN_TOKEN` value committed anywhere. Mutation proof: make the script POST unconditionally → the second-run test reds; add `agents` to the team list → reds.

**Integration.** Reads the same group-vars file Ansible loads for `youtrack`. Runs over the LAN (hosts entry) against Step 3's hostname.

**Demo.**
- `just yt-bootstrap --dry-run` lists the plan (this doesn't need the gate).
- ⛔ The operator mints a session token and runs `just yt-bootstrap`: converged. A second run: converged, 0 writes. Then **delete the token**.
- In the UI:
  - HOMELAB and LUMO exist, and the Type list includes Epic (§8 D9)
  - the Epics boards have Epic swimlanes (or the checklist item is done)
  - `humans` holds the operator; `agents` holds `agent`
  - `agents` is **not** in either project team
  - `Agent` is assigned on both projects, `Agent Directory` globally
  - the backup schedule reads `0 0 2 * * ?`, keep 7, TAR_GZ
- **Measure §8 D10:** what role team membership grants.
- **Seats:** 2 (3 if the second person later joins). Set C6's "2FA Required" on `agents` now, if it was deferred.
- **X5 (L0 only):** after the next 02:00, an archive exists in `/srv/youtrack/backups`. Record `sudo tar -tzf <archive> | head -50`, its file mode, and whether it's written atomically (watch a manual backup for a temp name + rename) (§8 D3).

---

## Step 6: ⛔ Agent tokens and Claude Code over MCP (R5.3, R5.4; C7; X3)

**Objective.** An agent on a LAN laptop (hosts entry), or a tailnet laptop at `https://youtrack.comet-wrasse.ts.net/mcp` once the ts.net gate row has landed (DEC-007), works in LUMO (DEC-015; HOMELAB was dropped) through `/mcp` as `agent`, and can't delete.

**Guidance.**
- **⛔ C7:** mint a named token for `agent` straight into the laptop's secret store. Scopes YouTrack **and** YouTrack Administration, and `agents` without 2FA Required (measured 2026-11-19, DEC-017; either alone leaves `/mcp` at 403).
- **Configure Claude Code** without the literal token on the command line: a `.mcp.json` entry with `"headers": {"Authorization": "Bearer ${YT_MCP_TOKEN}"}`, where the variable comes from the secret store, or a `headersHelper`. Check with `claude mcp list`.
- **Runbook:** the "Agent access" section (config form, the token register by name, revoke/mint).

**Tests (first).** `test_youtrack_runbook_shape.py` pins:
- the env-expansion/`headersHelper` form
- the revocation steps
- a repo-wide guard that no `perm:` token literal is committed

Mutation proof: a planted `perm:abc` → red.

**Integration.** Uses Step 5's `agent` user and roles, and Step 3's route over the LAN.

**Demo.**
- In Claude Code:
  - `search_issues`
  - `create_issue` in LUMO: an Epic plus a subtask via `link_issues`
  - `update_issue`
  - `create_article`, then `update_article` in the LUMO KB
- History shows author **`agent`**.
- Create a **throwaway** issue `LUMO-n "delete probe"`. `curl -X DELETE -H "Authorization: Bearer $YT_MCP_TOKEN" https://youtrack.yoonnation.com/api/issues/LUMO-n` → **403**. Then the operator deletes it.

---

## Step 7: ⛔ GitLab linking (R2.3, R4.1–R4.3; C3, C8; X4)

**Objective.** LUMO issue IDs link from GitLab. LUMO commits **and MRs** attach to issues through a webhook path that only GitLab, holding the service token, can reach. History from before the integration is caught up, and the PAT rotation is rehearsed.

**Guidance.**
- **⛔ C8 (first part):**
  1. the operator's PAT
  2. the VCS integration LUMO ↔ `lumologic/lumologic` (attach-only, branch references on)
  3. **read the real webhook URL** in GitLab *Settings > Webhooks* (§8 D1)
- **⛔ C3, promptly** (GitLab's deliveries fail against Access until it's in place, and 40 failures disable the hook for good):
  - the service token (1 year, expiry alert on)
  - the path-scoped **Service Auth** app on the measured path (Include = token, Require = GitLab ranges)
  - its AUD added to C1's Protect-with-Access list
  - the two `CF-Access-Client-*` headers on the YouTrack-made hook
  - GitLab "Test" → 2xx re-enables the hook if it was paused
- **⛔ C8 (rest):** *Import commits* once; the link integration on the project or group.
- **Persistence test:** in YouTrack, disable→enable the integration, then check the hook's headers. If they're lost, take the fallback (design R2.3) through a **design addendum and a new plan row**, not an improvisation.
- **Code:** the runbook sections "GitLab" and "Token rotation" (PAT per integration and after any archive exposure; the service token + headers). Write the measured path back to `research/gitlab-integration.md`.

**Tests (first).** `test_youtrack_runbook_shape.py` pins:
- both rotation procedures
- the measured webhook path, once known
- the *Import commits* recovery
- the 40-failure auto-disable note

Mutation proof on removed lines.

**Integration.** Uses Step 4's Access and tunnel edge, and Step 5's LUMO project.

**Demo.**
- A commit `LUMO-1 test webhook` and an MR mentioning `LUMO-1` both appear on LUMO-1. GitLab *Recent events* shows 2xx.
- From a non-GitLab IP, `curl` on the path without the token → 403, and with the token → 403 (the Require rule).
- `LUMO-1` renders as a link in GitLab.
- **Rotation rehearsal:** a new PAT replaced in the integration, and the next commit still attaches.

---

## Step 8: ⛔ VM 120 adopts `vm_harden` (design §4.3)

**Objective.** The runner uses the shared hardening role without behaviour change, beyond one comment line.

**Guidance.**
- `site.yml`: the runner play's roles become `[vm_harden, gitlab_runner]`.
- In `gitlab_runner`, `tasks/harden.yml` shrinks to the needrestart part (its file and content unchanged), and its import stays.
- Re-point the `test_gitlab_runner_role_shape.py` checks that read `harden.yml`, and the role-order check (`:137`). Polarity is kept.
- Code lands **with** the gate.

**Tests (first).** The re-pointed runner checks, plus `test_vm_harden_shape.py` (unchanged). Mutation proof: dropping `vm_harden` from the runner play reds; so does deleting the needrestart task.

**Integration.** The last consumer of the old in-role hardening moves over. VM 112 has run the shared role since Step 1.

**Demo.** ⛔ `just play-runner --check --diff` shows **exactly one** changed line: the drop-in comment `roles/gitlab_runner` → `roles/vm_harden`. Then `just play-runner` (sshd restarts once), then `just play-runner` again → `changed=0`. A password SSH to `.120` is still refused.

---

## Step 9: Runbook completion, measurements, exit review (X1–X7)

**Objective.** Every exit criterion is shown to hold (operator only), every §8 D item is measured and written back, the second person's onboarding is ready to run whenever they join, and the go-live decision can be made.

**Guidance.**
- **Runbook:** complete every §4.9 section, including:
  - "Upgrade"
  - "Restore", with the **monthly *Database Backup* check** and the by-hand off-VM copy before risky changes that stand in for the deferred backup phase
  - "Firewall rollback (stop YouTrack first)"
  - the "Go-live checklist", with an explicit line stating that the backup phase is deferred and that running live on L0 alone is an accepted risk
- **Remaining measurements:**
  - **D5:** a board open for more than 3 min through Traefik. If it breaks, file a **separate, gated** CT 111 change.
  - **D13:** whether YouTrack calls its own base URL.
  - **D14:** the WAN-IP hairpin from VM 112 (close it the way VM 120's Step 11 does) and `curl -6` from off-LAN.

  Write every result into the matching `research/*.md` and update the design's Appendix D.
- **Second person:** write the runbook's "Add the second person" procedure (design §4.9 item 6) and pin it with the guard. **Don't run it as part of this step.** It runs (the Access/OIDC policy emails, their account, an operator-run bootstrap) if and when they join, before or after go-live. Nothing in the exit review waits on it.
- **Gate list:** edit this plan's "Operator gates" section and the runbook to say that `play-youtrack` is ⛔ after go-live.

**Tests (first).** `test_youtrack_runbook_shape.py` requires:
- every §4.9 section
- the go-live checklist naming X1–X7
- `just play-youtrack -e youtrack_allow_upgrade=true` in "Upgrade"
- "stop YouTrack" before stage 0 in "Firewall rollback"
- the post-go-live gate statement
- the monthly *Database Backup* check and the deferred-backup accepted-risk line
- the "Add the second person" procedure with all steps (step 2, the tailnet grant, is the D15 grant of DEC-007) (Access + OIDC emails, account, bootstrap `humans` list, phone app, OIDC checks), and its statement that it is not a go-live condition

Mutation proof on a removed section.

**Integration.** Closes Steps 1–8.

**Demo.** An exit-review table in `implementation/progress.md`, one row per X1–X7, each with evidence (command output, screenshot reference, measured value) and status. The go-live decision is recorded with its date. ⛔ That decision is the operator's.
