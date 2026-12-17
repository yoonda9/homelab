# Progress: YouTrack Server on VM 112

## Current Step
Step 8 code half DONE (`task-1796754548-3dfe`, 241f341, review.passed 2026-12-08). Its leftovers row `runner-vm-harden-leftovers` (`task-1796755186-e920`) is closed (c5f7a2e, 224deb4). No code rows are open. Gate c3f3 closed 2026-12-11, so Step 8 is DONE. **LIVE since 2026-12-17 (DEC-020; exit review 49ab closed, table below).** The open gates b44a, 8f94 and aa0d are follow-ups after go-live, not blockers; c59d stays deferred. `just play-youtrack` is now operator-run only. DEC-019 gate ac06 closed 2026-12-17: the public name is track.yoonnation.com.
Loop-scoping note: rows from earlier loops are invisible to a bare `ralph tools task ready`; use `--all` (`task show`/`task start <id>` are not scoped).
Steps 1, 2, 3 code DONE (C4c live half: gate 1484 closed 2026-11-18); Steps 5-7 code rows done, gates open; Step 8 DONE (gate c3f3 closed 2026-12-11); Step 4 split (b44a live, c59d deferred); Step 9 gates blocked (see Completed Steps and the notes below).

## Active Wave
- None. The last routed wave (e920, closed 224deb4) is done and no further builder row is ready.
- Operator gates (not routed): b44a, 8f94, aa0d, 49ab; c59d deferred. c3f3 closed 2026-12-11 and ac06 (DEC-019) closed 2026-12-17 (Verification Notes).

## Verification Notes
(Builders append: task key → guard file, mutants tried and the FAIL line each produced, `just test` summary line, commit SHA.)

- code-assist:youtrack-server:step-01:vm-harden-role — guard scripts/test_vm_harden_shape.py (11 rows). Mutants:
  - drop `PasswordAuthentication no` -> `FAIL: tasks write 00-homelab-hardening.conf with the comment and all three directives`
  - remove the needrestart `when:` -> `FAIL: needrestart template (dest 50-vm-harden.conf) only when the list is non-empty and needrestart is installed`
  - dest renamed 50-gitlab-runner.conf -> same needrestart FAIL line
  - restored: PASS 11/11. `just test`: 59/60 steps OK incl. ansible-lint production; the one FAIL is scripts/test_plex_latency_runbook_shape.py (plex-latency.jsonl absent in this worktree, unrelated to this change).

- code-assist:youtrack-server:step-01:gate-apply-vm112 (`task-1794955204-fcc7`) — operator-run 2026-11-18 from this worktree at ee0a6ae.
  - How it was run: this worktree has no terraform.tfstate and no mise.local.toml. Tofu, gen-inventory and ansible ran with the main checkout's env (`mise exec -C /home/user/Work/homelab`) and `-state=/home/user/Work/homelab/tofu/terraform.tfstate`, so there is still one state file. The apply used a saved plan (`tofu plan -out`, then `tofu apply <planfile>`) that was diffed line for line against the reviewed plan first. Pre-apply state snapshot: /home/user/Work/homelab/tofu/pre-youtrack.tfstate (serial 36).
  - Pre-checks: VMID 112 absent (`qm config 112`: no such file); .112 no ping reply, ARP INCOMPLETE; local-lvm 1.08 TB available (>= 40 GB); template 9100 pkr-ubuntu26 present; operator key file set; preflight-tofu-auth OK (no PROXMOX_VE_API_TOKEN).
  - `tofu plan` (the no-churn proof the plan asks to record): "Plan: 4 to add, 0 to change, 0 to destroy." Creates: `proxmox_virtual_environment_firewall_ipset.youtrack_ipfilter["youtrack-pve"]`, `proxmox_virtual_environment_firewall_options.youtrack["youtrack-pve"]`, `proxmox_virtual_environment_firewall_rules.youtrack["youtrack-pve"]`, `module.youtrack["youtrack-pve"].proxmox_virtual_environment_vm.dev_vm`. The moved block printed "terraform_data.gitlab_runner_operator_keys has moved to terraform_data.service_vm_operator_keys" with no destroy/create. CT 110, CT 111 and VM 120 refreshed with no changes.
  - `tofu apply`: "Apply complete! Resources: 4 added, 0 changed, 0 destroyed." (VM created in 27s, id=112). State serial 36 -> 37, same lineage. A plan straight after: "No changes."
  - `just gen-inventory`: hosts.yml gains only the `youtrack` group (youtrack-pve, 192.168.1.112, user, become), no "static design fallback" comments; committed a77f11e.
  - cloud-init: done; "degraded" only for the Proxmox user-data `'user' of type string is deprecated` warning, identical on VM 120.
  - `just play-youtrack` #1: ok=47 changed=21 unreachable=0 failed=0 skipped=15 (one retry on the 200/302/401 wait). #2: ok=37 changed=0 failed=0 skipped=21.
  - SSH: key login as `user` OK. Password login (`-o PreferredAuthentications=password,keyboard-interactive -o PubkeyAuthentication=no`) -> "Permission denied (publickey)"; `sshd -T`: passwordauthentication no, kbdinteractiveauthentication no, permitrootlogin no, pubkeyauthentication yes.
  - Egress from .112: `curl -m5` to https://192.168.1.111, https://192.168.1.50:8006 and https://192.168.1.120 all rc=28 (timeout). Positive controls: DNS via the router resolves; https://www.jetbrains.com returns 200.
  - Ingress 8080: from the dev box .60, `nc -zv -w5 192.168.1.112 8080` -> "Connection timed out" (filtered). Positive control: from CT 111, `curl http://192.168.1.112:8080/` -> 200. On .112, docker-proxy listens on 0.0.0.0:8080 and [::]:8080, and localhost returns 200, so the block is the firewall, not a missing listener.
  - VM 120 untouched: `ssh user@192.168.1.120 true` rc=0. `just play-runner --check` cannot run as written (the recipe takes no ARGS: "justfile does not contain recipe `--check`"), so `ansible-playbook site.yml --limit gitlab_runner --check` was run from ansible/: ok=48 changed=1 failed=0. The one change is "gitlab_runner : Add the GitLab apt GPG key" (get_url; the key file exists since 2026-11-09). Main's code (860183a) gives the identical recap, so this is the existing baseline, not a regression from this branch (whose site.yml diff only appends the youtrack play). The gate's literal "changed=0" was waived by the operator on that evidence; the baseline is filed as a follow-up row (see the operator note at the end of this file).

- code-assist:youtrack-server:step-02:gate-live-wizard-state (`task-1794957751-824d`) — operator-run 2026-11-18 on VM 112 at a77f11e (same env/state setup as fcc7).
  - Two plays: covered by the fcc7 runs (#1 changed=21, #2 changed=0), both on the Step 2 role.
  - `docker inspect youtrack`: Config.Image = jetbrains/youtrack:2026.2.19840@sha256:3415da56...498a (the pin); RepoDigests = the same digest; State running / Running=true; StopTimeout=60; RestartPolicy unless-stopped; json-file max-size 10m max-file 3; User jetbrains; mounts backups, conf, data, logs under /srv/youtrack -> /opt/youtrack.
  - Stamps: conf/.homelab-configure-args = "--base-url=https://youtrack.yoonnation.com -J-Ddisable.configuration.wizard.on.upgrade=true -J-Djetbrains.hub.auth.login.throttling.enabled=true". conf/youtrack.jvmoptions active lines = exactly those two -D options. /srv/youtrack/.deployed-image = the pin. conf/internal/bundle.properties: base-url=https\://youtrack.yoonnation.com, listen-port=8080 (so the deployed two-call form kept --base-url through the -J call).
  - `docker logs youtrack`: "JetBrains YouTrack 2026.2 Configuration Wizard will be available on [https://youtrack.yoonnation.com/?wizard_token=<redacted>] after start". The wizard was not opened. The token lives in conf/internal/services/configurationWizard/wizard_token.txt; it was never printed or recorded.
  - **D4 (wizard state):** `curl -s http://127.0.0.1:8080/api/config?fields=version` -> HTTP 404 "Not Found", SERVLET InstallerServletDispatcher. The REST API is not served before the wizard completes; GET / -> 200 (the installer). Re-measure after setup in Step 3 (plan: "/api/config without auth after setup").
  - **D11 (one call or two):** one `configure --base-url=... -J... -J...` call is accepted (rc=0). Measured in scratch conf dirs on VM 112 with the pinned image: single call vs two calls -> identical non-secret settings (bundle.properties minus installation-uuid and additional-keystore-password, plus the active jvmoptions lines), and both identical to the live conf. Control: a base-url-only conf differs (no -D lines; youtrack.jvmoptions is not created at all), so the comparison discriminates. Verdict: collapse allowed -> filed configure-single-call (`task-1794963059-f986`).
  - **D11 side question:** `-Ddisable.configuration.wizard.on.upgrade=true` does NOT suppress the fresh-install wizard (the wizard line above appeared with it set).
  - **Extra finding (-J semantics):** -J options accumulate across calls (J1 then J2 separately leaves both active); removing one needs `-J+D<prop>` (writes a `+D<prop>` line). So dropping an entry from youtrack_jvm_options would re-run configure but leave the old option active -> filed jvm-option-removal (`task-1794963059-59ac`, blocked by f986). Scratch dirs removed; live conf mtime unchanged (2026-11-17 19:25:56 -0500, VM local time).
  - **Guard demo** (`just play-youtrack --check -e youtrack_image=jetbrains/youtrack:<tag>@sha256:<64 zeros>`; the guard task has check_mode false, so it runs for real while the rest is dry):
    - older pin 2026.1.10000 -> failed=1 at "Refuse unsafe YouTrack upgrades and any downgrade": "upgrade_guard: pin (2026, 1, 10000) is older than the deployed (2026, 2, 19840): decreases are refused". changed=0.
    - newer pin 2026.3.1 without allow -> failed=1 at the same task: "upgrade_guard: pin (2026, 3, 1) is newer than the deployed (2026, 2, 19840): pass -e youtrack_allow_upgrade=true". changed=0.
    - Before/after snapshot (container StartedAt and image, mtimes of compose.yml, .deployed-image and .homelab-configure-args): identical.
    - Deviation from the plan's demo wording: the newer-pin message names the -e flag, not "the runbook pointer". The runbook's Upgrade section is not written yet (Step 9: runbook-upgrade-restore-firewall-rollback); that row should also make the refusal point at docs/runbooks/youtrack.md#upgrade. The older-pin wording is "decreases are refused" rather than the plan's "refusing downgrade" (same meaning).
  - **Stop/restart:** `docker stop -t 60 youtrack` -> rc=0 in 2s, ExitCode 0, OOMKilled false, logs end "YouTrack process finished / Launcher is exiting" (graceful). Next `just play-youtrack` -> ok=39 changed=1 failed=0 (only "Start the container"); Running=true, StartedAt 2026-11-18T00:49:50Z, GET / -> 200. Play after that -> ok=37 changed=0 failed=0.

- code-assist:youtrack-server:step-03:gate-ct111-route-dns-wizard (`task-1794963788-1286`) — live half run 2026-11-18 from this worktree at e758ee7 (route code e62ba7c), same env setup as fcc7. Route applied by the operator's agent on the operator's instruction; wizard and admin UI by the operator.
  - **Route:** `ansible-playbook site.yml --limit docker_host --check --diff` -> ok=42 changed=1, the one change "Render the Traefik dynamic configuration", a purely additive diff (youtrack-headers, routers youtrack + youtrack-web, service youtrack -> http://192.168.1.112:8080); no handler (file provider hot-reload). Real run: ok=43 changed=1 failed=0, same single task.
  - Before the wizard, from .60 via `curl --resolve youtrack.yoonnation.com:443:192.168.1.111`: HTTP/2 200, X-Frame-Options SAMEORIGIN, HSTS max-age=31536000; includeSubDomains, nosniff; cert = the existing *.yoonnation.com wildcard (LE YR2, expires 2027-02-10), no new issuance. :80 twin 200; regression control whoami 200. .60 -> http://192.168.1.112:8080 times out (VM 112 admits 8080 from CT 111 only).
  - **C4a: not run, dropped (DEC-004).** `tailscale dns status` on fab: MagicDNS suffix taile69cf7.ts.net, the only split-DNS route is ts.net (no yoonnation.com route exists); youtrack.yoonnation.com has no public record; no tailnet peer advertises 192.168.1.0/24 (pve offline on the tailnet). The tailnet path is the ts.net node instead (DEC-006 -> adopted in DEC-007).
  - **C5:** wizard completed by the operator from a LAN machine with the hosts entry 192.168.1.111 youtrack.yoonnation.com. Operator-confirmed: HTTP listener (TLS stays on Traefik), base URL https://youtrack.yoonnation.com, listen port 8080, Advanced paths default, statistics off, guest off, Free plan before any user, Update Info update check on, JetBrains AI off.
    - Deviation, remediated: the wizard's "Create Admin Username" was NOT used. Afterwards the operator renamed the admin account's login in Administration > Access Management > Users (the field is editable; same account, no second one) and enrolled TOTP on it. Login, password and recovery codes to the vault.
  - **Demo (after setup), from .60 through Traefik:** GET / -> 200 with X-Frame-Options SAMEORIGIN and HSTS. With `-H 'X-Forwarded-Host: evil.example'`, generated redirects stay on the real host: /hub -> 302 https://youtrack.yoonnation.com/hub/ and /hub/api/rest/oauth2/auth -> 303 https://youtrack.yoonnation.com/hub/auth/oauth/error?..., both identical in host to the requests without the header.
    - Mechanism (measured after close, from CT 111 straight to http://192.168.1.112:8080): YouTrack itself TRUSTS X-Forwarded-Host (Host youtrack.yoonnation.com + XFH evil.example -> 302 https://evil.example/hub/) and builds redirects from the request host (Host youtrack.taile69cf7.ts.net -> 302 https://youtrack.taile69cf7.ts.net/hub/). The demo passes only because Traefik's static config sets no forwardedHeaders (default: no trusted IPs), so Traefik overwrites client XFH on both entrypoints. Any future forwardedHeaders.trustedIPs/insecure on an entrypoint that reaches YouTrack reopens host injection: guard it.
    - **Defect found (latent, Step 4 tunnel path):** on the :80 twin, GET http://youtrack.yoonnation.com/hub -> 302 **https://youtrack.yoonnation.com:80/hub/**. youtrack-headers forces X-Forwarded-Proto https while Traefik sends X-Forwarded-Port 80; direct check: XFP https + X-Forwarded-Port 80 -> https://...:80/hub/, + X-Forwarded-Port 443 -> https://.../hub/. Fix: youtrack-headers customRequestHeaders also sets X-Forwarded-Port "443"; guard row pins it next to XFP https. docker_host code -> lands with the first docker_host gate (48d2 or gate-tsnet-node).
    - Hub redirect check for the ts.net name (from CT 111, YouTrack service id 8810cfc9-b8bb-4987-9afb-ab6c0d0b5246, frontend ring url is relative "/hub"): /hub/api/rest/oauth2/auth with redirect_uri https://youtrack.yoonnation.com/oauth -> 303 to /hub/auth/login (accepted); with Host + redirect_uri on youtrack.taile69cf7.ts.net -> 303 to /hub/auth/oauth/error (REJECTED until Hub lists the ts.net URL).
  - Guest off, measured: unauthenticated /api/users/me, /api/issues, /api/admin/projects -> 401 "You are not logged in."; /hub/api/rest/users/me -> 200 {"login":"guest","guest":true,"banned":true}.
  - **D4 (after setup):** GET /api/config?fields=version without auth -> 200 {"version":"2026.2","$type":"FrontendConfig"} (x-youtrack-user: guest). Wizard state was 404 InstallerServletDispatcher (824d). The version is readable without a login.
  - **D7:** the Free license shows no date (operator, License Details).
  - **D8 (partly):** "Create Admin Username" unmeasured (option not used); the admin login is renameable in place afterwards. The Hub service base-URL list is NOT yet recorded: it is read when the operator adds https://youtrack.taile69cf7.ts.net to it in the ts.net gate (DEC-007), so that row carries D8's remaining half.

- code-assist:youtrack-server:step-05:gate-bootstrap-run (`task-1794965655-bcf4`) — operator-run 2026-11-18 from fab (hosts entry 192.168.1.111 youtrack.yoonnation.com), session token `bootstrap-session` (deleted after). Gate stays OPEN for X5 (first 02:00 archive).
  - The script, written against the docs, failed live; fixed during the gate with the operator's go-ahead, each fix measured live first (temporary admin token; probe objects deleted afterwards):
    - Role permissions are `{key, id, name}` objects, not `{"permission": {"key"}}` (KeyError on the first dry run).
    - The config names permissions by display name; the API uses keys (`Delete Issue` = `JetBrains.YouTrack.DELETE_ISSUE`). Without translation through `/api/permissions`, `remove` matched nothing and **Agent would have kept Delete Issue**. Unknown names now refuse.
    - Role update needs `{"id": key, "$type": "Permission"}`; `{"id"}` alone answers 200 and **wipes** the role; `{"key"}` is a 400. The server adds implied permissions (29 of 53 imply others), so the script compares against the closure and reads every role write back.
    - The live OpenAPI is wrong in both directions: `POST /api/assignedRoles` works (listed GET-only; shape `{role, holder{$type UserGroup}, scope{$type GlobalScope|ProjectScope, project}}`), `Role.permissions` is writable (listed read-only), while `POST /api/groups/{id}/ownUsers/{userId}` (listed) is a 404 for a new member: use `POST /api/groups/{id}/ownUsers {"id"}`. Team members go to `team/ownUsers` (`team/users` is GET-only).
    - Boards: the swimlane `CustomFilterField` must be referenced by id, which is the custom field's id (Type = 157-1); `{"name": "Type"}` is a 400 "Property Entity.id is required".
    - `humans: [david]` -> `[yoonda]` (DEC-008: the operator's login is yoonda, display name David).
    - A final `verify` step re-reads memberships, teams and assignments; a write that answers 200 but does not persist is a refuse row. Tests 21/21 (fake server rebuilt on the measured shapes; mutants for names-as-keys, missing `$type`, missing closure, item-path membership, field-by-name board).
  - Runs: #1 partial (backup + humans, then the item-path 404); #1b converged (agents, roles, `agent`, HOMELAB, LUMO, 3 assignments; boards 400 -> UI checklist); #2 all ok, 0 state change; HOMELAB Epics created by the board probe, LUMO Epics by run #3; run #3 all ok.
  - Read back independently: Agent 23 permissions, no Delete*, no Apply Commands Silently, Update Article present; Agent Directory 1 (Read User Basic); assignments Agent @ HOMELAB, Agent @ LUMO, Agent Directory @ global, all to `agents`; both boards enabled, swimlanes Type = [Epic]; backup isOn, `0 0 2 * * ?`, keep 7, TAR_GZ.
  - UI: "2FA Required" set on `agents` (operator). Effective permissions: REST cannot show them (UI checklist row).
  - **D10:** each project's team gets Contributor in that project automatically, and the leader (yoonda) also gets Project Admin. **D9:** Type includes Epic on a project created without a template.
  - **Pending:** X5 after the next 02:00 run: the archive exists, `sudo tar -tzf` lists it, file mode, atomic write. Then close bcf4.

- code-assist:youtrack-server:step-04:gate-hub-hardening-monitors-drills (`task-1794978139-b44a`) — D6 only so far (2026-11-18); the gate stays OPEN for Hub hardening, C10, the drills and D12.
  - **D6 (the phone app off-LAN through Access): no.** The operator reported that the YouTrack app cannot authenticate at https://youtrack.yoonnation.com. From .60 through the Cloudflare edge (`curl --resolve youtrack.yoonnation.com:443:104.21.20.47`), `/api/config?fields=version`, `/hub/api/rest/oauth2/auth` and `/hub/api/rest/oauth2/token` each answer 302 to mute-sun-0c20.cloudflareaccess.com/cdn-cgi/access/login/youtrack.yoonnation.com (the meta JWT shows service_token_status false, is_warp false). The app sends neither the CF_Authorization cookie nor `CF-Access-*` headers (youtrack-mobile HEAD eb30933: config.ts GET /api/config unauthenticated; auth-base.ts and oauth2-helper.ts make the token call natively).
  - ts.net premise, from the LAN: `GET /api/config?fields=ring(url,serviceId),mobile(serviceId,serviceSecret)` returns `ring.url` "/hub" (relative) and a mobile serviceId with no secret. The app prepends the typed URL to a relative ring.url (config.ts handleRelativeUrl), so an app pointed at https://youtrack.taile69cf7.ts.net stays on that host; no secret means it goes straight to "Log in with Browser". Proven only by gate 1484's demo (DEC-012).

- code-assist:youtrack-server:step-03:gate-tsnet-node (`task-1794967208-1484`): live half run 2026-11-18 by the operator's agent on the operator's instruction. It ran from this worktree with main's mise env and touched CT 111 only. Diffs were redacted in the stream (every KEY=value line and every token, password or secret line), so no secret reached disk or the transcript.
  - **Play #1 at 7821b06.**
    - `--check --diff`: ok=43 changed=5. The compose file gained the tailscale service and its volume, .env gained TS_AUTHKEY, both youtrack routers gained the ts.net Host, and the serve dir and serve.json were added.
    - Real run: ok=44 changed=6 (the dry run's 5 plus compose up).
    - Container snapshot: only stack-tailscale-1 is new; the other 12 kept their id and StartedAt. The device is ct111-tailscale with tags [tag:ct111] and KeyExpiry none, and it advertises svc:youtrack.
  - **Console fixes the operator made, each measured from fab:**
    1. Host approval. Afterwards the host's own AllowedIPs gained the VIP and its caps gained service-host and services/youtrack.
    2. **The default policy does not give clients a Service VIP.** After approval, fab's netmap still left the VIP out of the host peer's AllowedIPs. The explicit grant `autogroup:member` -> `svc:youtrack` `tcp:443` was needed. **D15:** the host's packet filter is exactly one rule, tcp/443 to the VIP from the 8 member devices. fab's own packet filter is empty, so the policy has no allow-all.
    3. **The Service's port definition must match what the host serves.** It listed tcp:80 and tcp:443 while the host serves only 443, and clients got no VIP route until tcp:80 was removed.
    4. **HTTPS certificates were off.** The TLS handshake failed with an internal-error alert, and the host log said "your Tailscale account does not support getting TLS certs". The operator enabled certificates.
  - The first good curl returned 200 with SAMEORIGIN but **no HSTS**. The cause: tailscale serve terminates TLS and forwards plain HTTP to the :80 twin, and Traefik omits STS on non-TLS requests. Fixed in 0a42c79 (`forceSTSHeader: true`, a guard arm, 3 mutants that fail).
  - **The tailnet was renamed mid-gate** from taile69cf7.ts.net to comet-wrasse.ts.net (MagicDNS suffix measured). The repo was re-pointed in 45e6f70.
  - **Play #2 at 45e6f70.** `--check --diff`: changed=2 (forceSTSHeader and both Host rules in dynamic.yml; the name in serve.json). Real run: ok=44 changed=2. All 13 containers kept their id and StartedAt.
  - **Demo from fab (a tailnet device):**
    - `https://youtrack.comet-wrasse.ts.net/` returns HTTP/2 200 with `strict-transport-security: max-age=31536000; includeSubDomains` and X-Frame-Options SAMEORIGIN.
    - `/api/config` returns 2026.2 with ring.url "/hub".
    - **Host preservation holds (DEC-007 option a):** Traefik matched the ts.net Host, and /hub redirects 302 to https://youtrack.comet-wrasse.ts.net/hub/ with no :80.
    - The tunnel path still answers 302 to Access, and the LAN :80 twin now also sends HSTS. The old taile69cf7 name is dead.
  - **Hub, operator-directed:** done with a temporary admin token, now deleted from disk; the operator revokes it.
    - The YouTrack service's baseUrls had its taile69cf7 entry replaced with https://youtrack.comet-wrasse.ts.net. The read-back diff shows only baseUrls changed.
    - Probes: oauth2/auth with redirect_uri /oauth, /oauth?v2 and /admin/hub returns 303 to /hub/auth/login on both hosts. Before the change, the new name returned /hub/auth/oauth/error.
    - Rollback: POST baseUrls [http://127.0.0.1:8080, https://youtrack.yoonnation.com].
  - **Phone demo (operator, 2026-11-18): PASS.** With Tailscale on, the YouTrack app pointed at https://youtrack.comet-wrasse.ts.net logged in (DEC-012). This is X2's phone criterion. **Gate 1484 CLOSED.**

- code-assist:youtrack-server:step-05:gate-x5-first-archive (`task-1794977032-63a1`) — **X5: PASS.** Read-only check on VM 112 by the operator's agent, 2026-11-19T02:56Z (ssh user@192.168.1.112, sudo; nothing written).
  - `/srv/youtrack/backups/` holds exactly one file: `2026-11-19-02-00-00.tar.gz`, 14,871,445 bytes, mtime 2026-11-19T02:00:00.76Z. There is no temp or partial file beside it, so the write is atomic as far as a directory listing can show.
  - `sudo tar -tzf` exits 0 and lists 80 entries (`youtrack/00000000000.xd`, `youtrack/backup-metadata`, `youtrack/blobs/...`).
  - Mode and owner: the archive is 0644 13001:13001 inside a 0750 13001:13001 directory. The directory mode is what keeps other local users out; the file's own world-read bit is not.
  - **Clock answered: the schedule `0 0 2 * * ?` runs on the container's UTC clock.** It fired at 02:00Z (21:00 on the VM's America/New_York clock). 07:00Z on 11-18 passed after the bootstrap enabled backups and left no archive.
  - Retention (keep 7) is not observable until the eighth run.

- code-assist:youtrack-server:step-06:gate-mint-agent-token-mcp-demo (`task-1794967635-10bb`) — **CLOSED 2026-11-20**: X3 demo PASS 2026-11-19, LUMO-8 deleted by hand by the operator.
  - Client side ready on fab: `~/.local/bin/youtrack-mcp-headers` (headersHelper; first built on GNOME Keyring, now reads the systemd credential in the Token bullet; accepts only a `perm-` or `perm:` value, never prints it; stub-tested). `/mcp` over https://youtrack.comet-wrasse.ts.net answers 401 with a Bearer challenge.
  - **Blocker: `agent` had no Hub identity.** Minting in Account Security failed ("User with id=null was not found"): the page called `/hub/api/rest/users/null/permanenttokens` (404). YouTrack user 2-2 `agent` has ringId null. Root cause in youtrack.log: the bootstrap's `POST /api/users` (2026-11-18T03:26:52Z) answered 200 while YouTrack's forward `POST /hub/api/rest/users` with the session token got **401**; the runbook said to mint `bootstrap-session` with scope YouTrack only (DEC-016).
  - **Fixed offline (committed at the gate close):** bootstrap step_admin compares Hub `/users/me` with YouTrack's login (Hub answers unattributed calls as guest, 200); step_users refuses a managed user with ringId null before and after a create; boards accept any project board with Type: Epic swimlanes. Guards +6 (28/28), 2 file mutants and 3 ad-hoc mutants red; yaml guard LUMO-only (7/7); `just test` 66/67 (known plex-latency). Runbook scope corrected. vars.yml LUMO only (DEC-015). Live dry run with the fixed script: rc=2, refuse row "user agent ... ringId null", "would add Agent -> agents @ LUMO", board ok on Lumologic Kanban Board.
  - **Repair attempts (operator-approved):** `DELETE /api/users/2-2` → 400; the build's OpenAPI has no user delete/ban/merge and lists every User field read-only. Linking via Hub: `POST /hub/api/rest/users {login: agent}` → 200, but YouTrack mirrored it as a NEW user 2-3 `agentwElY` (log: RingUserDetailsSync "Cannot update login field for user agentwElY. Login value from Hub (agent) is not unique."). Reverted with `DELETE /hub/api/rest/users/<id>` → 200, but the YouTrack mirror 2-3 stayed (watched 5 min), now with a dangling ringId. **State: Hub clean (guest, yoonda); YouTrack has two dead records, 2-2 `agent` (ringId null) and 2-3 `agentwElY` (dangling ringId), neither with activity.**
  - **Resolved (operator-approved, 2026-11-19):** renamed the dead records out of the way (`POST /api/users/{id}` with a new login works although the OpenAPI lists it read-only): 2-2 -> `zz-dead-agent-1`, 2-3 -> `zz-dead-agent-2`; 2-2 removed from `agents`. They cannot be deleted (REST has no user delete; the UI says "User agent is not mapped to hub"). Fixed bootstrap: dry run planned 3 writes, run 1 made them (create `agent`, add to `agents`, Agent @ LUMO), run 2 wrote nothing. New `agent` = 2-4, Hub d6884be2, in Hub's `agents`.
  - **Token:** two mints were lost before storage (parser expected `perm:`, but 2026.2 mints `perm-...`; then GNOME Keyring on this headless host has only the session collection) and both were revoked (48-5, 48-6). Store switched to an encrypted systemd user credential `~/.config/youtrack-mcp/agent.cred` (0600), helper rewritten and stub-tested; mint pipeline pre-flights the store and revokes on a failed store.
  - **403 at `/mcp` (DEC-017):** see the decision. Cleared "2FA Required" on `agents` (operator's choice); re-minted `claude-fab-2026-11` (48-11) with scopes YouTrack + YouTrack Administration; old 48-7 revoked. Three throwaway probes (48-8, 48-9, 48-10) were each revoked in the same command. `agent` holds exactly one token. Effective permissions: 26; no DELETE_ISSUE, DELETE_COMMENT, DELETE_ATTACHMENT_ISSUE, APPLY_COMMANDS_SILENTLY; UPDATE_ARTICLE present; nothing admin.
  - **Claude Code:** `claude mcp add-json --scope user youtrack` with url https://youtrack.comet-wrasse.ts.net/mcp and the headersHelper; `claude mcp list`: **youtrack ✔ Connected**; `~/.claude.json` holds no token literal.
  - **X3 demo (headless `claude -p`, youtrack tools only): PASS.** search_issues (5 LUMO issues); create_issue LUMO-6 (Epic) and LUMO-7 (Task); link_issues LUMO-7 subtask of LUMO-6; update_issue (description); create_article LUMO-A-1 then update_article (second line); create_issue LUMO-8 "delete probe". Read back as admin: reporter and updater `agent` on all three issues, LUMO-7 parent LUMO-6, its create/description/link activities authored by `agent`; LUMO-A-1 reporter and updatedBy `agent`, both lines present.
  - **Delete probe:** `DELETE /api/issues/LUMO-8` with the agent token -> **403 Forbidden**; LUMO-8 still existed. The operator then deleted it by hand (2026-11-20); read back with the agent token, `GET /api/issues/LUMO-8` -> 404. LUMO-6 and LUMO-7 are gone too.
  - Guards: runbook +4 arms (17/17, 4 mutants red), token guard learns the `perm-` form (3/3; plant + slug control; old-regex mutant red).

- code-assist:youtrack-server:step-08:gate-runner-adopts-vm-harden (`task-1794975677-c3f3`) — **CLOSED 2026-12-11: Step 8 demo PASS.** The operator ran the plays from main at e5c47be (fast-forwarded per DEC-018; origin/main matches). The operator's agent repeated the dry run and made the read-only checks.
  - `just play-runner --check --diff`: ok=49 **changed=2**, measured by the operator and repeated by the agent. One change is the drop-in's comment line (`roles/gitlab_runner` -> `roles/vm_harden`), the only line in the diff. The other is the `vm_harden : Restart ssh` handler that line notifies. The task's "exactly one changed line" holds for the diff; the recap also counts the handler. config.toml, the apt key and the runner packages report ok.
  - First `just play-runner` (operator): changed=2 (the drop-in plus one sshd restart). Second: **changed=0**.
  - Read-only checks after the plays (ssh user@192.168.1.120, sudo -n):
    - Drop-in line 1 reads `# Managed by Ansible (roles/vm_harden). Sorts first, so it wins.`, mtime 2026-12-11T14:15:17Z.
    - sshd has been active since 14:15:19Z, so it restarted once and the second play did not restart it.
    - `sshd -T`: passwordauthentication no, kbdinteractiveauthentication no, permitrootlogin no, pubkeyauthentication yes.
    - sshd_config.d holds 00-homelab-hardening.conf and 60-cloudimg-settings.conf; there is no 50-cloud-init.conf.
    - `passwd -S user` reports L (locked). gitlab-runner is active.
  - Password probe: `ssh -o PubkeyAuthentication=no -o PreferredAuthentications=password,keyboard-interactive user@192.168.1.120` -> `Permission denied (publickey).` The operator saw the same refusal.
  - Found here, fixed outside Step 8 in dce126e: the gitlab_runner `Template config.toml` task had neither `no_log` nor `diff: false`, so a `--diff` run that changed config.toml would have printed the runner tokens. It reported ok in this demo, so nothing was printed. The same gap held for docker_host's .env and blackbox.yml renders. All three now set `diff: false`, guarded by scripts/test_secret_renders_hide_diff.py.

- code-assist:youtrack-server:dec-019:gate-public-name-switch (`task-1797475196-ac06`) — **CLOSED 2026-12-17: the public name is track.yoonnation.com (DEC-019).** The operator ran runbook "Public name (DEC-019)" items 1-8. The operator's agent ran the checks read-only from the dev box, with every address pinned by `--resolve`:
  - **Off-LAN (Cloudflare edge 104.21.20.47 and 172.67.191.88):** `track.yoonnation.com` and `youtrack.yoonnation.com` both answer 302 to `mute-sun-0c20.cloudflareaccess.com/cdn-cgi/access/login/<host>`. The `kid` values hash the same (sha256 17346d84fcaf), so both names are on the one Access app and its AUD did not change. Public DNS for `track` resolves to the same two edge IPs.
  - **LAN (Traefik on 192.168.1.111):** `https://track.yoonnation.com/` answers HTTP/2 200 with SAMEORIGIN and HSTS. The old name answers 301 to the same path and query on `https://track.yoonnation.com` (/issues, /issues/LUMO-1?q=a%20b, /), and POST /api/x answers 308. On the tunnel's :80 entry, Host track answers 200 and Host youtrack answers 301.
  - **Tailnet:** `https://youtrack.comet-wrasse.ts.net/` answers 200 with SAMEORIGIN and HSTS. The youtrack MCP (`get_current_user`) answers as `agent`.
  - **Traefik API (traefik.yoonnation.com/api/http/routers):** youtrack and youtrack-web are enabled on `Host(track.yoonnation.com) || Host(youtrack.comet-wrasse.ts.net)`, service youtrack. youtrack-legacy and youtrack-legacy-web are enabled on `Host(youtrack.yoonnation.com)`, service noop@internal.
  - **Hub (service 8810cfc9-…, read from the anonymous `/api/config`):** `/hub/api/rest/oauth2/auth` with redirect_uri `https://track.yoonnation.com/oauth` answers 303 to `track.yoonnation.com/hub/auth/login`, and the ts.net redirect_uri gets the same. The control, `https://evil.example/oauth`, answers 303 to `/hub/auth/oauth/error`. So Hub accepts the new name, and its own login URL is on track.
  - **VM 112 (ssh, sudo -n):** the configure stamp and `conf/internal/bundle.properties` both read `base-url=https://track.yoonnation.com`. The stamp mtime is 2026-12-17T03:17:38Z. The container youtrack started at 03:17:38Z with restarts=0, so it restarted once. The 02:00Z backup of 12-17 is present.
  - Operator-reported, not probed: Uptime-Kuma's Access-guard monitor moved to track, and bookmarks were updated. **Left over:** the dev box's `/etc/hosts` still reads `192.168.1.111 youtrack.yoonnation.com` only. The runbook form is `192.168.1.111 track.yoonnation.com youtrack.yoonnation.com`. Until it changes, this box reaches track through Cloudflare, not the LAN.

## Completed Steps
- Step 1 — VM 112 infrastructure: DONE 2026-11-18. Code rows 74a3, 34d8, f0f5, 80c0, 9423, justfile-play-youtrack (5542232), a5b5; gate fcc7 closed by the operator after the live checks above (hosts.yml a77f11e).
- Step 2 — `youtrack` role core: DONE 2026-11-18. Code rows 0b6c (ca7dec3), 5b46 (ff3748c), 6f79 (6073c7d), 5002 (7ef6851), 65e2 (f8db20c), 81c5 (5c8e7b5), 73f3 (ee0a6ae); gate 824d closed by the operator after the live checks above (D4 and D11 recorded). Follow-ups f986 and 59ac filed.
- Step 8 — VM 120 adopts `vm_harden`: DONE 2026-12-11. Code rows 3dfe (241f341) and e920 (c5f7a2e); main fast-forwarded per DEC-018; gate c3f3 closed after the operator's demo (evidence under Verification Notes).

## Step 1 wave — row status
- DONE: vm-harden-role (task-1794955091-74a3) — commit 7f1b16b, review.passed (guard 11/11, ansible-lint OK, runner role diff empty).
- DONE: tofu-vm-and-moved (task-1794955204-34d8) — commit 7444364, review.passed (youtrack tofu shape 5/5, runner guard 6/6, moved-block and vm_id mutants red, tofu validate ok). Nits: commit subject differs from spec; firewall marker is docstring-only.
- DONE: site-play-youtrack (task-1794955130-f0f5) — commit 3a95591, review.passed (guard 22/22; drop-vm_harden and hosts youtrack->all mutants red, tree restored). syntax-check/lint not runnable here (vault env unset).
- DONE: youtrack-firewall (task-1794955204-80c0) — commit bbc5534, review.passed (youtrack tofu guard 13/13, runner firewall 11/11, runner tofu 6/6, tofu validate ok; mutants red).
- DONE: gen-inventory (task-1794955204-9423) — commit-diff review.passed (9/9; fallback->.113 and user->vm mutants red; hosts.yml untouched).
- Remaining: justfile-play-youtrack, runbook-skeleton; ⛔ gate-apply-vm112 (last).

## Step 1 — tofu firewall + guard narrowing (task-1794955204-80c0)

Added tofu/youtrack_firewall.tf (youtrack_ipfilter / youtrack / youtrack; stage var). Extended test_youtrack_tofu_shape.py (13 claims). Runner guards scoped to gitlab_runner_firewall.tf, plus a claim that runner-gated resources live only there.
`just test`: 60/61 green; only red is the env-only test_plex_latency_runbook_shape (untracked jsonl absent in worktree). tofu validate OK.

Mutation proof (snapshots restored with /bin/cp -f), FAIL lines:
- out ACCEPT tcp 443 dest 192.168.1.111 -> youtrack: "FAIL: egress: both DNS ACCEPTs precede the DROPs, drops == the eight, no ACCEPT to .111 (... leaks=[{... 'dest': '192.168.1.111', 'dport': '443'}])"
- rename rules youtrack -> vm -> youtrack: "FAIL: firewall resources: ... names exactly [...]" (+ egress, ingress FAIL; 3/13)
- drop 169.254 rule -> youtrack: "FAIL: egress: ... drops == the eight" (1/13)
- 8080 source -> 192.168.1.0/24 -> youtrack: "FAIL: ingress exactly 22 from the LAN and 8080 from the docker host" (1/13)
- runner ipset loses for_each -> runner firewall guard: "FAIL: every firewall resource is stage-gated and per-VM", "FAIL: stage 0 (rollback) ...", "FAIL: every firewall resource is per-VM" (3/11)
- runner rules drop ::/0 -> "FAIL: drops cover RFC1918, tailnet, multicast, broadcast, IPv6 (missing=['::/0'])" (1/11)
- runner-gated resource placed in youtrack_firewall.tf -> "FAIL: runner-gated firewall resources live only in gitlab_runner_firewall.tf" (runner firewall guard 1/11) and "FAIL: runner firewall resources live only in gitlab_runner_firewall.tf, which holds rules.vm" (runner tofu guard 1/6)

## Finalizer note (review.passed, step 8 gitlab-runner prune, 30bfaac)
- Reviewed task id task-1794261973-8a9c is not in this loop's store (event predates it); nothing to close. Prune shape test 5/5 reproduced; sqlite runbook follow-up already done.
- DONE: justfile-play-youtrack — commit 5542232.
- Next ready: runbook-skeleton (task-1794955204-a5b5), then ⛔ gate-apply-vm112 (operator-gated, last).

## Finalizer note (review.passed, runbook-skeleton a5b5)
- DONE: runbook-skeleton (task-1794955204-a5b5) — review.passed (10 headings in order + TOC, 7/7 green, diff scoped to 2 new files). Task closed.
- Step 1 code rows all DONE. Only ready row is the ⛔ gate-apply-vm112 (operator: `just apply`, commit hosts.yml via gen-inventory, play-youtrack x2, live demo). Filed; not run by the loop. Resume: operator runs the gate and closes task-1794955204-fcc7.
- Step 2 (`youtrack` role core) code is deploy-independent (plan: tofu/role code may land early; its live Demo waits on the gate), so advancing to cut the Step 2 wave. Step 3+ stays held until Step 2's live check passes.

## Finalizer note (review.passed, role-defaults-meta ca7dec3)
- DONE: role-defaults-meta (task-1794957743-0b6c) — commit ca7dec3, review.passed (defaults match design 5.2, meta equals gitlab_runner's four params, role-shape test 6/6, ansible-lint green, 3 files). yamllint line-length is not a gate.
- Next: site.yml play-join (task-1794957746-81c5) and role-dirs-compose / upgrade-guard now unblocked; ⛔ gate-apply-vm112 remains operator-gated.

## Queue master note (queue.advance after role-defaults-meta ca7dec3)
- Step 2 wave: role-defaults-meta closed. Ready set: role-dirs-compose (task-1794957746-5b46, P1), role-upgrade-guard (task-1794957746-6f79, P2), site-play-adds-youtrack-role (task-1794957746-81c5, P2).
- Published tasks.ready for role-dirs-compose first (P1; shared role shape). upgrade-guard and site-play remain ready for the next iterations; configure/run/cross-file rows stay blocked.

## Finalizer note (review.passed, role-dirs-compose ff3748c)
- DONE: role-dirs-compose (task-1794957746-5b46) — commit ff3748c, review.passed (design 5.3: grace 60s, 8080, 4 mounts, json-file 10m/3; dirs 13001/0750 no ACL; 9/9 guard rows; ansible-lint clean). Task closed.
- Next ready: role-upgrade-guard (task-1794957746-6f79), site-play-adds-youtrack-role (task-1794957746-81c5); role-configure now unblocked. ⛔ gate-apply-vm112 stays operator-gated.

## Queue master note (queue.advance after role-dirs-compose ff3748c)
- Step 2 wave: role-dirs-compose closed. Ready set (`ralph tools task ready`): role-upgrade-guard (task-1794957746-6f79, P2), site-play-adds-youtrack-role (task-1794957746-81c5, P2), role-configure (task-1794957751-5002, P2). Gate `task-1794955204-fcc7` stays operator-gated.
- Published tasks.ready for role-upgrade-guard first: role-run (task-1794957751-65e2) is blocked by both it and role-configure, and the guard is the first task in the plan's Step 2 order. site-play and configure remain ready for the next iterations.

## Finalizer note (review.passed, role-upgrade-guard 6073c7d)
- DONE: role-upgrade-guard (task-1794957746-6f79) — commit 6073c7d, review.passed (guard 17/17, role shape 10/10; helper covers missing/equal/older/newer x allow x archive none/stale/corrupt/partial; numeric compare, fail-closed on unparseable; wired after dirs, check_mode false). ansible-lint not re-runnable here (vault-pass env); builder reported clean. Task closed.
- Next ready: site-play-adds-youtrack-role (task-1794957746-81c5), role-configure (task-1794957751-5002); role-run unblocks after configure. ⛔ gate-apply-vm112 stays operator-gated.

## Queue master note (queue.advance after role-upgrade-guard 6073c7d)
- Step 2 wave: role-upgrade-guard closed. Ready set (`ralph tools task ready`): site-play-adds-youtrack-role (task-1794957746-81c5, P2), role-configure (task-1794957751-5002, P2). Gate `task-1794955204-fcc7` stays operator-gated.
- Published tasks.ready for role-configure first: it is the only open blocker of role-run (task-1794957751-65e2), so it is on the critical path. site-play has no dependents apart from the gate and remains ready for the next iteration.

## Finalizer note (review.passed, role-configure 7ef6851)
- DONE: role-configure (task-1794957751-5002) — commit 7ef6851, review.passed (design 4.4 row 4: stamp under conf/, jvmoptions trigger, stop -t 60 only, two-call switch default false pending D11, wired in main.yml; role-shape 12/12, ansible-lint 0 failures). Two-call -J overwrite semantics unmeasured; covered by live gate D11. Task closed.
- Next ready: site-play-adds-youtrack-role (task-1794957746-81c5); role-run (task-1794957751-65e2) now unblocked. Gate fcc7 stays operator-gated.

## Queue master note (queue.advance after role-configure 7ef6851)
- Step 2 wave: role-configure closed. Ready set (`ralph tools task ready`): role-run (task-1794957751-65e2, P2), site-play-adds-youtrack-role (task-1794957746-81c5, P2). Gate task-1794955204-fcc7 stays operator-gated.
- Published tasks.ready for role-run first: it is the only open blocker of cross-file-equalities (task-1794957751-73f3) and of the Step 2 live gate (task-1794957751-824d), so it is on the critical path. site-play has no dependents apart from the gate and remains ready for the next iteration.

## Finalizer note (review.passed, role-run f8db20c)
- DONE: role-run (task-1794957751-65e2) — commit f8db20c, review.passed (role shape 13/13, ansible-lint clean; 3 mutants red: 401 dropped, State.Running, compose drift; task-order guard exact; stamp copy unconditional/idempotent). just test only fails env-only plex-latency shape, untouched by diff. Task closed.
- Next ready: site-play-adds-youtrack-role (task-1794957746-81c5); cross-file-equalities (task-1794957751-73f3) now unblocked. Gates fcc7 and 824d stay operator-gated.

## Queue master note (queue.advance after role-run f8db20c)
- Step 2 wave: role-run closed. Ready set (`ralph tools task ready`): site-play-adds-youtrack-role (task-1794957746-81c5, P2), cross-file-equalities (task-1794957751-73f3, P3). Gate fcc7 stays operator-gated.
- Published tasks.ready for site-play-adds-youtrack-role first: it edits the shared site.yml play shape (order mutators before decorators); cross-file-equalities is guard-only and stays ready for the next iteration.

## Finalizer note (review.passed, site-play-adds-youtrack-role 5c8e7b5)
- DONE: site-play-adds-youtrack-role (task-1794957746-81c5) — commit 5c8e7b5, review.passed (roles [vm_harden, youtrack], needrestart exclude docker/containerd; layout guard 22 OK / 0 FAIL; 2 mutants red). ansible syntax-check fails only on missing geerlingguy.docker (env). Task closed.
- Next ready: cross-file-equalities (task-1794957751-73f3). Gates fcc7 and 824d stay operator-gated.

## Queue master note (queue.advance after site-play-adds-youtrack-role 5c8e7b5)
- Step 2 wave: site-play-adds-youtrack-role closed. Ready set (`ralph tools task ready`): cross-file-equalities (task-1794957751-73f3, P3). Gates fcc7 and 824d stay operator-gated.
- Published tasks.ready for cross-file-equalities: it is the last code row of the Step 2 wave; the only remaining open items are the two operator gates.

## Finalizer note (review.passed, cross-file-equalities ee0a6ae)
- DONE: cross-file-equalities (task-1794957751-73f3) — commit ee0a6ae, review.passed (listen-port==firewall dport guard 14/14; mutant dport 8080->8082 reds exactly that check; test-only +8 lines, nothing weakened). Task closed.
- Step 2 code rows all closed. Only open tasks: gates fcc7 (apply VM 112) and 824d (live wizard-state), both operator-gated. Steps 3-9 unstarted; advancing so the planner can cut the next deploy-independent row (e.g. Step 5 yt-bootstrap code) or park.

## Queue master note (queue.advance after cross-file-equalities ee0a6ae)
- Step 2 wave: all code rows closed. `ralph tools task ready` lists only gate-apply-vm112 (`task-1794955204-fcc7`, P4, ⛔ operator: `just apply` on VM 112, commit hosts.yml, play-youtrack x2, live checks). gate-live-wizard-state (`task-1794957751-824d`) is open and blocked by that gate.
- Ready set is entirely operator-gated, so no tasks.ready is published; the loop parks with queue.empty for the finalizer. Step 3+ stays held per plan.md "Proof first" until Step 2's live check passes. No new rows were cut.

## Finalizer note (PARKED on queue.empty)
- Blocked: ready set is entirely operator-gated. gate-apply-vm112 (task-1794955204-fcc7: `just apply` on VM 112, gen-inventory + commit hosts.yml, play-youtrack x2, live demo checks) waits on the operator; gate-live-wizard-state (task-1794957751-824d) is blocked by it. All Step 2 code rows are closed. Steps 3-9 are held until the Step 2 live check passes (plan "Proof first").
- Resume: operator runs the fcc7 gate and closes it, then `ralph run --continue`; route to the 824d live checks, then plan Step 3.

## Operator note (gate-apply-vm112 CLOSED 2026-11-18)
- Operator ran gate fcc7 end to end (apply, gen-inventory + hosts.yml a77f11e, play-youtrack x2, live checks); results under Verification Notes; the task is closed. Step 1 moved to Completed Steps.
- Waived: "just play-runner --check changed=0". The recipe takes no ARGS, and the equivalent ansible-playbook --check reports changed=1 on the GitLab GPG-key get_url from main's code too (existing baseline). Filed as task-1794961839-8d03 (key code-assist:youtrack-server:step-08:runner-check-baseline, P4), blocked by 824d per "Proof first"; it is a prerequisite for Step 8's exactly-the-comment-line --check --diff demo.
- Ready set now: gate-live-wizard-state (task-1794957751-824d) only. Operator reminder: VM 112 exists only in main's state, not main's code; do not run just apply from /home/user/Work/homelab before youtrack-eval merges (it would plan to destroy VM 112). Worktree tofu/ansible runs need main's env and -state (see the gate entry under Verification Notes).

## Operator note (gate-live-wizard-state CLOSED 2026-11-18)
- Operator ran gate 824d (inspect, stamps, logs, D4, D11, guard demo, stop/restart); results under Verification Notes; the task is closed. Step 2 moved to Completed Steps. The wizard was not opened.
- D4 in wizard state: /api/config -> 404 (InstallerServletDispatcher). D11: one configure call accepted, identical conf; the fresh-install wizard ignores disable.configuration.wizard.on.upgrade.
- Filed from the measurements: configure-single-call (task-1794963059-f986, P3, ready) and jvm-option-removal (task-1794963059-59ac, P3, blocked by f986). Both are deploy-independent code rows. For Step 9's runbook-upgrade row: make the newer-pin refusal point at docs/runbooks/youtrack.md#upgrade (the plan's demo expects a runbook pointer; today it names only the -e flag).
- Next: plan Step 3 (⛔ Traefik route on CT 111, split DNS, wizard through the hostname). Its live parts touch CT 111 and are operator-gated.

## Finalizer note (review.passed, configure-single-call 84d9bb6)
- DONE: configure-single-call (task-1794963059-f986) — commit 84d9bb6, review.passed (single docker run configure, D11 switch gone repo-wide apart from the guard's own absence pin, stamp string unchanged, guard 14/14 PASS). Task closed.
- Next ready: jvm-option-removal (task-1794963059-59ac, P3), now unblocked; gate 1286 (Step 3) is blocked by it. Runner-check-baseline (8d03) stays held per "Proof first".

## Finalizer note (review.passed, jvm-option-removal 4db31de)
- DONE: jvm-option-removal (task-1794963059-59ac) — commit 4db31de, review.passed (jvmoptions removed between stop and configure under the same guard; role_shape 15/15, upgrade_guard 17/17; mutant absent->present reds; failed configure leaves no file so it re-runs). Not run live; ansible-lint unavailable (no vault pw). Task closed.
- Next: gate 1286 (Step 3: Traefik route on CT 111, split DNS, wizard through hostname) is unblocked but operator-gated; 8d03 stays held per "Proof first". Advancing so the queue master can route or park.

## Queue master note (queue.advance after jvm-option-removal 4db31de)
- Step 2 is complete; Step 3 is the current step. Its wave is one row, gate-ct111-route-dns-wizard (task-1794963788-1286, P4, blocked only by 59ac, now closed). `ralph tools task ready --all` lists it.
- Published tasks.ready for task-1794963788-1286. Code (docker_host) lands with the row; the live CT 111 route, split DNS and wizard stay operator-gated.
- runner-check-baseline (task-1794961839-8d03, P4) also shows as ready under --all. It is a Step 8 prerequisite and is not the current step's wave, so it is not published here.

## Finalizer note (review.passed, gate-ct111 code half; PARKED)
- DONE (code half): Traefik route + guard, commit e62ba7c, review.passed (youtrack-headers SAMEORIGIN, allowlist on both routers, internal_services += youtrack, public_services untouched; shape test OK; backend url == tofu 192.168.1.112:8080). Task task-1794963788-1286 stays OPEN: its live half is operator-gated.
- Blocked on the operator: play-traefik/docker_host on CT 111 (live route), split DNS (C4a), first-run wizard through the hostname (C5), D4/D7/D8 measurements. Not run by the loop; no live host touched.
- Held per plan "Proof first": runner-check-baseline (task-1794961839-8d03, Step 8 prereq) and Steps 4-9 until Step 3's live check passes.
- Resume: operator runs the 1286 gate and closes it (results under Verification Notes), then `ralph run --continue`; plan Step 4.

## Operator note (2026-11-18T01:14Z, correction to the park above; gate 1286 stays OPEN)
- The park above misquotes Proof first. The plan's wording (implementation/plan.md, Gates, "Proof first"): no role code for Step 3 or later lands until Step 2's container has passed its live check. Step 2's live check is gate 824d, CLOSED by the operator. The hold is met; it never waited on Step 3's live check.
- The same Gates section says the loop parks only when the WHOLE ready set is gated. It is not: Step 4's runbook-identity-breakglass is deploy-independent (this plan's Step 3 entry says it "may be cut while the gate is open"), and runner-check-baseline (task-1794961839-8d03) was held only behind the Step 2 gate.
- The operator runs gate 1286 (task-1794963788-1286) in parallel. It stays OPEN and operator-only: do not run its live half, do not close it, do not re-file it. Its results (C4a, C5, D4/D7/D8) land under Verification Notes when the operator closes it.
- Resume (ralph run --continue with gate 1286 still open) = BUILD, not a park (DEC-002). Cut Step 4's runbook-identity-breakglass as the next row; 8d03 is released and ready. Deploy-independent code/guard/runbook rows of Steps 5-7 may follow under the plan's rule that a gate row does not block the next step's deploy-independent code rows.
- Still held, unchanged: every live half (Step 4 gate-cloudflare-oidc-monitors, Step 5 gate-bootstrap-run and every non-dry-run yt-bootstrap, Steps 6-7 gates), and Step 8's gitlab_runner adoption, whose code lands only with its gate.

## Strategist note (build.start on --continue, 2026-11-18T01:2xZ; Step 4 wave cut)
- Verified nothing moved since the park: HEAD e758ee7, f986/59ac closed, 1286 open and ready under --all, 8d03 ready, no in-progress rows; the only uncommitted change was the operator's note above (committed with this one).
- Filed `runbook-identity-breakglass` (task-1794964713-067b, P3) and `gate-cloudflare-oidc-monitors` (task-1794964713-48d2, P4, blocked by 067b + 1286). Published tasks.ready for 067b. 8d03 follows; 1286 is untouched.


- code-assist:youtrack-server:step-04:runbook-identity-breakglass (`task-1794964713-067b`) — guard scripts/test_youtrack_runbook_shape.py (11 rows, +4). Mutants: drop hosts-entry line -> `FAIL: break-glass has the hosts entry, admin + TOTP and R3.2 (missing: ['hosts entry line'])`; drop TOTP -> same row `missing: ['admin + TOTP']`; Protect-with-Access step reworded -> `FAIL: Identity orders app -> hostname -> Protect with Access ...`; drop R3.2 -> `failing: ['R3.2 fallback referenced']`; drop "exposure" meaning -> `FAIL: troubleshooting explains the Access-guard red (missing: ['says red means exposure'])`. Restored PASS 11/11. `just test`: 63/64 OK; only failure scripts/test_plex_latency_runbook_shape.py (unrelated, file absent in worktree).

## Finalizer note (review.passed, runbook-identity-breakglass)
- DONE: runbook-identity-breakglass (task-1794964713-067b), review.passed: runbook shape 11/11, mutants killed; docs + guard only. Task closed.
- Remaining: runner-check-baseline (8d03) ready; gate 1286 (operator, open); gate-cloudflare-oidc-monitors (48d2) blocked by 1286. Advancing for the queue master.

## Operator note (2026-11-18T01:30Z, DEC-004: C4a dropped, no direct tailnet path)
- Operator decision: tailnet devices get NO direct path to YouTrack. LAN = hosts entry 192.168.1.111 youtrack.yoonnation.com; off-LAN = Cloudflare Access (Step 4). Measurements behind it are in DEC-004.
- Gate 1286 now closes on: route on CT 111 (APPLIED 2026-11-18 by the operator's agent, results recorded at close), C5 wizard from a LAN machine with the hosts entry, D4/D7/D8. C4a is not part of the close. The demo runs from a LAN machine, not "a tailnet laptop".
- Do not add new text that relies on a tailnet path (split DNS, "over the tailnet", tailnet break-glass). Commit 753f6c7 already does: First install names C4a, Break-glass names the tailnet, and scripts/test_youtrack_runbook_shape.py pins both ("C4a" in the First-install order check, "tailnet alternative").
- Next row to cut, ahead of other Step 5+ rows (it mutates the shared design): design-rev-no-tailnet-path. Plan/design: X1, R2.2, C4a row (dropped), C4b, R3.2 and section 4.9 item 7 break-glass (hosts entry only), Step 3 demo wording, section 2 diagram split-DNS edges. Runbook + guard: flip the pins rather than delete them (the guard asserts C4a and a tailnet break-glass are ABSENT, and that the hosts entry is the break-glass path).
- OPEN, operator to answer before Step 6 code: how agents reach /mcp without a tailnet path (R5.4, X3, plan Step 6 "tailnet laptop"): LAN machines only, or off-LAN through a Cloudflare Access service token. Bootstrap (Step 5) runs from a LAN machine with the hosts entry.

## Queue master note (queue.advance after runbook-identity-breakglass 067b)
- Step 4's code row 067b is closed. Its live row 48d2 stays open and blocked by gate 1286 (operator-only).
- Next ready row per the planner's route order: runner-check-baseline (task-1794961839-8d03, P4). Published tasks.ready for it. Visible under `ralph tools task ready --all`.
- Gate 1286 is not touched and not closed.

## Finalizer note (review.passed, runner-check-baseline)
- DONE: runner-check-baseline (task-1794961839-8d03), commit 6288023: play-runner takes *ARGS, GPG key fetch skipped when present; 36/36 tests re-run, `just play-runner --check --diff` renders ARGS passthrough. Live VM 120 --check is operator-only and unverified. Task closed.
- Remaining: gate 1286 (operator, open); gate-cloudflare-oidc-monitors (48d2) blocked by 1286. Unstarted: design-rev-no-tailnet-path (DEC-004, cut first), then deploy-independent rows of Steps 5-7. Advancing for the queue master.

## Queue master note (queue.advance after runner-check-baseline 8d03)
- Ready set was gate 1286 only (operator-only, untouched, still open). 48d2 blocked by 1286.
- Filed the DEC-004 row the operator named as next: design-rev-no-tailnet-path (task-1794965378-01d5, P2, key code-assist:youtrack-server:step-04:design-rev-no-tailnet-path). Scope is the operator note above; no strategy change.
- Published tasks.ready for task-1794965378-01d5. Step 5+ rows wait behind it per the operator note.

## Finalizer note (review.passed, design-rev-no-tailnet-path)
- DONE: design-rev-no-tailnet-path (task-1794965378-01d5), commit 2dfc8ed: DEC-004 applied to design R2.2/C4a/C4b/diagram/4.9, plan Step 3/X1, runbook; guard pins flipped to absent (not deleted); runbook shape 11/11, 3 mutants red. Task closed.
- Remaining: dec004-residual-tailnet-claims (task-1794965518-612f, P3, ready: X2/X3/R5.4/Steps 4-6, design 306/401/604/611/668, summary.md); gate 1286 (operator); 48d2 blocked by 1286. Advancing for the queue master.

## Queue master note (queue.advance after design-rev-no-tailnet-path 01d5)
- Step 4 code row 01d5 is closed. Ready set: dec004-residual-tailnet-claims (task-1794965518-612f, P3). Gate 1286 stays open and operator-only; 48d2 is blocked by 1286.
- Published tasks.ready for task-1794965518-612f. It shows under plain `ralph tools task ready`.

## Finalizer note (review.passed, dec004-residual-tailnet-claims)
- DONE: dec004-residual-tailnet-claims (task-1794965518-612f), commit fb15e13: docs-only rewordings under DEC-004/R2.4; DEC-005 filed (phone-via-Access unmeasured, D6); runbook shape 11 passed, no test lines touched. Task closed.
- Remaining: gate 1286 (operator); 48d2 blocked by 1286. Unstarted: Step 5 REST bootstrap code rows, then deploy-independent rows of Steps 6-7, 9. Advancing for the queue master.

## Operator note (2026-11-18T02:10Z, DEC-006: amends DEC-004/DEC-005)
- C4a (split DNS) stays dropped. The "no tailnet path" part of DEC-004, and DEC-005's LAN-only agents, are now PROVISIONAL: the candidate path is youtrack.taile69cf7.ts.net through a Tailscale container on CT 111 in front of Traefik (details in DEC-006).
- The operator decides at gate 1286's close. During the wizard, D8 now also records whether Hub accepts https://youtrack.taile69cf7.ts.net as an additional service URL.
- Until then: 2dfc8ed and fb15e13 stand; file and build nothing for the ts.net path, and do not re-flip the runbook guard pins. Step 5's deploy-independent rows are unaffected (bootstrap runs from a LAN machine either way).

## Queue master note (queue.advance after dec004-residual-tailnet-claims fb15e13)
- Ready set was gate 1286 only (operator-only, untouched, open). 48d2 blocked by 1286.
- Cut Step 5's deploy-independent wave per plan.md (plan gate rule: a gate row does not block the next step's code rows):
  - bootstrap-yaml task-1794965655-cad3 (ready)
  - bootstrap-script-and-fake-server-tests task-1794965655-dbb5 (ready)
  - token-literal-repo-guard task-1794965655-991e (ready)
  - runbook-bootstrap-section task-1794965655-aa01 (ready)
  - justfile-yt-bootstrap task-1794965655-867e (should be blocked by dbb5; see defect below)
  - gate-bootstrap-run task-1794965655-bcf4 (operator-only; should be blocked by all five code rows + 1286; see defect below)
- DEFECT: the CLI has no task update/delete, and the ralph MCP store does not see CLI-created rows, so 867e and bcf4 were filed with a mangled --blocked-by value (the id was read from the wrong output line). Both are fail-closed: their blocker IDs never resolve, so neither shows in ready. Fix by hand in the task store (point 867e at dbb5; point bcf4 at cad3, dbb5, 867e, 991e, aa01, 1286) or re-file them.
- Published tasks.ready for task-1794965655-cad3 first: the script and its tests read the youtrack_bootstrap block.
- Gate 1286 is not touched and not closed.

## Finalizer note (review.passed: bootstrap-yaml, commit 6bfc7c1)
- DONE: bootstrap-yaml task-1794965655-cad3 closed. Block byte-matches design 5.4 (only <operator-login> -> david, documented); guard 7/7 rc=0; scope 2 files. Pre-existing plex-latency failure accepted.
- Remaining ready: dbb5 (script + fake-server tests), 991e (token-literal guard), aa01 (runbook section). 867e and bcf4 still carry mangled blockers (fail-closed). Gate 1286 untouched. Advancing.

## Finalizer note (review.passed: bootstrap-script-and-fake-server-tests, commit 6bc2d59)
- DONE: dbb5 closed. 14/14 fake-server checks, ruff clean, diff is only the two new files. GET/POST only, humans never created, agent password discarded, agents never in teams, token refused pre-request. Non-blocking: script itself does not refuse a team list naming agents (covered by vars shape guard + mutant). Pre-existing plex-latency runbook failure unchanged.
- Remaining ready: 991e (token-literal guard), aa01 (runbook section). 867e and bcf4 still carry mangled blockers (fail-closed); gates 1286/48d2/bcf4 operator-only. Advancing.

## Finalizer note (review.passed: token-literal-repo-guard, commit c7b74de)
- DONE: 991e closed. scripts/test_youtrack_token_guard.py PASS 3/3, ruff clean; 5 plants red / 3 controls green; allowlist = 2 exact (file,literal) pairs. Non-blocking: guard not yet wired into a just recipe.
- Remaining ready: aa01 (runbook bootstrap section). 867e and bcf4 still carry mangled blockers (fail-closed); gates 1286/48d2/bcf4 operator-only. Advancing.

## Operator note (gate 1286 CLOSED 2026-11-18; DEC-007 adopts the ts.net path)
- Gate 1286 (task-1794963788-1286) is closed by the operator. Results are under Verification Notes: route live on CT 111, C5 done (admin renamed in place + TOTP after the wizard), demo headers and X-Forwarded-Host hold, D4 = 200 public version after setup, D7 = no date, D8 partly (Hub URL list carried to the ts.net gate). Design section 8 D items 4, 7, 8 and research/licensing-free-tier.md are written back. Step 3 is DONE: move it to Completed Steps.
- DEC-007: the operator ADOPTS youtrack.taile69cf7.ts.net as the tailnet path (supersedes DEC-004's no-tailnet-path and DEC-005's LAN-only agents; split DNS stays dropped). Cut design-rev-tsnet-path first (deploy-independent; it re-flips the runbook pins DEC-004 flipped), then the operator gate gate-tsnet-node (code lands with the gate). Details and acceptance in DEC-007.
- Gate 48d2 (Step 4: Cloudflare Access, OIDC, monitors) is now unblocked on the 1286 side; it is operator-only and gains the C2 second redirect URL for the ts.net name.

## Finalizer note (review.passed: runbook-bootstrap-section, commit 44b9777)
- DONE: aa01 closed. Runbook shape 12/12, bootstrap tests green; runbook claims (hidden prompt, CHANGEME refusal, exit 0/2, 0-write 2nd run, backup `0 0 2 * * ?` keep 7 TAR_GZ) verified against script+vars. All four Step 5 code rows (cad3, dbb5, 991e, aa01) are closed.
- Remaining: 867e (justfile-yt-bootstrap) still carries a mangled blocker (fail-closed, invisible to ready) and must be re-pointed or re-filed; bcf4 and 48d2 are operator-only gates. DEC-007 design-rev-tsnet-path is not yet cut (deploy-independent, cut it first). Advancing to the queue master.

## Queue master note (queue.advance aa01 closed; DEC-007 row cut)
- Step 5 code rows cad3, dbb5, 991e, aa01 are closed. The wave's open row is 867e (justfile-yt-bootstrap). Its blocker was the mangled value "Priority: 3", so it was invisible to ready. Repointed it at dbb5 by editing the task store (backup in /var/tmp), with the same fix for bcf4 (cad3, dbb5, 867e, 991e, aa01, 1286). Both are now listed correctly.
- Cut DEC-007 row 1: task-1794967208-68ab (design-rev-tsnet-path, P2, deploy-independent). Filed row 2 as task-1794967208-1484 (gate-tsnet-node, P4), blocked by 68ab; it is operator-only and the loop never runs it.
- Ready now: 867e (published first, since it is the current wave's row), then 68ab. Gate 48d2 is ready under --all but operator-only. Gate bcf4 is blocked by 867e. Step 5 stays current until 867e closes.

## Finalizer note (review.passed: justfile-yt-bootstrap, commit 9ba55cb)
- DONE: 867e closed. Test-only diff (+1 test registered in TESTS), nothing weakened; 21/21 green; recipe header, venv-sync dep and {{ ARGS }} forward verified against justfile:57-58; 3 builder mutants each red 1/21. All five Step 5 code rows are closed.
- Remaining: 68ab (design-rev-tsnet-path, P2, deploy-independent, ready) is the next code row. Gates bcf4 (Step 5 bootstrap run), 48d2 (Step 4) and 1484 (tsnet node, blocked by 68ab) are operator-only. Advancing.

## Queue master note (queue.advance after justfile-yt-bootstrap 9ba55cb)
- Step 5 code wave closed: cad3, dbb5, 991e, aa01, 867e. Gate bcf4 (Step 5 bootstrap run) stays open and operator-only, so Step 5 stays current until it closes (same as Step 4 with 48d2 open).
- No new Step 6 rows cut here: plan.md's Step 6 wave is gated and its code rows are not yet written into the store; cutting them is the strategist's job, not bookkeeping.
- `ralph tools task ready --all` lists 68ab, 48d2 and bcf4. Published tasks.ready for 68ab (task-1794967208-68ab), the only open row that is not operator-gated. 1484 stays blocked by 68ab; 48d2 and bcf4 are operator gates the loop does not run.

## Finalizer note (review.passed: design-rev-tsnet-path, commit 70b225c)
- DONE: 68ab closed. Guard re-flipped not deleted (C4a split-DNS absent kept, C4c ts.net present added); runbook shape 12/12 re-run by critic; design/plan/runbook consistent. Minor scope creep: commit also carries "Measured 2026-11-18" annotations on design open questions 4/7/8 (docs-only, factual). Unrelated plex-latency failure is pre-existing.
- Ready set is only operator gates: 48d2 (Step 4), bcf4 (Step 5 bootstrap run), 1484 (tsnet node, DEC-007 row 2). Not parking: plan Steps 6, 7, 9 still hold unstarted deploy-independent code rows (runbook Agent access + token-literal pins, GitLab/Token rotation sections, Step 9 runbook completion and Add-the-second-person guard). Advancing so the queue master cuts that wave.

## Queue master note (queue.advance after 68ab closed; Steps 6, 7, 9 waves cut)
- Ready set was only operator gates (48d2 Step 4, bcf4 Step 5, 1484 tsnet node). Step 5 code wave is closed; Steps 4 and 5 stay current until their gates close.
- Cut the deploy-independent rows of Steps 6, 7 and 9 from plan.md (all P3, ready):
  - runbook-agent-access task-1794967630-95de (Step 6)
  - perm-token-repo-guard task-1794967630-b7e7 (Step 6)
  - runbook-gitlab-rotation task-1794967630-c5f1 (Step 7)
  - runbook-upgrade-restore-firewall-rollback task-1794967630-3c93 (Step 9)
  - runbook-add-second-person task-1794967630-60de (Step 9)
  - runbook-go-live-checklist-and-gate-flip task-1794967635-008b (Step 9, blocked by 3c93 and 60de)
- Operator gates filed as blocked rows (the loop never runs them):
  - gate-mint-agent-token-mcp-demo task-1794967635-10bb (Step 6; blocked by 95de, b7e7, bcf4)
  - gate-vcs-integration-service-auth task-1794967635-8f94 (Step 7; blocked by c5f1, 48d2, bcf4)
  - gate-measure-d5-d13-d14 task-1794967635-aa0d (Step 9; blocked by 48d2, bcf4, 1484)
  - gate-exit-review-table task-1794967637-49ab (Step 9; blocked by aa0d, 10bb, 8f94, 008b)
- Not cut: the Step 8 gate (gate-runner-adopts-vm-harden). It is a single gate row with its code landing with the gate, so it is not deploy-independent. It still needs filing before the exit-review gate can be meaningful.
- All blocker IDs were checked against `ralph tools task list --all`; each resolves.
- Published tasks.ready for task-1794967630-95de first (Step 6 is the first wave listed in plan.md). Current Step remains Step 4 / Step 5 until their gates close.

## Operator note (2026-11-18, after the 1286 close: two rows to file)
- File youtrack-web-forwarded-port (docker_host code, lands with the first docker_host gate, 48d2 or gate-tsnet-node, never alone): youtrack-headers customRequestHeaders gains X-Forwarded-Port "443"; test_traefik_config_shape pins it beside X-Forwarded-Proto https; mutant (drop it) reds. Live demo: http://youtrack.yoonnation.com/hub via .111:80 -> 302 https://youtrack.yoonnation.com/hub/ (no :80). Evidence under 1286's Verification Notes.
- File traefik-no-forwarded-trust-guard (deploy-independent guard only, no config change): test_traefik_config_shape asserts traefik.yml.j2 sets no forwardedHeaders trustedIPs/insecure on any entrypoint, because YouTrack trusts X-Forwarded-Host (measured). Mutant: add forwardedHeaders.insecure true on web -> red.
- Gate-tsnet-node's Hub step is measurable from CT 111 before the ts.net node exists: the oauth2/auth probe with Host and redirect_uri on youtrack.taile69cf7.ts.net flips from /hub/auth/oauth/error to /hub/auth/login once Hub lists the URL.

## Finalizer note (review.passed: runbook-agent-access, commit ef8817b)
- DONE: 95de (Step 6 runbook-agent-access) closed. Critic re-ran shape guard 13/13 green; diff limited to runbook + shape guard; config form, register-by-name, revoke-before-mint all pinned; no weakened assertions.
- Remaining ready code rows: b7e7 (perm-token-repo-guard), c5f1 (gitlab rotation), 3c93 (upgrade/restore/firewall), 60de (add second person). Then 008b unblocks after 3c93+60de. Gates 48d2, bcf4, 1484 stay operator-only. Advancing.

## Queue master note (queue.advance after 95de closed)
- Step 6 code row runbook-agent-access (95de) is closed. Step 6 stays current: its gate mint-agent-token-mcp-demo (10bb) is still open and operator-only.
- Step 6's remaining code row is perm-token-repo-guard (b7e7), ready and listed by `ralph tools task ready --all`. Published tasks.ready for task-1794967630-b7e7 first.
- Still ready after it: c5f1 (Step 7 gitlab rotation), 3c93 (Step 9 upgrade/restore/firewall), 60de (Step 9 add second person). 008b unblocks after 3c93 and 60de. Gates 48d2, bcf4 and 1484 stay operator-only.

## Finalizer note (review.passed: perm-token-repo-guard)
- DONE: b7e7 (Step 6 perm-token-repo-guard) closed. Critic independently re-ran: token_guard PASS 3/3; planted a perm-colon test literal in an untracked docs file reds it (not spelled out here: this file is scanned too), removal restores PASS 3/3; runbook_shape 13/13; tree clean.
- Wording divergence (accepted): plan says runbook_shape pins it, but the separate Step-5 token guard script covers the substance (repo-wide scan, mutation proof).
- Remaining ready code rows: c5f1 (gitlab rotation), 3c93 (upgrade/restore/firewall), 60de (add second person); 008b unblocks after 3c93+60de. Gates 48d2, bcf4, 1484 stay operator-only. Advancing.

## Queue master note (queue.advance after perm-token-repo-guard b7e7 closed)
- Step 6 code wave closed: 95de and b7e7 both closed. Step 6 stays current: its gate mint-agent-token-mcp-demo (10bb) is still open, blocked by bcf4, and operator-only.
- Ready code rows, per `ralph tools task ready --all`: c5f1 (Step 7 runbook-gitlab-rotation), 3c93 (Step 9 runbook-upgrade-restore-firewall-rollback), 60de (Step 9 runbook-add-second-person). 008b stays blocked until 3c93 and 60de close.
- Published tasks.ready for task-1794967630-c5f1 first, since Step 7 precedes Step 9 in plan.md. 3c93 and 60de follow.

## Finalizer note (review.passed: runbook-gitlab-rotation, commit b7c6cac)
- DONE: c5f1 (Step 7 runbook-gitlab-rotation) closed. Critic re-ran guard 14/14 PASS; diff docs+guard only; both rotations, Import commits, 40-failure note, measured-path-stays-assumption and persistence pinned; ordering pins on both rotations; no assertions weakened.
- Remaining ready code rows: 3c93 (upgrade/restore/firewall rollback), 60de (add second person); 008b unblocks after both. Gates 48d2, bcf4, 1484 stay operator-only (8f94 now waits only on 48d2 and bcf4). Advancing.

## Queue master note (queue.advance after c5f1 closed, b7c6cac)
- Step 7 code row runbook-gitlab-rotation (c5f1) is closed. Step 7 stays current: gate 8f94 (VCS integration, Service Auth) is operator-only and still open.
- Filed the two rows from the operator note after the 1286 close: traefik-no-forwarded-trust-guard task-1794968038-7efe (P3, ready, deploy-independent) and youtrack-web-forwarded-port task-1794968040-7ee7 (P3, blocked by 48d2 and 1484; docker_host code lands with a gate, never alone).
- Ready code rows: 3c93 (Step 9 upgrade/restore/firewall), 60de (Step 9 add second person), 7efe (traefik guard). 008b waits on 3c93 and 60de.
- Published tasks.ready for task-1794967630-3c93 first (Step 9 order in plan.md).

## Finalizer note (review.passed: runbook-upgrade-restore-firewall-rollback, commit a4ab9f5)
- DONE: 3c93 (Step 9 upgrade/restore/firewall-rollback) closed. Critic re-ran shape guard 15/15; diff docs plus guard only; claims checked against upgrade_guard.py, yt-bootstrap --dry-run and the tofu stage var; mutants red.
- Remaining ready code rows: 60de (add second person), 7efe (traefik no-forwarded-trust guard); 008b unblocks after 60de. Gates 48d2, bcf4, 1484 stay operator-only. Advancing.

## Queue master note (queue.advance after 3c93 closed, a4ab9f5)
- Step 9 code row runbook-upgrade-restore-firewall-rollback (3c93) is closed. Step 9 stays current: 008b (go-live checklist) waits on 60de, and the Step 9 gates (aa0d, 49ab) are operator-only.
- Ready rows per `ralph tools task ready --all`: 60de (Step 9 runbook-add-second-person, in the current step) and 7efe (Step 3 traefik-no-forwarded-trust-guard, deploy-independent guard from the operator note).
- Published tasks.ready for task-1794967630-60de first (Step 9 wave). 7efe follows; 008b unblocks after 60de.

## Finalizer note (review.passed: runbook-add-second-person, commit 5574a78)
- DONE: 60de (Step 9 runbook-add-second-person) closed. Critic re-ran shape guard 16/16; diff matches Step 9 acceptance (6 steps, D15/DEC-007 grant, not-a-go-live, never run); heading and D15 mutants red, restored, tree clean.
- Remaining ready code rows: 008b (go-live checklist, now unblocked), 7efe (traefik no-forwarded-trust guard). Gates 48d2, bcf4, 1484 stay operator-only. Advancing.

## Queue master note (queue.advance after 60de closed, 5574a78)
- Step 9 code row runbook-add-second-person (60de) is closed. Step 9 stays current: its gates (measure-d5-d13-d14 aa0d, exit-review-table 49ab) are operator-only and still open.
- Ready rows per `ralph tools task ready --all`: 008b (Step 9 runbook-go-live-checklist-and-gate-flip, now unblocked, in the current step) and 7efe (Step 3 traefik-no-forwarded-trust-guard, deploy-independent guard). Gates 48d2, bcf4, 1484 stay operator-only.
- Published tasks.ready for task-1794967635-008b first (Step 9 wave, plan.md order). 7efe follows.

## Finalizer note (review.passed: runbook-go-live-checklist-and-gate-flip, commit 14cfa95)
- DONE: 008b (Step 9 go-live checklist and gate flip) closed. Critic re-ran shape guard 17/17; X1-X7 match design 2.10; deferred-backup accepted-risk line present; play-youtrack gate flipped in runbook and plan; diff docs plus guard only, no assertions weakened.
- Remaining ready code row: 7efe (traefik no-forwarded-trust guard). Gates 48d2, bcf4, 1484 stay operator-only; aa0d, 49ab, 10bb, 8f94, 7ee7 stay blocked behind them. Advancing.

## Queue master note (queue.advance after 008b closed, 14cfa95)
- Step 9 code wave closed: 3c93, 60de and 008b are all closed. Step 9 stays current: its gates measure-d5-d13-d14 (aa0d) and exit-review-table (49ab) are operator-only and still open.
- Only ready code row left: 7efe (traefik-no-forwarded-trust-guard, Step 3, P3, deploy-independent guard). Confirmed listed by `ralph tools task ready --all`.
- Published tasks.ready for task-1794968038-7efe. Gates 48d2, bcf4, 1484, 10bb, 8f94, aa0d, 49ab and 7ee7 (blocked behind 48d2 and 1484) stay operator-only and not routed.

## Finalizer note (review.passed: traefik-no-forwarded-trust-guard, commit 28d823d)
- DONE: 7efe (Step 3 traefik-no-forwarded-trust-guard) closed. Critic: diff test-only (+24), no assertions weakened; suite rc=0, 0 FAIL; forwardedHeaders.insecure-on-web mutant reds, template restored byte-clean; comment-stripped block and names>=3 anti-vacuity.
- No code rows left. Remaining open: operator gates 48d2, bcf4, 1484 (ready, operator-only); 10bb, 8f94, aa0d, 49ab, 7ee7 blocked behind them. Advancing so the queue master confirms queue.empty.

## Queue master note (queue.advance after 7efe closed, aed9585)
- Step 3 traefik-no-forwarded-trust-guard (7efe) is closed. No code rows are left in plan.md's current or later steps.
- Ready set per `ralph tools task ready --all` is only operator gates: 48d2 (Step 4), bcf4 (Step 5 bootstrap run), 1484 (Step 3 tsnet node). Nothing deploy-independent is ready.
- Open and blocked: 7ee7 (youtrack-web-forwarded-port, blocked by 48d2 and 1484); 10bb (blocked by bcf4); 8f94 (blocked by 48d2 and bcf4); aa0d (blocked by 48d2, bcf4 and 1484); 49ab (blocked by aa0d, 10bb and 8f94).
- Not filed: the Step 8 gate (VM 120 adopts vm_harden). Plan.md lists it as a single gated step and the queue master never invents tasks, so cutting it is the strategist's call. Exit review 49ab does not depend on it.
- Publishing queue.empty so the finalizer can decide between advance, park and finish. Current Step header above is stale (it still reads Step 4).

## Finalizer note (queue.empty, PARKED)
- PARKED: every open row is operator-gated. Ready: 48d2 (Step 4 Cloudflare Access/OIDC/monitors), bcf4 (Step 5 bootstrap run), 1484 (Step 3 tsnet node). Blocked behind them: 7ee7, 10bb, 8f94, aa0d, 49ab. No deploy-independent code row remains; plan steps are not all done, so no LOOP_COMPLETE.
- Step 8 gate (VM 120 adopts vm_harden) is still unfiled; a strategist call, and 49ab does not depend on it.
- Resume: operator runs a gate (48d2/bcf4/1484), closes it, then `ralph run --continue`; use `ralph tools task ready --all` (loop-scoped ready hides older rows).

## Operator note (2026-11-18, Hub step of the ts.net path DONE ahead of gate-tsnet-node)
- **D8 complete.** YouTrack service 8810cfc9-b8bb-4987-9afb-ab6c0d0b5246 (Hub REST, read with a temporary admin token, since deleted): homeUrl https://youtrack.yoonnation.com; baseUrls [http://127.0.0.1:8080, https://youtrack.yoonnation.com]; redirectUris = relative ./admin/hub, ./oauth, ./oauth?v2 plus absolute variants for 127.0.0.1:8080, localhost:8080, the container id 67383313a692:8080, https://youtrack (bare), https://youtrack.yoonnation.com, and http://youtrack.yoonnation.com/oauth (plain http). So the wizard registered the base URL plus loopback/container-id/bare-host variants. The 2026.2 admin UI shows these lists read-only; the Hub REST API edits them.
- **Hub change made (operator-directed):** POST /hub/api/rest/services/8810cfc9...?fields=baseUrls with baseUrls += https://youtrack.taile69cf7.ts.net. Before/after diff: only baseUrls changed. Probe from CT 111 (Host + redirect_uri on each name, paths /oauth, /oauth?v2, /admin/hub): all six -> 303 /hub/auth/login (before: ts.net -> /hub/auth/oauth/error).
- gate-tsnet-node therefore needs NO Hub step; its browser demo (off-LAN tailnet login on https://youtrack.taile69cf7.ts.net) is the end-to-end proof. Rollback: the same POST with the two original baseUrls.

## Operator note (2026-11-18, DEC-008: one operator account)
- The wizard admin was renamed to david (not an obscure login) and keeps password + TOTP. The operator chose ONE account: david is the daily login (Cloudflare OIDC from Step 4) and the break-glass admin. No separate human account is created in C6. File the deploy-independent docs row dec008-single-account (scope in DEC-008) on the next resume.

## Operator note (2026-11-18, DEC-009: svc:youtrack is a Tailscale Service)
- youtrack.taile69cf7.ts.net is the operator-created Tailscale Service svc:youtrack (VIP 100.85.72.118, no host yet). Gate 1484 (task-1794967208-1484) builds a tagged, generically named Tailscale container on CT 111 that HOSTS the Service (tailscale serve --service=svc:youtrack --https=443 to Traefik's web entrypoint), not a device named youtrack. Details in DEC-009. The Hub step is already done.

## Operator note (2026-11-18, before ralph run --continue)
- Gate 1484 (ts.net / svc:youtrack) is DEFERRED by the operator: tailnet policy (tag:ct111, Service auto-approval, grant) and the tagged auth key are not done. It stays open; do not park on it and do not write its code yet.
- 7ee7 (youtrack-web-forwarded-port): its code is ALREADY COMMITTED by another session in 6ef99ea (X-Forwarded-Port "443" + guard). Verify that commit against 7ee7's acceptance; do not re-implement. Its live demo still lands with the next docker_host gate (48d2 or 1484).
- Gate bcf4 is open only for X5 (first 02:00 archive); the operator's agent checks it tomorrow and closes it.
- Deploy-independent work for this resume: dec008-single-account (docs row, scope in DEC-008; operator login is yoonda), and the Step 8 gate is still unfiled (strategist's call). Then park if only operator gates remain.

## Strategist note (2026-11-18, operator's `--continue`, loop primary-20261118-041750)
- Closed 7ee7 against 6ef99ea (verified: guard 60/60; drop-mutant FAIL `youtrack route shape (failures=['youtrack-headers'])`, 1/60; restored clean). Not re-implemented, per the operator note.
- Filed `dec008-single-account` (task-1794975677-a713, P3, key code-assist:youtrack-server:step-04:dec008-single-account) and routed it (tasks.ready).
- Filed the Step 8 gate `gate-runner-adopts-vm-harden` (task-1794975677-c3f3, P4, key code-assist:youtrack-server:step-08:gate-runner-adopts-vm-harden); prerequisite 8d03 done, so its --check --diff baseline is the one comment line. 49ab still does not depend on it.
- Gate 1484 untouched (operator-deferred). Nothing else is deploy-independent: after a713, park.

## dec008-single-account (task a713), 2026-11-18
Guard flipped first (red 3 tests), runbook/design/plan/summary reworded, guard 17/17. Seats 3->2 (4->3). Mutants (snapshot/restore via /bin/cp -f from mktemp -d):
- M1 restore "non-default admin login made in C5" in Break-glass: FAIL break-glass (missing admin + TOTP, non-default spelling gone)
- M2 drop yoonda from the C5 item: FAIL first install (missing 'C5 item names yoonda and the Access email')
- M3 reinsert "random discarded password" in Identity C6 item: FAIL first install (missing 'Identity C6 item has no discarded password')
- M4 second-person step 3 away from "random discarded password": FAIL Add the second person (step order arm)
just test: 66/67; the one fail is scripts/test_plex_latency_runbook_shape.py (logs/plex-latency.jsonl is gitignored and absent in this worktree; unrelated).

## Finalizer note (2026-11-18): a713 closed
- dec008-single-account reviewed and passed; task a713 closed. Remaining open rows are all operator gates: 48d2 (Cloudflare Access/OIDC), bcf4 (X5 first 02:00 archive), 1484 (tsnet, operator-deferred), c3f3 (Step 8 VM 120 vm_harden adoption). Nothing deploy-independent is ready.
- Resume: `ralph run --continue` after the operator closes or green-lights a gate.

## Operator note (2026-11-18T04:50Z, before ralph run --continue; DEC-010)
- **Step 8 APPROVED (c3f3).** Build Step 8's code half now as a normal row (strategist: file it, e.g. slug `runner-adopts-vm-harden-code`, P2, and route it; scope in DEC-010 and plan Step 8). Offline only: guards first, the two mutants red, `just test` green. Do NOT run any play against VM 120, `--check` included. Gate c3f3 stays OPEN for the operator-run demo (`--check --diff` one comment line, `play-runner` twice to changed=0, password SSH refused); the operator closes it.
- **bcf4 CLOSED, X5 split out.** The bootstrap half is done (Verification Notes, bcf4 entry). X5 (the first 02:00 archive) is now gate `task-1794977032-63a1`, read-only, closed by the operator or the operator's agent. VM 112 is America/New_York but the container is UTC, so the first archive lands at 07:00Z or at 02:00Z on 11-19. 10bb is now ready (operator-only); 8f94 and aa0d still wait on 48d2 (and aa0d on 1484).
- **48d2 progress: C1 done** (operator). Measured 04:45Z through the Cloudflare edge (`curl --resolve` to 104.21.20.47 and 172.67.191.88, bypassing this box's LAN hosts entry): `/` and `/api/config?fields=version` both answer 302 to `mute-sun-0c20.cloudflareaccess.com/cdn-cgi/access/login/youtrack.yoonnation.com`, `server: cloudflare`, `www-authenticate: Cloudflare-Access`. Protect with Access is proved only by the fail-closed drill.
- **48d2 CLOSED and split (DEC-011): OIDC login deferred.** `task-1794978139-b44a` (gate-hub-hardening-monitors-drills: Hub hardening, C10, drills, D6/D12) is live. `task-1794978139-c59d` (gate-oidc-deferred, P5: C2, the OIDC module, D2) is DEFERRED; do not park on it or route it. It also carries a known doc defect: the runbook/plan/design C2 order is wrong. Do not cut that docs row this resume. Step 7's gate 8f94 is now ready (operator-only). Both new gates are operator-only; the loop does not route them.
- Unchanged: 1484 stays DEFERRED (no code). After the Step 8 code row closes, park if only operator gates remain.

## Operator note (2026-11-18T13:15Z; DEC-012: phone app via ts.net, 1484 un-deferred)
- **D6 measured: the phone app cannot pass Cloudflare Access.** Evidence under Verification Notes, b44a entry. b44a stays OPEN for Hub hardening, C10, the drills and D12; its D6 item is done.
- **Gate 1484 (task-1794967208-1484) is UN-DEFERRED (DEC-012).** The ts.net node is now the phone app's only path. The operator does the tailnet policy (tag:ct111 tagOwners, svc:youtrack approval or autoApprovers, the D15 grant on tcp:443) and puts the tagged auth key in the vault. The loop does not cut 1484's code row until the operator reports those done. Its demo gains a phone check: the app pointed at https://youtrack.taile69cf7.ts.net logs in ("Log in with Browser", yoonda password + TOTP while OIDC is deferred). Remember that 1484's description predates DEC-009 (it says hostname youtrack; the shape is a tagged device hosting svc:youtrack).
- Docs re-pointed by the operator's agent in the same change: design R2.2, X2, the §3.1 diagram, §4.9 item 6, §7 Identity, §8 D6 and the decision log; plan Step 3 C4c and Step 4 demo; runbook C4c step 9, "Add the second person" steps 2 and 5, and the X2 checklist line; research exposure-auth-mail §1.5. No guard pin changed (the runbook guard's "phone app" anchor and "if they join the tailnet" condition are kept).

## Operator note (2026-11-18T17:23Z; gate 1484 prerequisites DONE)
- **The operator reports the tailnet steps done.** The policy is not readable from a node, so it rests on that report. Minimum: `tagOwners` defines `tag:ct111`. `autoApprovers.services` for `svc:youtrack` and the explicit grant `autogroup:member` -> `svc:youtrack` `tcp:443` are optional. Without autoApprovers, approve the host by hand (Services, svc:youtrack, Service hosts, Approve). If the VIP does not answer once the host is approved, add the grant first: whether the default `*` covers a Service VIP is unverified.
- **Auth key verified in the vault:** `vault_tailscale_ct111_authkey` in ansible/group_vars/all/vault.yml. The value has the tskey-auth- shape (it was not printed). The other 7 vault keys are unchanged against HEAD. Key: one-off, not ephemeral, tagged `tag:ct111`, about 30-day expiry. It only has to be valid at the first join.
- **Strategist: cut 1484's code half now as a normal row** (DEC-010 pattern; for example slug `tsnet-svc-youtrack-code`). Offline only: guards first, mutants red, `just test` green. NO play. Gate 1484 stays OPEN for the operator-run demo. Shape per DEC-009, which supersedes the "hostname youtrack" in 1484's description:
  - A generic TAGGED device in the docker_host compose. Use the `tailscale/tailscale` image pinned by digest at v1.96 or later: older images do not keep the Service advertisement across a restart.
  - `TS_AUTHKEY` rendered from `vault_tailscale_ct111_authkey` into the sibling .env, never a literal.
  - `TS_STATE_DIR` on a persistent volume, `TS_USERSPACE=true`, `TS_AUTH_ONCE=true`.
  - It hosts `svc:youtrack` on HTTPS 443, proxying to Traefik's web entrypoint. Use either `TS_SERVE_CONFIG` (a directory mount; the JSON `Services` map, with the Service FQDN written in full because `${TS_CERT_DOMAIN}` is the node's name) or `tailscale serve --service=svc:youtrack --https=443`.
  - The Traefik youtrack router's rule gains `Host(youtrack.taile69cf7.ts.net)`. youtrack-headers and internal-allowlist stay.
  - 7ee7's X-Forwarded-Port fix (already committed) ships with this play.
- **Gate 1484 demo (operator):** `ansible-playbook site.yml --limit docker_host` from ansible/ (the 1286 route precedent; there is no docker_host recipe), then the host shows on the Services page. From a tailnet device, `curl -sI https://youtrack.taile69cf7.ts.net/` shows SAMEORIGIN and HSTS. The phone app pointed at that URL logs in ("Log in with Browser", yoonda + TOTP; DEC-012). Measure Host preservation (DEC-007 a/b), D8 (the Hub URL list) and D15 (the grant actually in force).


## Strategist resume note (2026-11-18 ~17:30Z; loop primary-20261118-172401, build.start on the operator's --continue)
- Verified first: HEAD c503c14, worktree clean (only the untracked ansible/.ansible/), HEAD..main empty, the only pending event is this build.start; `ralph tools task ready --all` listed gates only (1484, 10bb, 8f94, c3f3, 63a1, b44a, c59d), no code row.
- Cut `tsnet-svc-youtrack-code` (task-1795023106-d068, P2, key code-assist:youtrack-server:step-03:tsnet-svc-youtrack-code) and routed it (tasks.ready). Cut `tsnet-svc-youtrack-docs` (task-1795023140-fe91, P3, key ...:tsnet-svc-youtrack-docs, blocked by d068).
- Measured for the row: `skopeo` says tailscale/tailscale's newest tag is v1.104.7 (2026-11-12) and `stable` = `latest` = index digest sha256:72c1e19e0aedca96b8533bbb0b4368564410ff20b17e53b804eb6c1f04a31be4. `test_no_floating_service_image_tags` would read that digest as the tag, so the row extends the guard (digest split off, 64 hex) instead of dropping the digest. The Tailscale KB (fetched 2026-11-18) gives no `Services` example for `TS_SERVE_CONFIG`; the JSON shape follows ipn/serve.go. Host preservation and the `*`-grant question stay gate measurements; both fallbacks are named in plan.md and DEC-013.
- Gate 1484 untouched (its description still predates DEC-009; the docs row fixes the runbook and design wording, not the task text). After d068 and the docs row close, only operator gates remain: park.

## Builder note: tsnet-svc-youtrack-code (2026-11-18)
- Guards first (4 red: route shape, image pin, service block, serve config), then code; `test_traefik_config_shape.py` 63/63; `just test` green except the known absent logs/plex-latency.jsonl; ansible-lint --offline --profile production exit 0 inside just test. No play run; gate 1484 untouched.
- Mutants (each reverted via /bin/cp -f): M1 drop TS_USERSPACE -> FAIL tailscale service block (flags=False); M2 literal tskey in compose -> FAIL no plaintext secret literals + FAIL service block (authkey=False); M3 drop ts.net Host on `youtrack` -> FAIL youtrack route shape AND FAIL web-twin guard; M4 Proxy traefik:443 -> FAIL serve config shape (Handlers); M5 v1.95.0 same digest -> FAIL image digest-pinned and >= v1.96 (floating-tag guard stays OK); M6 drop /config mount -> FAIL service block (serve_config=False).

## Finalizer: tsnet-svc-youtrack-code CLOSED (2026-11-18)
- review.passed on 81f798f: just test 66/67 (only the known absent plex-latency log), shape 63/63, ansible-lint production clean, M1 re-mutant red and restored, no play run. Task task-1795023106-d068 closed. Gate 1484 stays OPEN for the operator-run demo.
- Next: `tsnet-svc-youtrack-docs` (task-1795023140-fe91, P3) is ready; advancing. After it closes only operator gates remain: park.

## tsnet-svc-youtrack-docs (builder, 2026-11-18)
- Guard first: test_first_install_identity_route gained svc:youtrack-present and "joins the tailnet as `youtrack`"-absent arms; red before docs edit, green after.
- M1 (restore old phrase): FAIL: first install carries route ... (missing: ['C4c no longer says the container joins as `youtrack`']); FAIL: 1/17 checks failed
- M2 (svc:youtrack -> svc:yt): FAIL: first install carries route ... (missing: ['C4c hosts the Tailscale Service svc:youtrack (DEC-009)']); FAIL: 1/17 checks failed
- just test: 66/67; only failing step is scripts/test_plex_latency_runbook_shape.py (needs gitignored logs/plex-latency.jsonl, absent in this worktree; unrelated to this change).
- Commit docs(youtrack): C4c is a tagged device hosting svc:youtrack (DEC-009).

## Finalizer: tsnet-svc-youtrack-docs CLOSED (2026-11-18)
- review.passed on 7f591c1: runbook guard 17/17; critic re-ran M1 and M2, each red 1/17 on the new arms; docs match the role (svc:youtrack serve config, traefik:80 proxy, vault_tailscale_ct111_authkey); diff scoped to 4 docs/guard files. Task task-1795023140-fe91 closed.
- **Parked.** Ready set is operator gates only: 1484 (run `ansible-playbook site.yml --limit docker_host` from ansible/, then the demo in the 17:23Z operator note), 10bb, 8f94, c3f3, 63a1, b44a, c59d (deferred), aa0d, 49ab. Resume with `ralph run --continue` after the operator reports a gate result.

## Operator note (2026-11-18T19:03Z; the tailnet was renamed to comet-wrasse.ts.net, and gate 1484's live half is done except the phone)
- The operator renamed the tailnet's DNS name from taile69cf7.ts.net to comet-wrasse.ts.net. Read every earlier `taile69cf7` in this file, decisions.md and the task descriptions (1484, c59d) as `comet-wrasse`. The repo is re-pointed in 45e6f70: one variable, the runbook guard re-pinned, and an absence arm for the old name.
- Gate 1484 evidence is under Verification Notes. It includes four Tailscale Services facts, now measured: host approval, the explicit grant, the port definition matching the serve config, and HTTPS certificates. Fixes landed with the gate: 0a42c79 (forceSTSHeader) and 45e6f70 (the rename). The only open item is the phone demo.
- c59d (OIDC, deferred) must use https://youtrack.comet-wrasse.ts.net as its second redirect URL.
- **Subdomain rename youtrack → track: DEFERRED (DEC-014).** Revisit after validation, and do not route it. If it is taken up after Step 7 or c59d, its scope includes GitLab's webhook and link pattern and the OIDC redirect URIs (DEC-014 has the full list).
- **Gate 1484 CLOSED** (operator, after the phone app logged in on the ts.net URL). That unblocks aa0d's 1484 dependency; aa0d stays operator-only. The operator revokes the temporary Hub admin token used for the baseUrls change.

## Operator note (2026-11-19T03:00Z; gate 63a1 closed)
- **Gate 63a1 (X5) CLOSED** by the operator's agent on a read-only check; evidence under Verification Notes. The first archive landed at 02:00Z, so the backup schedule follows the container's UTC clock, not the VM's New York clock. Exit review 49ab reads X5 from that entry.
- Suggested next order (agent's, not yet the operator's): b44a (Hub hardening, C10 monitors, drills, D12), then 10bb (agent token + MCP), 8f94 (GitLab), aa0d (D5/D13/D14), c3f3 (VM 120 vm_harden), then the 49ab exit review. Merge to main waits until these are done (operator, 2026-11-19).

## Operator note (2026-11-20; gate 10bb closed)
- **Gate 10bb (X3) CLOSED** after the operator deleted LUMO-8 by hand; evidence under Verification Notes. The operator took 10bb ahead of b44a. Decisions: DEC-015 (LUMO only), DEC-016 (bootstrap token needs YouTrack Administration; `agent` recreated), DEC-017 (agent token carries both scopes; `agents` never requires 2FA).
- Left behind: two YouTrack users that neither REST nor the UI can delete, `zz-dead-agent-1` (2-2) and `zz-dead-agent-2` (2-3), with no groups and no activity. The operator revokes the temporary "admin" token; its file is already deleted.
- For b44a: the `humans` group has no "2FA Required" either (`requireTwoFactorAuthentication: false`). The operator's TOTP is enrolled, but nothing enforces it for a second human.
- Remaining gates: b44a, 8f94, aa0d, c3f3, then the 49ab exit review; c59d deferred. Merge to main waits until these are done.

## Operator note (2026-12-08; MERGED to main ahead of the remaining gates)
- **Supersedes "merge waits" above.** After three weeks of daily use, the operator merged before the remaining gates. main kept moving (9f991ed, lumologic protected runner), so until the merge an apply from main would have planned to destroy VM 112 and a CT 111 play would have stripped the youtrack route and Tailscale node.
- Merge commit 89107ea (main into youtrack-eval), then 952ffa7 (drops the trailing blank line 9f991ed left in group_vars/gitlab_runner/vars.yml, which failed ansible-lint), then main fast-forwarded. vault.yml was resolved on decrypted copies: this branch added `vault_tailscale_ct111_authkey`, main changed `vault_gitlab_runner_tokens` (adds `lumologic-protected-build`), and no key was touched by both. The result has 8 keys and a byte-identical encrypt/decrypt round trip.
- Verified: `tofu plan` of the merged code against main's state shows no resource changes, only output proxmox_version 9.2.21 -> 9.3.1 and refresh drift (docker bridge IPs on VM 112). `just test` on main: GATE PASS 67/67, after refreshing main's stale, gitignored tofu/modules/dev_vm provider lock (0.104.0 -> 0.125.1). Not pushed.
- Live 2026-12-08 (read-only): youtrack 2026.2.19840, up 11 days; seven backups 12-02..12-08 at 02:00Z (keep-7 retention observed); all seven public hostnames 302 to Access; ts.net 200 with HSTS and SAMEORIGIN.
- **Found unbuilt: Step 8's code half.** DEC-010 approved it on 2026-11-18, but no row was ever filed. The 17:24Z strategist saw c3f3 only as a gate. The next resume files and builds it.
- From here, loop work branches from main as it stands; gates unchanged: b44a, 8f94, aa0d, c3f3 (+ code row), 49ab; c59d and DEC-014 deferred.

## Operator note (2026-12-08, before ralph run --continue; DEC-018)
- **Step 8 code row FILED:** `task-1796754548-3dfe` (P2, key code-assist:youtrack-server:step-08:runner-adopts-vm-harden-code), ready. Acceptance is in the task (plan Step 8, DEC-010). Offline only: no play against VM 120, `--check` included. Route it.
- **Main follows (DEC-018):** when 3dfe passes review, the operator's agent fast-forwards main. Gate c3f3 stays OPEN for the operator-run demo (`just play-runner --check --diff`: one drop-in comment line; then `just play-runner` twice to changed=0; a password SSH to .120 is refused).
- After 3dfe closes, only operator gates remain (b44a, 8f94, aa0d, c3f3, 49ab; c59d deferred): park.

## runner-adopts-vm-harden-code (builder, 2026-12-08)
- code-assist:youtrack-server:step-08:runner-adopts-vm-harden-code (task-1796754548-3dfe), commit 241f341. Guard: scripts/test_gitlab_runner_role_shape.py. Red before the code: 4/16 (drop-in, cloud-init, password lock, site play). Green after: 16/16; test_vm_harden_shape.py 11/11 unchanged.
- M1 (drop vm_harden from the runner play): 4/16 FAIL, including "FAIL: site.yml has a gitlab_runner play (become, roles vm_harden then gitlab_runner) after the common play".
- M2 (delete the needrestart template task): "FAIL: needrestart exclusion names docker, containerd and gitlab-runner, only when needrestart is installed".
- M3 (extra: play-level vm_harden_needrestart_exclude on the runner play): "FAIL: runner play locks the admin user's password through vm_harden (no runner override), not through harden.yml".
- Offline: HEAD harden.yml's three hardening tasks differ from vm_harden's only in the comment line and the admin-user variable name (both default `user`, no override); the needrestart tail is byte-identical; `--list-tasks --limit gitlab_runner` shows vm_harden first; ansible-lint production clean on site.yml + both roles. Both ran with a dummy ANSIBLE_VAULT_PASSWORD (the worktree has none). No play, --check included.
- `just test` (this worktree): GATE FAIL 1/67, only scripts/test_plex_latency_runbook_shape.py (absent logs/plex-latency.jsonl, known).
- Left alone: gitlab_runner's `Restart ssh` handler and `gitlab_runner_admin_user` default now have no consumer. The handler is left per the wave's risk note; the variable is outside the row. Setting it changes nothing; use `vm_harden_admin_user`.

## Finalizer: runner-adopts-vm-harden-code CLOSED (2026-12-08)
- review.passed on 241f341: runner shape 16/16, vm_harden shape 11/11, ansible-lint production clean, `--list-tasks` shows vm_harden first, `just test` 66/67 (only the known absent plex-latency log); critic's four mutants red on a temp copy. No play run. Task task-1796754548-3dfe closed.
- **For the operator (DEC-018):** main may now be fast-forwarded; the loop has not done it (main was at da12877 when this was written). Then run the c3f3 demo.
- The 2026-12-08 operator note expected a park after 3dfe. The review has since filed e920 (P5), so the queue is not empty; advancing.

## runner-vm-harden-leftovers (builder, 2026-12-08)
- code-assist:youtrack-server:step-08:runner-vm-harden-leftovers (task-1796755186-e920), commit c5f7a2e. Removed `gitlab_runner_admin_user` and gitlab_runner's `Restart ssh` handler; both are now pinned absent.
- Red before the removal: 2/16. Green: runner shape 16/16, vm_harden shape 11/11.
- Mutants on a temp copy, each 1/16 FAIL naming the file: an override in group_vars/all, group_vars/gitlab_runner, host_vars, inventory/group_vars, and a commented one in inventory/hosts.yml (the check is textual). An override in group_vars/youtrack stays 16/16 on purpose.
- Limits: vault-encrypted values are not readable by the guard; role vars/defaults are not scanned (outside the row).
- `just test` 66/67 (only the known absent plex-latency log); ansible-lint and --syntax-check clean. No play, --check included.

## Finalizer: runner-vm-harden-leftovers CLOSED (2026-12-08)
- review.passed on c5f7a2e: runner shape 16/16, vm_harden shape 11/11, ansible-lint production and syntax-check clean, `just test` 66/67 (only the known absent plex-latency log); critic mutants on temp copies red as intended. Offline only. Task task-1796755186-e920 closed.
- Remaining open rows are operator gates only: b44a, 8f94, aa0d, c3f3, 49ab, c59d (deferred). `task ready --all` lists them, but they are not builder work: do not route one with tasks.ready; park (operator note 2026-12-08).
- **For the operator (DEC-018):** main was at da12877 when this was written; the loop has not moved it. A fast-forward to this branch now carries e920 as well as 3dfe. Then run the c3f3 demo.
- Resume with `ralph run --continue` after a gate result.

## Finalizer note (queue.empty, PARKED, 2026-12-08)
- PARKED: no builder row is open. Bare `task ready` lists nothing; `--all` lists only operator gates (8f94, aa0d, c3f3, b44a, c59d deferred), and 49ab is blocked. Steps remain open, so no LOOP_COMPLETE.
- Blocked on the operator: b44a (Hub hardening, C10 monitors, drills, D12), 8f94 (GitLab linking), aa0d (D5/D13/D14), c3f3 (runner demo), then 49ab (exit review).
- c3f3 first step (DEC-018): fast-forward main to youtrack-eval (main was at da12877 at this park), then `just play-runner --check --diff`.
- Resume: run a gate, record the result here, close its task, then `ralph run --continue`.

## Operator note (2026-12-11T14:28Z; gate c3f3 closed, Step 8 DONE)
- **Gate c3f3 CLOSED.** The operator ran the demo from main (e5c47be, pushed). Results: dry run changed=2 (the drop-in comment line plus the sshd restart it triggers); first play changed=2; second play changed=0. A password SSH to .120 is refused. Evidence is under Verification Notes. Step 8 is in Completed Steps.
- Remaining gates: b44a, 8f94, aa0d, then the 49ab exit review; c59d and DEC-014 stay deferred. No builder row is open, so a `--continue` now would only park again.

## Operator note (2026-12-17T02:39Z; DEC-019 public name youtrack -> track, built outside the loop)
- **DEC-014 un-deferred as DEC-019 (operator):** the public name becomes `track.yoonnation.com`; the tailnet name `youtrack.comet-wrasse.ts.net` (`svc:youtrack`) stays. The operator's agent built the code directly in 5d370d6, not as a loop row: the base URL, the Traefik host for both youtrack routers, and the bootstrap DEFAULT_BASE. The old name only redirects: routers `youtrack-legacy` and `-web` bind `noop@internal`, with a permanent redirectRegex keeping the path and query.
- Guards (tests first, each red before the code): test_traefik_config_shape `youtrack.<domain> only redirects to the base URL host` (new); test_youtrack_runbook_shape `public name is track, old name only redirects` (new) plus three flipped pins; test_youtrack_role_shape base URL pin flipped; test_youtrack_bootstrap `DEFAULT_BASE equals youtrack_base_url` (new). The existing route test already derives the router host from youtrack_base_url. 12 mutants red, a comment-only control green, restored with /bin/cp -f. Measured on the pinned traefik:v3.7.5 locally (DEC-019 lists the results).
- **Gate ac06 (`task-1797475196-ac06`) filed, operator-only:** the runbook's "Public name (DEC-019)" steps, items 1-8 in order, then its checks. The plays run from main. Not a loop row; 49ab names it done or pending.
- Older entries above keep the old name as history.

## Operator note (2026-12-17; gate ac06 closed, the public name is track)
- **Gate ac06 CLOSED.** The operator ran the switch; the agent's read-only checks all pass (evidence under Verification Notes): Access covers both names with one AUD, LAN and tunnel route track, the old name redirects 301/308 with the path kept, ts.net and the agent MCP are unchanged, Hub accepts track and refuses a foreign redirect URI, and VM 112 runs with base URL track after one restart.
- Use track.yoonnation.com for anything new: the 8f94 GitLab webhook URL and issue links, the OIDC redirect URIs when c59d returns, monitors. Retire the old name after the 49ab exit review (DEC-019).
- **Hub login throttling measured (2026-12-17, for b44a):** after the switch, autofill no longer offered the saved password on the new name. Wrong passwords hit Hub's per-login throttle: 3 consecutive failures for a username, then "try again later in [~355] minutes" (hub.log, LoginHandlerImpl). Attempts at the nonexistent logins admin and root are throttled under their own names. A container restart (`docker compose restart youtrack` on VM 112) clears the counters: the first attempt after the 03:30Z restart logged Bad credentials, not throttled. The operator then signed in as yoonda at 03:33:57Z, with no admin reset. The runbook's Break-glass says to wait out the lockout; b44a decides whether to document the restart and how to set the cooldown.
- Remaining gates: b44a, 8f94, aa0d, then 49ab; c59d deferred.

## Exit review (gate 49ab, 2026-12-17): GO LIVE (operator decision, DEC-020)
| X | Criterion | Status | Evidence |
|---|---|---|---|
| X1 Build | VM 112, R1.7, `just test`, base URL, Free plan, update check on, AI off | PASS | Gates fcc7, 824d and 1286 (Verification Notes). Base URL `https://track.yoonnation.com` since gate ac06 (bundle.properties, 12-17). `just test` GATE PASS 68/68 on main at 35c4675. |
| X2 Access | OIDC on the LAN and off it; break-glass with Cloudflare blocked; phone app over the tailnet | ACCEPTED, PARTIAL | OIDC deferred (c59d, DEC-011): sign-in is Access (Google + MFA), then yoonda's password and TOTP, used daily since 11-18 and again at 12-17 03:33:57Z. Phone app over ts.net (gate 1484). The break-glass and fail-closed drills have not run (b44a). |
| X3 Agents | Issue and KB create/update over /mcp; delete refused with 403 | PASS | Gate 10bb (11-19). The MCP `get_current_user` call returned `agent` on 12-17. |
| X4 GitLab | Links, commit and MR attach, headers survive, PAT rotation | NOT DONE, follow-up | Gate 8f94 stays open. |
| X5 Backups (L0) | Schedule set; first archive passes `tar -tzf` | PASS | Gate 63a1 (11-19). Keep-7 retention observed 12-08; the 12-17 02:00Z archive is present. Off-VM copies are deferred (the standing accepted risk). |
| X6 Runbook | Complete and guarded | PASS | test_youtrack_runbook_shape 18/18. The sections for deferred work (OIDC, GitLab) are written but not exercised. |
| X7 Unverified | Every §8 D item measured | ACCEPTED, PARTIAL | D5, D13 and D14 are unmeasured (aa0d). D12 is partly measured on 12-17: per login, 3 failures, about 6 hours, cleared by a restart. The other D items are as recorded at their gates. |

- **Decision:** go live on 2026-12-17, by the operator ("everything works well enough for my use case"). The items marked accepted or not done are follow-ups, not blockers.
- **Open risk measured at go-live:** Hub self-registration is on (`register: true` in /hub/api/rest/oauth2/interactive/login/settings). Turning it off is the first b44a item.
- From here, `just play-youtrack` is operator-run only (plan "Operator gates", runbook "Architecture and gates").
