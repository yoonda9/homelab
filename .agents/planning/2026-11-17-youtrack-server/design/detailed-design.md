# Detailed Design: YouTrack Server on VM 112

Status: **revision 3** (2026-11-17). Revision 2 followed four fresh-context reviews (traceability, repo fit, security and operations, vendor fact-check); revision 3 makes the second person optional and **defers backups** beyond YouTrack's built-in daily archive (Appendix G). The changes and their reasons are in Appendix F. Branch: `youtrack-eval`.

Sources:
- `rough-idea.md`
- `idea-honing.md` (Q1–Q17, checkpoint assumptions, design-review revisions)
- `research/` (9 topic notes + `README.md`)

This document can be read on its own.

## 1. Overview

We are deploying JetBrains **YouTrack Server 2026.2** (free plan, 10 users or fewer) as the project manager for a 2-person team. The team needs four features: Epics, a Knowledge Base, GitLab.com linking, and access for AI agents over MCP and REST.

**The second person is optional.** They may never join. Nothing in the build, the eval or go-live waits on them. Every place that would hold their identity (Access policies, the OIDC app, the `humans` group, the seat budget) is designed to take them later. Their onboarding is a planned, repeatable runbook procedure (§4.9 item 6).

**Where it runs.** YouTrack runs as the official Docker image on a new Proxmox **VM 112** (`192.168.1.112`, Ubuntu 26.04). It sits behind the existing **Traefik on CT 111** at `https://youtrack.yoonnation.com`.

**Evaluation becomes live, unchanged.** The evaluation install is the live install. The base URL, data location, license (Free Plan, never a trial), version pin and projects (HOMELAB, LUMO) are all final from day one. Go-live is a decision taken when the exit criteria (§2.10) hold. Nothing is migrated or rebuilt.

**Exposure.** YouTrack is **never directly reachable from the internet**. Every request first passes one of two gates:
- **Cloudflare Access:** SSO for browsers, or a service token for the GitLab webhook path. It's enforced at the Cloudflare edge **and again at `cloudflared`** ("Protect with Access"), so deleting or mistyping the Access app fails *closed*.
- **The LAN allow list:** LAN machines (Claude Code, the bootstrap script) reach `192.168.1.111:443` through a hosts entry, and tailnet devices reach YouTrack at `https://youtrack.comet-wrasse.ts.net` through a Tailscale node on CT 111 (C4c, DEC-007).


YouTrack's own login is delegated to Cloudflare Access acting as an OIDC identity provider.

**Containment.** VM 112 can reach the internet but **no LAN host** apart from the router's DNS. Monitoring is **pulled** by CT 111 (Uptime-Kuma polls VM 112), so VM 112 holds no monitoring credential and has no path into CT 111's internal services.

**How it's built.** It reuses the repo's VM recipe from the gitlab-runner work (VM 120):
- OpenTofu `dev_vm` module with a static IP and operator keys, plus a Proxmox VM firewall
- a generated inventory group
- a `--limit` play
- Docker through `geerlingguy.docker`
- offline shape guards in `just test`

It adds:
- a shared VM hardening role
- a small idempotent REST bootstrap for in-app configuration
- a runbook

**Backups are deferred** (user directive, 2026-11-17). Only YouTrack's built-in daily archive, kept on VM 112's own disk, is in scope. The off-VM copy, backup-health alerting and the restore drill are designed in Appendix G but not scheduled, and go-live doesn't wait for them.

## 2. Detailed requirements

Each requirement carries an ID that the plan and the guards cite. The source is in brackets. "Revised" marks a requirement changed at design review; the reasons are in Appendix F, and each revision is recorded in idea-honing.

### 2.1 Platform and lifecycle
- **R1.1** VM 112 at `192.168.1.112/24` on node `pve`, cloned from `pkr-ubuntu26` (9100) through `tofu/modules/dev_vm`.
  - It has the operator's SSH keys and a static IP, and is sized **2 vCPU / 4 GB RAM / 40 GB** on `local-lvm`.
  - All values live in a `locals` map keyed **`youtrack-pve`**, so the host name differs from the `youtrack` group, as with `gitlab-runner-pve`.
  - `.112` is free and outside DHCP (confirmed by the operator, 2026-11-17).

  [rough idea, Q11]
- **R1.2** Docker Engine from Docker's official apt repo, through `geerlingguy.docker`, with the runner's parameters including `docker_restart_handler_state: started`. YouTrack runs from `jetbrains/youtrack:2026.2.19840@sha256:3415da5636d31531cb6878306aabb2ecd11a922d5c2f3c3188ac77095a22498a`: one pin, never floating. [Q15]
- **R1.3** Data at `/srv/youtrack/{data,conf,logs,backups}`, owned `13001:13001` with mode `0750`, bind-mounted to `/opt/youtrack/*`, on the VM's local disk (no NFS). There's no ACL for other users; archives are read with `sudo`. [Q11, research install §B2, revised]
- **R1.4** Base URL **`https://youtrack.yoonnation.com`**, set with `configure` **before the first start**. The first-run wizard is completed through that hostname. [Q1]
- **R1.5** Free Plan activated in the wizard before any user is created. Never a Trial Subscription. [research licensing]
- **R1.6** Upgrades are deliberate and forward-only. The play upgrades only when **all** of these hold:
  - `youtrack_allow_upgrade=true`
  - the pin is **newer** than the build recorded in `/srv/youtrack/.deployed-image` (decreases are refused)
  - the newest archive is under 60 min old **and** passes `tar -tzf`
  - no backup is in progress

  Stops are always graceful (60 s). `-Ddisable.configuration.wizard.on.upgrade=true` is persisted. The daily update check stays **on**, JetBrains AI **off**, and usage statistics **off**, each set and checked in the C5 checklist. [Q15, revised]
- **R1.7** Two consecutive `just play-youtrack` runs succeed, and the second reports no changes. [exit criteria]

### 2.2 Exposure and network
- **R2.1** Browsers off the LAN reach YouTrack through the Cloudflare tunnel and a per-host **self-hosted Access app** `youtrack.yoonnation.com`. It uses Google SSO + MFA. Its Allow policy names the operator's email; the second person's is added if and when they join (runbook §4.9 item 6).
  - The Access app is created before the tunnel ingress is published.
  - The tunnel public hostname has **"Protect with Access"** on, with the team name and the AUD tags of the SSO and webhook apps. `cloudflared` then rejects (403) any request without a valid Access JWT, even if an Access app is deleted.

  [Q1, Q6, revised]
- **R2.2** Tailnet devices reach YouTrack at `https://youtrack.comet-wrasse.ts.net` (DEC-007, superseding DEC-004's "no tailnet path"): a Tailscale container on CT 111 (C4c) serves that name to Traefik's youtrack route. Split DNS stays dropped (C4a: no `yoonnation.com` override exists and no peer advertises `192.168.1.0/24`), and no subnet route is needed. LAN machines use a hosts entry `192.168.1.111 youtrack.yoonnation.com`; other off-LAN browsers go through Cloudflare Access (R2.1). The base URL stays `https://youtrack.yoonnation.com`; the ts.net name is an additional Hub service URL and a second redirect URL in the C2 OIDC app. **The YouTrack phone app uses this path, on the LAN and off it:** it cannot pass Cloudflare Access (§8 D6, measured; DEC-012). Its Hub URL is the relative `ring.url` `/hub`, so the app stays on the ts.net host it was given.

  [Q6, revised]
- **R2.3** GitLab.com webhooks reach only the webhook path. That path is a path-scoped **Service Auth** Access app: Include = a Cloudflare service token (custom webhook headers), Require = GitLab.com's source ranges `34.74.90.64/28` and `34.74.226.0/24`.
  - The service token is the real control. The IP Require rule only narrows the source to GitLab.com tenants, and YouTrack's hook secret is a second factor.
  - Never Bypass.
  - Fallback, if the headers don't survive YouTrack re-creating the hook: a separate public webhook host through `-Djetbrains.youtrack.webHooksBaseUrl`.

  [Q1, Q2]
- **R2.4** There is no public router, no `/mcp` or `/api` Service Auth app, and no claude.ai connector. [Q1, Q6, Q8]
- **R2.5** Traefik routes `Host(youtrack.yoonnation.com)` to `http://192.168.1.112:8080` with `internal-allowlist@file` and a new **`youtrack-headers`** middleware (`X-Frame-Options: SAMEORIGIN`, never DENY; HSTS; `X-Forwarded-Proto: https`). There is a `youtrack-web` twin on `:80` for the tunnel. [research reverse-proxy]
- **R2.6** The Proxmox VM firewall on VM 112, with all eight options pinned (enabled, input DROP, output ACCEPT, macfilter, ipfilter, radv/dhcp/ndp off):
  - **In:** `8080/tcp` only from `192.168.1.111` (Traefik, and Uptime-Kuma's liveness poll). `22/tcp` from `192.168.1.0/24`. The deferred backup phase would add `9100/tcp` from `.111` (Appendix G).
  - **Out:** internet allowed. DNS (udp/tcp 53) to `192.168.1.1` is the **only** LAN exception. DROP `10/8`, `172.16/12`, `192.168.0.0/16`, `169.254.0.0/16`, `100.64/10`, `224/4`, `255.255.255.255` and `::/0`.
  - **Staged** by a variable. **Rollback (stage 0) stops YouTrack first**, because stage 0 removes all filtering.
  - WAN-IP hairpin (NAT loopback to the port-forwards) is measured as on VM 120 and closed the same way.

  [Q11, revised]
- **R2.7** LAN browsers without the hosts entry use the tunnel and Access path; there is no router DNS override. [requirements checkpoint: assumption stated and accepted]

### 2.3 Identity
- **R3.1** Human sign-in uses YouTrack's **OIDC auth module**, pointed at a Cloudflare Access **OIDC SaaS app** whose policy names the same human emails as R2.1.
  - OIDC *User creation* is **off**. Human accounts are pre-created (the operator's is the `yoonda` admin from C5, DEC-008; the second person's if they join) and matched on `email` ("YouTrack uses the email address to determine whether the user has an existing account"). The module's *Email verified* mapping uses the claim Cloudflare actually sends.
  - The second person's account gets a random, discarded Hub password. The operator's account is the `yoonda` admin (DEC-008): its Hub password form stays open to the LAN and tailnet but is guarded by a strong password, TOTP and throttling.
  - YouTrack asks for its own second factor only on password logins, so the humans are **not** in a "2FA Required" group.

  [Q5, revised]
- **R3.2** Fallback, if the Zero Trust Free plan lacks OIDC SaaS apps: YouTrack's Google auth module, limited to the human emails. [Q5]
- **R3.3** **Break-glass** is the wizard admin `yoonda` (display name David; DEC-008), which is also the operator's daily OIDC login: a strong password, TOTP and Hub login throttling. Its login, password and recovery codes are in the vault.
  - Hub self-registration off, guest off, login throttling enabled (`-J-Djetbrains.hub.auth.login.throttling.enabled=true` plus the UI toggle).
  - No group requires 2FA (DEC-017): a required, unenrolled second factor strips the token-only `agent` to `profile-updateSelf`.
  - The runbook covers reaching YouTrack with Cloudflare down (the LAN hosts entry pointing at `.111`).

  [Q5, Q10, revised]

### 2.4 GitLab
- **R4.1** GitLab-side **YouTrack link integration** on `lumologic/lumologic` (a group default where a group exists): Project URL `https://youtrack.yoonnation.com`, Issue URL `https://youtrack.yoonnation.com/issue/:id`. [Q2, Q14]
- **R4.2** YouTrack **VCS integration** LUMO ↔ `lumologic/lumologic`.
  - It uses the operator's personal access token (`api`, `read_user`, `read_repository`, ≤365 d).
  - Processing is **"Add commits, ignore commands"**, and branch-name references are on. Commits **and MRs** attach.
  - Set up in the UI, followed by one *Import commits* catch-up, because LUMO is in use before the integration exists.
  - The PAT is stored in YouTrack's database, so it is in every archive (and any future vzdump, §5.5).

  [Q2–Q4]
- **R4.3** The runbook covers the yearly PAT rotation in every integration, and rotation **whenever an archive may have been exposed**. It's rehearsed once during the eval. [Q3, exit criteria]
- **R4.4** HOMELAB has **no** VCS link, because its repo is on GitHub. [Q14]

### 2.5 Agents
- **R5.1** One shared **`agent`** account (1 seat). Its password is random and **discarded**: never printed and never stored, because it's never needed. [Q7, revised]
- **R5.2** A custom role **`Agent`**, cloned from Contributor:
  - **removed:** Delete Issue, Delete Attachment, Delete Issue Comment. Apply Commands Silently is asserted absent; Contributor doesn't grant it.
  - **added:** Update Article
  - **assigned** to group `agents` **directly** on HOMELAB and LUMO.
  - **`agents` is not a project-team member.** Team membership grants the team role, which could add back deletes (§8 D).
  - **Globally**, a custom role `Agent Directory` grants only *Read User Basic*, which MCP requires (not Observer, which grants read on every project).
  - **Never granted:** Update Project, Low-level Admin, app-content permissions.

  [Q7, revised]
- **R5.3** Admins mint one named permanent token per client (e.g. `laptop-<name>-claude-code`). Each token is revocable on its own, and the runbook covers revocation. [Q7]
- **R5.4** Agents connect from LAN machines (hosts entry) or from tailnet laptops at `https://youtrack.comet-wrasse.ts.net/mcp` (DEC-007); R2.4 rules out an `/mcp` Access path. Token auth has no redirects, so the second hostname needs nothing more. Claude Code gets the token from a secret store, through `.mcp.json` `${YT_MCP_TOKEN}` expansion or `headersHelper`, never as a literal on the command line, which would end up in shell history and `~/.claude.json`. [Q8, revised]

### 2.6 Work model
- **R6.1** Projects **HOMELAB** and **LUMO**: keys all-caps, **Default** template (`Type` includes `Epic`), team `humans`. Real work starts in them from day one. [Q13, Q14]
- **R6.2** One Epics board per project, Kanban-style with no sprints. Swimlanes are `Type: Epic`; children attach through the built-in **Subtask** link. Column tuning is a UI step. [Q13]
- **R6.3** The Knowledge Base is used as built in. No KB skeleton is scripted. [Q12 scope]

### 2.7 Backups and monitoring
- **R7.1 L0:** YouTrack's in-app TAR.GZ backup, daily at 02:00 (Quartz `0 0 2 * * ?`), keeping 7, in `/srv/youtrack/backups`. The bootstrap sets it. [Q9, Q12]
- **R7.2–R7.4 Deferred** (user directive, 2026-11-17): the weekly vzdump to `/tank` (L1), the backup-health metric and its monitor, and any offsite copy.
  - Their designs are kept intact in Appendix G for a later backup phase.
  - Go-live doesn't wait for them. Running live on L0 alone is an accepted risk (§8 E). [Q9, Q10, revised]
- **R7.5** YouTrack's SMTP stays disabled, so there is no outbound email. Hub email verification is off. [Q10]
- **R7.6** An Uptime-Kuma HTTP liveness monitor on `http://192.168.1.112:8080/` (or `/api/config?fields=version` if that endpoint is unauthenticated). [design addition, approved at review, choice 5]
- **R7.7** An Uptime-Kuma **Access-guard monitor**: `https://youtrack.yoonnation.com/` must answer a redirect to `*.cloudflareaccess.com`. A 200 means Access failed open. [revised]

### 2.8 In-app configuration as code
- **R8.1** `just yt-bootstrap` runs `scripts/youtrack_bootstrap.py` against the documented REST API.
  - Idempotent: GET by natural key, POST only on a difference, **never DELETE**.
  - It prints a drift report and exits non-zero on drift it can't fix.
  - `--dry-run` sends no writes.

  [Q12]
- **R8.2** Its scope:
  - the backup schedule
  - groups `humans` and `agents`
  - **membership of `humans`**: match-only, adding existing human logins and never creating them
  - roles `Agent` and `Agent Directory`, and their assignments
  - the `agent` user
  - projects HOMELAB and LUMO (team `humans`)
  - one Epics board each

  Everything else follows the runbook's UI checklist. [Q12, revised]
- **R8.3** The admin token is **never stored on disk or in the repo**. `yt-bootstrap` reads `YOUTRACK_ADMIN_TOKEN` from the environment of that one command, or else asks for it with hidden input. The runbook mints a session token before a bootstrap run and deletes it afterwards. It is **not** in `mise.local.toml`, because mise would export it into every shell in the worktree, loop shells included. [Q12, revised twice; see Appendix F]

### 2.9 Operator gates
- **R9.1** These stop for the operator's go-ahead:
  - `tofu apply`
  - any change or play touching **CT 111**, **VM 120** or the **pve host**
  - anything that needs a token or secret, including **every non-dry-run `just yt-bootstrap`**, which is operator-run only

  During the eval, `just play-youtrack` and in-VM checks may run without asking. After go-live, `play-youtrack` is gated too.

  Outside-console steps are always the operator's: Cloudflare, Tailscale, GitLab, the YouTrack wizard and admin UI, the PVE GUI, Uptime-Kuma. [Q17]

### 2.10 Exit criteria (eval passed → go-live decision) [Q16]
**The second person is not a condition** (user directive, 2026-11-17). X1–X7 are proven with the operator alone. The second person's onboarding is the runbook's "Add the second person" procedure (§4.9 item 6), run if and when they join, before or after go-live. Go-live is the declaration only.

1. **X1 Build:** VM 112 exists, R1.7 holds, `just test` is green, the base URL is correct, the Free Plan is active, and the update check is on and AI off.
2. **X2 Access:**
   - the operator signs in through Cloudflare OIDC on the LAN and off-LAN
   - break-glass works with Cloudflare blocked
   - the phone app logs in at `https://youtrack.comet-wrasse.ts.net` over the tailnet (C4c, gate 1484). It cannot pass Cloudflare Access (D6 measured; DEC-012)
   - from outside, YouTrack is unreachable without Access or a service token, and the Access-guard monitor is green
3. **X3 Agents:** Claude Code on a LAN laptop (hosts entry) or a tailnet laptop (`youtrack.comet-wrasse.ts.net`, DEC-007) creates and updates an issue and **creates and updates** a KB article over `/mcp`. A delete attempt **on a throwaway issue** is refused.
4. **X4 GitLab:**
   - LUMO IDs render as links in GitLab
   - a `LUMO-n` commit **and an MR** attach through webhook → Service Auth
   - the headers survive a YouTrack disable→enable (or the fallback is adopted)
   - the PAT rotation has been rehearsed
5. **X5 Backups (L0 only):** the in-app schedule is set (`0 0 2 * * ?`, keep 7, TAR_GZ), and the first archive exists and passes `tar -tzf`. The off-VM copy, alerting and the restore drill are deferred (Appendix G) and aren't go-live conditions.
6. **X6 Runbook:** `docs/runbooks/youtrack.md` is complete and guarded.
7. **X7 Unverified:** everything in §8 D is measured and written back.

## 3. Architecture overview

### 3.1 Deployment and network

```mermaid
flowchart TB
  subgraph Internet
    BR["Browser off-LAN"]
    GL["GitLab.com<br/>34.74.90.64/28, 34.74.226.0/24"]
    CFE["Cloudflare edge<br/>Access: youtrack (SSO) · youtrack-hooks (Service Auth)<br/>OIDC SaaS app: YouTrack sign-in"]
  end
  subgraph Roaming["Off-LAN (tailnet: ts.net node, DEC-007)"]
    PH["Phones: YouTrack app"]
    LT["Laptops off-LAN: browser only"]
  end
  subgraph LAN["LAN 192.168.1.0/24"]
    subgraph CT111["CT 111 docker-host .111"]
      CFD["cloudflared<br/>Protect with Access (JWT check)"]
      TR["Traefik v3<br/>websecure :443 router youtrack<br/>web :80 router youtrack-web (tunnel)"]
      UK["Uptime-Kuma<br/>liveness :8080 · Access-guard"]
    end
    subgraph VM112["VM 112 .112 · PVE fw: in 8080 from .111, 22 from LAN · out: internet + DNS only"]
      YT["container youtrack<br/>jetbrains/youtrack:2026.2.19840 · uid 13001 · :8080"]
      FS[("/srv/youtrack<br/>data · conf · logs · backups (daily, local)")]
    end
  end
  BR --> CFE
  GL -- "webhook + CF-Access-Client-Id/Secret" --> CFE
  CFE --> CFD
  CFD -- "http://traefik:80" --> TR
  PH -- "tailnet: youtrack.comet-wrasse.ts.net (C4c; Access blocks the app, DEC-012)" --> TR
  LT -- "off-LAN: via Cloudflare Access" --> CFE
  LAB["LAN machine: hosts entry .111"] --> TR
  TR -- "http://192.168.1.112:8080" --> YT
  YT --- FS
  UK -- "poll :8080" --> YT
  YT -- "egress: OIDC token/JWKS, gitlab.com API, update check" --> Internet
```

### 3.2 Sign-in (OIDC via Cloudflare Access)

```mermaid
sequenceDiagram
  autonumber
  actor U as User browser
  participant T as Traefik (CT 111)
  participant Y as YouTrack Hub (VM 112)
  participant C as Cloudflare Access (team domain)
  participant G as Google (MFA)
  U->>T: GET https://youtrack.yoonnation.com (tunnel+Access off-LAN, or LAN direct via the hosts entry)
  T->>Y: proxied, X-Forwarded-Proto https
  Y-->>U: 302 to OIDC authorize (Cloudflare OIDC SaaS app)
  U->>C: authorize request
  alt no Cloudflare session yet
    C->>G: SSO login
    G-->>C: identity + MFA
  end
  C->>C: Allow policy: an allowed human email
  C-->>U: 302 back with auth code
  U->>Y: callback with code
  Y->>C: token + JWKS (VM 112 internet egress)
  Y->>Y: match email to a pre-created account (User creation off)
  Y-->>U: session
  Note over Y: break-glass: the yoonda admin login + TOTP via the Hub form (throttled)
```

### 3.3 Component map: repo → hosts

```mermaid
flowchart LR
  subgraph Repo
    LOC["tofu/locals.tf youtrack"]
    MAIN["tofu/main.tf modules + service_vm_operator_keys + moved"]
    FW["tofu/youtrack_firewall.tf (named resources, staged)"]
    OUT["tofu/outputs.tf youtrack"]
    GI["scripts/gen_inventory.py"]
    SITE["ansible/site.yml"]
    VH["roles/vm_harden (new, shared)"]
    GR["roles/gitlab_runner (adopts vm_harden late)"]
    YR["roles/youtrack (defaults hold all vars)"]
    GV["group_vars/youtrack: bootstrap YAML"]
    DH["roles/docker_host dynamic.yml.j2 + defaults"]
    BS["scripts/youtrack_bootstrap.py"]
    JF["justfile: play-youtrack, yt-bootstrap (*ARGS)"]
    RB["docs/runbooks/youtrack.md"]
  end
  H112["VM 112"]
  H120["VM 120"]
  H111["CT 111"]
  LOC --> MAIN
  LOC --> FW
  MAIN --> OUT
  OUT --> GI
  GI --> SITE
  SITE --> VH
  SITE --> YR
  SITE --> GR
  SITE --> DH
  GV --> BS
  JF --> SITE
  JF --> BS
  MAIN --> H112
  FW --> H112
  VH --> H112
  VH --> H120
  YR --> H112
  DH --> H111
  BS -->|REST over LAN, hosts entry| H112
```

### 3.4 Backup and restore data flow (L0 only; the rest is deferred to Appendix G)

```mermaid
flowchart LR
  YT["YouTrack"] -- "02:00 daily, keep 7" --> BK["/srv/youtrack/backups/*.tar.gz<br/>(VM 112 disk only)"]
  BK -- "fresh, verified archive required" --> UG["upgrade guard"]
  subgraph Restore["Restore (rollback for a failed upgrade)"]
    R1["stop YouTrack; MOVE data/ and conf/ aside; remove .deployed-image"] --> R2["archive into backups/ (13001)"]
    R2 --> R3["run same-or-newer tag; wizard: Upgrade → select backup"]
    R3 --> R4["play re-applies configure (stamp lives in conf/, so it's gone)"]
    R4 --> R5["verify, then delete the moved-aside copies"]
  end
  BK -.-> R2
```

## 4. Components and interfaces

### 4.1 OpenTofu: VM 112 and its firewall
- **`tofu/locals.tf`:** `youtrack = { "youtrack-pve" = { node = "pve", vm_id = 112, ip_cidr = "192.168.1.112/24", cores = 2, memory_mb = 4096, disk_gb = 40 } }`. (The deferred drill map is in Appendix G.)
- **`tofu/main.tf`:**
  - `module "youtrack" { for_each = local.youtrack; source = "./modules/dev_vm"; … }`, with the same arguments as `gitlab_runner`. `dev_vm` accepts all of them and exposes `ipv4_configured`/`vm_id`.
  - The operator-keys precondition `terraform_data.gitlab_runner_operator_keys` is **renamed** to `terraform_data.service_vm_operator_keys`, with a generic error message. A **`moved {}` block** keeps state, so `tofu plan` shows no destroy/create. `gitlab_runner` and `youtrack` both `depends_on` it. `test_gitlab_runner_tofu_shape.py`'s name pin is re-pointed in the same commit.
- **`tofu/outputs.tf`:** `youtrack` = `{ for k, m in module.youtrack : k => { ipv4 = m.ipv4_configured, vm_id = m.vm_id } }`.
- **`tofu/youtrack_firewall.tf`:** `variable "youtrack_firewall_stage"` (0|1, default 1). **Resource names are distinct from the runner's** generic `ipfilter`/`vm`, which stay untouched so VM 120's state and `runner-reimage` don't move.
  - `proxmox_virtual_environment_firewall_ipset.youtrack_ipfilter`
  - `proxmox_virtual_environment_firewall_options.youtrack`: all eight options
  - `proxmox_virtual_environment_firewall_rules.youtrack`, in order:
    - out ACCEPT udp/tcp 53 → `192.168.1.1`
    - out DROP `10/8`, `172.16/12`, `192.168.0.0/16`, `169.254.0.0/16`, `100.64/10`, `224/4`, `255.255.255.255`, `::/0`
    - in ACCEPT tcp 22 from `192.168.1.0/24`
    - in ACCEPT tcp 8080 from `192.168.1.111`
  - No datacenter or node firewall resource.
- **Runner guards, scoped (polarity kept):** today `test_gitlab_runner_firewall_shape.py` reads every root `*.tf` and requires every firewall resource to be gated on the runner stage. `test_gitlab_runner_tofu_shape.py` requires every firewall resource to sit in `gitlab_runner_firewall.tf`.
  - Both are **narrowed to their subject**: the runner's resources, in the runner's file.
  - The repo-wide claims ("no datacenter/node firewall resource anywhere") stay repo-wide.
  - The YouTrack guard asserts the symmetric claims for its own file.

### 4.2 Inventory
- **`scripts/gen_inventory.py`:** a `youtrack` group with host `youtrack-pve` (`ansible_user: user`, become, static fallback `192.168.1.112`).

  The inventory is regenerated only **after** the apply that creates a host. Otherwise every unrestricted `just play` reports the host unreachable.

### 4.3 Ansible: shared hardening role `vm_harden`
- **New role, first used by VM 112.** It holds:
  - the sshd drop-in `00-homelab-hardening.conf` (`PasswordAuthentication no`, `KbdInteractiveAuthentication no`, `PermitRootLogin no`, validated with `sshd -t`; comment line `# Managed by Ansible (roles/vm_harden)`)
  - deletion of `50-cloud-init.conf`
  - `password_lock` on `vm_harden_admin_user` (default `user`)
  - an optional needrestart exclusion list, `vm_harden_needrestart_exclude` (default `[]`), rendered to `/etc/needrestart/conf.d/50-vm-harden.conf` when not empty. YouTrack passes `[docker, containerd]`, so a libc/openssl update can't restart dockerd and YouTrack behind the play's back.
  - the `Restart ssh` handler
- **Runner adoption is a separate, late, gated step (plan Step 10).**
  - `gitlab_runner` keeps a needrestart-only `harden.yml` and its own `50-gitlab-runner.conf`, both unchanged.
  - Its drop-in differs from `vm_harden`'s only in the comment line. `just play-runner --check --diff` must show **exactly that line** before applying (sshd restarts once). A second run must show `changed=0`.
  - Guard checks that read `gitlab_runner/tasks/harden.yml`, and the role-order check, are re-pointed in the same commit.
- **Wiring:** `site.yml` VM plays list `vm_harden` before their own role.
- **Accepted window:** between `tofu apply` and the first converged play, VM 112 accepts the template's password SSH from the LAN, as VM 120 did.

### 4.4 Ansible: `youtrack` role
- **`site.yml` play:** `hosts: youtrack`, `become: true`, `roles: [vm_harden, youtrack]`.
- **`meta/main.yml`:** depends on `geerlingguy.docker` with the runner's parameters: `docker_packages_state: present`, `docker_daemon_options: {}`, `docker_restart_handler_state: started`, `docker_users: []`.
- **Every variable is a role default (§5.2).** Group vars hold only `youtrack_bootstrap`. Keeping the variables in defaults also lets the deferred drill group (Appendix G) reuse the role.

| Order | Task file | Does | Idempotence |
|---|---|---|---|
| 1 | `dirs.yml` | `/srv/youtrack/{data,conf,logs,backups}`, 13001:13001, 0750 | `file` state |
| 2 | `upgrade_guard.yml` | Reads `/srv/youtrack/.deployed-image`. If absent (fresh install, or after a restore reset), pass. If equal to the pin, pass. If the pin is **older**, fail. If newer, fail unless `youtrack_allow_upgrade` **and** the newest archive is under 60 min old **and** `tar -tzf` passes **and** no backup is in progress (no partial file; `backupStatus` when an admin token is available). **Runs before anything renders or stops.** | read-only checks |
| 3 | `compose.yml` | Renders `/srv/youtrack/compose.yml` (§5.3) | template |
| 4 | `configure.yml` | Compares the rendered configure argument list with the stamp **`/srv/youtrack/conf/.homelab-configure-args`**. Also treats a missing `conf/youtrack.jvmoptions` as a mismatch. A restore empties `conf/`, so configure re-runs. On mismatch: graceful stop (`docker exec youtrack stop`, or compose stop with the 60 s grace), then `docker run --rm -v /srv/youtrack/conf:/opt/youtrack/conf <pin> configure …` (one invocation for `--base-url` and one for the `-J` options if one combined call isn't accepted, §8 D), then write the stamp. Runs before the first start. | stamp compare |
| 5 | `run.yml` | `docker compose -f /srv/youtrack/compose.yml up -d` when the container is missing, **not `State.Running`**, or its image/config differs. Then wait for 200/302/401 on `127.0.0.1:8080`, then write `.deployed-image` = the pin. | guarded `command` (the repo's no-`community.docker` convention) |

A sixth task, `health.yml` (backup-health metric), is deferred (Appendix G).

- **Configure arguments:** `--base-url={{ youtrack_base_url }}`, `-J-Ddisable.configuration.wizard.on.upgrade=true` and `-J-Djetbrains.hub.auth.login.throttling.enabled=true`. Heap stays at the default.
- **Interfaces:** `:8080` on the NIC, reachable only from .111 (R2.6). No credentials on the VM.

### 4.5 CT 111: Traefik route (operator gate)
- **`roles/docker_host/defaults/main.yml`:** `docker_host_youtrack_url: "http://192.168.1.112:8080"`, beside `docker_host_plex_url` (`defaults/main.yml:74`).
- **`dynamic.yml.j2`** gains:
  - middleware `youtrack-headers` (`stsSeconds 31536000`, `stsIncludeSubdomains`, `contentTypeNosniff`, `browserXssFilter`, `customFrameOptionsValue: SAMEORIGIN`, `referrerPolicy: strict-origin-when-cross-origin`, `customRequestHeaders` `X-Forwarded-Proto/X-Forwarded-Scheme: https`)
  - routers `youtrack` (websecure, tls) and `youtrack-web` (web, the tunnel twin), both with `internal-allowlist@file` + `youtrack-headers@file`
  - service `youtrack` → `{{ docker_host_youtrack_url }}`, `passHostHeader: true`
- **`group_vars/all/vars.yml`:** `internal_services` gains `youtrack`.
- **Guards:**
  - `test_traefik_config_shape.py`'s `INTERNAL_SERVICES` gains `"youtrack"`, which is the only *required* change (a scratch run of these edits passed 58/58).
  - `EXPECTED_WEB_TWINS` is a floor; it gains `"youtrack-web"` for explicitness.
  - There are no render fixtures to update.
  - New assertions: `youtrack-headers` has SAMEORIGIN and no `frameDeny`; the routers never carry `security-headers@file`; the router `Host()` equals `youtrack_base_url`'s host and the service URL equals `http://<tofu ip>:<listen port>` (cross-file).
- **Unchanged:** the `websecure` timeouts and the TLS options (§8 D). Applied by a play limited to `docker_host` (gated); the file provider hot-reloads.

### 4.6 REST bootstrap
- **`scripts/youtrack_bootstrap.py`:** stdlib `urllib` + PyYAML.
  - It reads `youtrack_bootstrap:` from `ansible/group_vars/youtrack/vars.yml`.
  - Its token comes from the `YOUTRACK_ADMIN_TOKEN` environment variable of this one command, or a hidden prompt. It refuses an empty value or `CHANGEME`.
  - It talks to `https://youtrack.yoonnation.com` over the LAN through the hosts entry.
- **Steps**, each GET by natural key → compare → POST if different, with `fields=` explicit:
  1. `GET /api/users/me`: abort unless admin.
  2. Backup schedule: `POST /api/admin/databaseBackup/settings` `{cronExpression, filesToKeep, archiveFormat: TAR_GZ, isOn: true}`.
  3. Groups `humans`, `agents` (`/api/groups`). Add the **existing** human logins listed in YAML to `humans`. A listed login that doesn't exist is a drift row; the script never creates humans. Emails are read-only over REST and are set in C6.
  4. Roles `Agent` and `Agent Directory` (`/api/roles`, `/api/permissions`).
  5. User `agent`: `POST /api/users` with a random password that is **discarded** (never printed), then membership of `agents`.
  6. Projects HOMELAB and LUMO: `POST /api/admin/projects` with **no** `template` ("the new project will use the default settings"; whether that is the Default template is measured, §8 D), leader = the break-glass admin, team = `humans`.
  7. Role assignments (`/api/assignedRoles`): `Agent` → `agents` on each project; `Agent Directory` → `agents` globally.
  8. Per-project Epics board: `POST /api/agiles?template=kanban` with `projects`, no sprints, and `swimlaneSettings` on `Type: Epic`. The docs list it as POST-updatable; if it's refused, the script reports a UI checklist item and verifies it on later runs.
  9. Effective-permission check: the agent's permissions on each project must equal the `Agent` allow-list. If REST can't show effective permissions (§8 D), report "verify in UI".
- **Output:** a drift table (`object | expected | actual | action`). Exit 0 when converged, 2 on drift it refuses to fix.
- **`just yt-bootstrap *ARGS`:** depends on `venv-sync` (PyYAML). `--dry-run` is safe to run anywhere; a non-dry run is operator-only (R9.1).

### 4.7 Outside-console steps (runbook checklist; operator)

| # | Where | Step |
|---|---|---|
| C1 | Cloudflare Zero Trust | Self-hosted Access app `youtrack.yoonnation.com`: Google + OTP, MFA, Allow = the operator's email (the second person's is added by §4.9 item 6 if they join). **Then** tunnel public hostname `youtrack` → `http://traefik:80` with **Protect with Access** (team name, this app's AUD). |
| C2 | Cloudflare Zero Trust | OIDC SaaS app "YouTrack": redirect URI from YouTrack's OIDC module screen, scopes `openid email profile`, Allow = the same emails as C1. Note the client ID/secret, issuer, and whether `email_verified` is sent. |
| C3 | Cloudflare Zero Trust | Service token `gitlab-youtrack-hooks` (1 year, expiry alert on). Path app `youtrack.yoonnation.com/<measured webhook path>`: **Service Auth**, Include = token, Require = GitLab IP ranges. Add its AUD to C1's Protect-with-Access list. |
| ~~C4a~~ | — | Dropped (DEC-004): split DNS to `192.168.1.111` stays dropped; LAN uses a hosts entry. |
| C4c | CT 111 (docker_host) + Tailscale admin + Hub | Tailscale container, a generic tagged device (`tag:ct111`, hostname not `youtrack`; userspace networking, persistent state volume, auth key from the vault) hosting the Tailscale Service `svc:youtrack` and serving `https://youtrack.comet-wrasse.ts.net` to Traefik's youtrack route (DEC-009), whose rule gains that Host (DEC-007). Hub lists the URL as a service URL; C2 gains it as a second redirect URL if C2 exists, otherwise the deferred OIDC gate adds it (DEC-011). C4c does not need OIDC. The `youtrack-headers` and `internal-allowlist` middlewares stay on the route. |
| C4b | Tailscale admin | Returns as D15 (DEC-007): the tailnet ACL/grant for the youtrack node, so a tailnet member (including the second person, if they join) reaches only that node. |
| C5 | YouTrack wizard + admin | Through `https://youtrack.yoonnation.com`: confirm the base URL; **Create Admin Username** `yoonda` (display name David, email = the Access email so the first OIDC login links to it; login, password and TOTP recovery codes to the vault); guest **off**; statistics **off**; **Free Plan**; enrol TOTP. Then check that *Update Info* shows the update check on, and that JetBrains AI is off. |
| C6 | YouTrack admin | OIDC module (C2 values, attribute mapping incl. email-verified, *User creation* **off**). Hub registration **off**, throttling **on**, email verification **off**, SMTP left **disabled**. No separate human account: `yoonda` from C5 is the operator's (DEC-008). The second person's is created by §4.9 item 6 if they join. Set "2FA Required" on no group (DEC-017). |
| C7 | YouTrack admin | Mint per-client `agent` tokens and put them straight into each client's secret store. The runbook's register holds names only. |
| C8 | GitLab.com + YouTrack | PAT for the operator. VCS integration LUMO ↔ `lumologic/lumologic` (attach-only, branch refs on). Read the webhook URL. Add the C3 headers to the hook. Run *Import commits* once. Link integration on the project or group. |
| C9 | PVE | **Deferred** (Appendix G): the vzdump storage, job and hookscript. |
| C10 | Uptime-Kuma | Liveness `http://192.168.1.112:8080/` (or `/api/config?fields=version` if that's unauthenticated). **Access-guard** `https://youtrack.yoonnation.com/` expects a 30x to `cloudflareaccess.com` (no follow). The backup keyword and vzdump monitors are deferred (Appendix G). |

### 4.7a Restore-drill VM
**Deferred** to the backup phase (Appendix G.2).

### 4.8 `just` recipes
- `play-youtrack *ARGS`: `ansible-playbook site.yml --limit youtrack {{ARGS}}`. Upgrades use `just play-youtrack -e youtrack_allow_upgrade=true`.
- `yt-bootstrap *ARGS: venv-sync`: `python scripts/youtrack_bootstrap.py {{ARGS}}`.

### 4.9 Runbook: `docs/runbooks/youtrack.md` (guarded sections)
1. Architecture and gates, including that `play-youtrack` becomes gated after go-live.
2. First install (tofu → inventory → play → CT 111 route → C1–C7 → bootstrap → C8–C10).
3. Upgrade (backup now → bump pin → `just play-youtrack -e youtrack_allow_upgrade=true` → verify; rollback = restore into the old pin).
4. Restore (§3.4; move aside, never delete first). This is the rollback path for a failed upgrade. A monthly check of *Administration > Database Backup* stands in for alerting until the deferred backup phase. The restore drill is deferred (Appendix G).
5. Token rotation: the GitLab PAT (every integration; also after any possible archive exposure), the Cloudflare service token (+ webhook headers), agent tokens (revoke/mint), the bootstrap session token (mint, use, delete).
6. Add a project. **Add the second person** (run only if they join, at any time, before or after go-live):
   1. their email in the C1 and C2 Allow policies
   2. (if they join the tailnet, which the phone app needs) an invite plus the C4b grant limited to the youtrack node
   3. their YouTrack account (Access email, random discarded password)
   4. their login added to the bootstrap `humans` list, then an operator-run `just yt-bootstrap`
   5. the phone app over the tailnet at `https://youtrack.comet-wrasse.ts.net` (it cannot pass Access, DEC-012)
   6. verify their OIDC login on the LAN and off-LAN

   Seats go from 2 to 3.
7. Break-glass: Cloudflare down → the hosts entry `youtrack.yoonnation.com → 192.168.1.111` on a LAN machine, then the `yoonda` admin + TOTP form.
8. Firewall rollback: **stop YouTrack first**, then stage 0.
9. Troubleshooting:
   - webhook auto-disabled (40 failures) → *Import commits* + re-enable
   - live updates stalling (Traefik timeouts)
   - each monitor DOWN
   - disk full
   - Access-guard red (fail-open)
10. Go-live checklist (§2.10).

## 5. Data models

### 5.1 Tofu entries
- `local.youtrack`: `map(object({ node = string, vm_id = number, ip_cidr = string, cores = number, memory_mb = number, disk_gb = number }))`, with exactly one key, `youtrack-pve`.
- Variable: `youtrack_firewall_stage` (0|1, default 1). The drill map and its variables are deferred (Appendix G).

### 5.2 Role defaults (`roles/youtrack/defaults/main.yml`)

| Variable | Value | Notes |
|---|---|---|
| `youtrack_image` | `jetbrains/youtrack:2026.2.19840@sha256:3415da56…498a` | Single pin; a guard requires both the tag and the digest |
| `youtrack_root` | `/srv/youtrack` | |
| `youtrack_uid` / `youtrack_gid` | `13001` | |
| `youtrack_base_url` | `https://youtrack.yoonnation.com` | Must equal the Traefik `Host()` |
| `youtrack_listen_port` | `8080` | Must equal the firewall dport and `docker_host_youtrack_url` |
| `youtrack_jvm_options` | `[-Ddisable.configuration.wizard.on.upgrade=true, -Djetbrains.hub.auth.login.throttling.enabled=true]` | Rendered as `-J…` |
| `youtrack_stop_grace` | `60s` | |
| `youtrack_allow_upgrade` | `false` | Command line only |
| `youtrack_upgrade_backup_max_age_min` | `60` | |
| `vm_harden_needrestart_exclude` | `[docker, containerd]` | Passed to `vm_harden` |

### 5.3 Compose service (rendered)
```yaml
services:
  youtrack:
    image: "{{ youtrack_image }}"
    container_name: youtrack
    restart: unless-stopped
    stop_grace_period: 60s
    ports: ["8080:8080"]
    volumes:
      - /srv/youtrack/data:/opt/youtrack/data
      - /srv/youtrack/conf:/opt/youtrack/conf
      - /srv/youtrack/logs:/opt/youtrack/logs
      - /srv/youtrack/backups:/opt/youtrack/backups
    logging: { driver: json-file, options: { max-size: "10m", max-file: "3" } }
```

### 5.4 Bootstrap declaration (`ansible/group_vars/youtrack/vars.yml`)
```yaml
youtrack_bootstrap:
  backup: { cron: "0 0 2 * * ?", keep: 7, format: TAR_GZ }
  groups:
    humans: { members: [<operator-login>] }   # match-only; append the second login if they join
    agents: { members: [agent] }
  roles:
    Agent:
      base: Contributor
      remove: [Delete Issue, Delete Attachment, Delete Issue Comment]
      assert_absent: [Apply Commands Silently]
      add: [Update Article]
    Agent Directory:
      permissions: [Read User Basic]
  users:
    agent: { full_name: "Agent (bot)" }
  projects:
    HOMELAB: { name: Homelab, team: [humans], epics_board: true }
    LUMO: { name: Lumologic, team: [humans], epics_board: true }
  assignments:
    - { role: Agent, group: agents, projects: [HOMELAB, LUMO] }
    - { role: Agent Directory, group: agents, global: true }
```
One space after each colon: the gate's `yaml[colons]` rule rejects aligned values.

### 5.5 Secrets and where they live
- **YouTrack's database**, and therefore **every archive** (and any vzdump of the deferred phase), contains:
  - the GitLab PAT (`api` scope on the operator's whole GitLab account)
  - the Cloudflare OIDC client secret
  - every user's credentials

  Archives stay 13001-owned on VM 112. A by-hand copy taken off the VM before a risky change goes into a root-only location and is deleted afterwards (vzdump and drill handling: Appendix G). A suspected archive exposure triggers PAT and OIDC-secret rotation (runbook §5).
- **Vault** (`group_vars/all/vault.yml`): the admin `yoonda`'s login, password and TOTP recovery codes. They aren't rendered anywhere. There's no agent password and no monitoring token.
- **Never stored:** the bootstrap admin token (a session token, deleted after use), the `agent` password.
- **Held only in their consoles or client secret stores:** the GitLab PAT, the Cloudflare OIDC secret and service token, agent tokens.

### 5.6 YouTrack objects and seats
- **Seats:** `yoonda` (operator and break-glass admin) and `agent` = **2 of 10**; 3 if the second person joins. `humans` has 1 member (2).
- **Groups:** `humans` (1, or 2 if the second person joins), `agents` (1).
- **Projects:** HOMELAB, LUMO (team `humans`).
- **Boards:** "HOMELAB Epics", "LUMO Epics".

## 6. Error handling and failure modes

| Failure | Detection | Handling |
|---|---|---|
| Access app deleted or mistyped (fail-open risk) | Access-guard monitor red (200 instead of a 30x) | `cloudflared` Protect-with-Access returns 403 meanwhile. Recreate the app. |
| Cloudflare/OIDC outage or misconfig | Login loop or error at Cloudflare | Break-glass with the LAN hosts entry (runbook §7). |
| Free plan lacks OIDC SaaS apps | C2 isn't offered | Fallback R3.2 (Google module). |
| Webhook blocked (Access 302/403, expired service token, path mismatch) | GitLab *Recent events* non-2xx; hook auto-disabled after 4, permanently after 40 | Cloudflare token-expiry alert. Fix, then GitLab "Test" to re-enable, then *Import commits*. If headers don't survive: fallback `webHooksBaseUrl`. |
| GitLab PAT expired | Expiry emails at 60/30/7 d | Rotation runbook (R4.3). |
| Backup missing, corrupt or failing | **Not alerted** while alerting is deferred. The upgrade guard catches it at upgrade time; the runbook's monthly check of *Database Backup* catches it otherwise | Check `backups/`, disk, the Quartz cron; trigger a backup (UI/API). |
| Disk full on VM 112 | Liveness monitor; YouTrack errors | Grow the disk (gated tofu + guest resize); lower `filesToKeep`. |
| Upgrade breaks the instance | Readiness wait fails; app errors | Restore into the **old** pin (§3.4; move aside, remove `.deployed-image`). |
| Pin edited by accident, reverted, or downgraded | `upgrade_guard.yml` fails **before** rendering or stopping | Bump deliberately with `youtrack_allow_upgrade=true` after a fresh, verified backup. Decreases are always refused. |
| Container left stopped (failed play after configure) | `run.yml` sees not-Running | Starts it on the next play. |
| configure lost by a restore | Stamp in `conf/` gone, or `youtrack.jvmoptions` missing | `configure.yml` re-applies on the next play. |
| Unplanned dockerd restart by needrestart | n/a (prevented) | `vm_harden_needrestart_exclude`. |
| Firewall mis-rule | Traefik 502 / SSH refused | **Stop YouTrack**, then `youtrack_firewall_stage=0` (gated), fix, then stage 1. |
| YouTrack calls its own base URL (resolves to Cloudflare) | Feature errors (§8 D) | If needed: `/etc/hosts` on VM 112 → `.111` would need a `.111:443` egress rule. That is a security trade-off to decide then, not by default. |
| Bootstrap meets an unexpected object | Drift report, exit 2 | The operator decides in the UI; the script never deletes. |
| VM 112 disk lost or VM deleted | Liveness monitor | **Unrecoverable** while backups are deferred, because every archive is on that disk (§8 E). |

## 7. Testing strategy

### 7.1 Offline gate (`just test`), written test-first
- **`test_youtrack_tofu_shape.py`:**
  - the map key, vmid, address and size
  - the module arguments
  - the renamed precondition **and its `moved` block**, covering all three modules
  - outputs
  - firewall resource **names** (distinct from the runner's), all eight options, and rule **cells pinned by identity** (DNS ACCEPT before the RFC1918 DROPs, link-local present, no `.111` egress)
  - stage gating, and no pve-wide firewall resource
- **Runner guards narrowed** (`test_gitlab_runner_firewall_shape.py`, `test_gitlab_runner_tofu_shape.py`): each claim keeps its polarity, scoped to the runner's resources and file. Repo-wide pve-switch claims stay repo-wide.
- **`test_vm_harden_shape.py`:** drop-in lines, `sshd -t` validation, cloud-init removal, the password lock, and the needrestart list rendering. **`test_gitlab_runner_role_shape.py` changes only in plan Step 10.**
- **`test_youtrack_role_shape.py`:**
  - **task order** dirs → upgrade_guard → compose → configure → run
  - the image has tag + digest
  - dirs 13001/0750, no ACL
  - compose: grace 60s, bounded logs
  - the configure stamp **inside `conf/`**, plus the jvmoptions-missing trigger
  - `run.yml` requires `State.Running`
  - the guard refuses a decrease and requires age + `tar -tzf` + no partial file
  - no `docker stop` without `-t 60`
  - all variables in role defaults
  - **cross-file equalities**: base-URL host = Traefik `Host()`, listen port = firewall dport = `docker_host_youtrack_url` port, VM IP = tofu `ip_cidr`
- **Unit test:** `upgrade_guard` logic (version compare): equal → pass, older → fail, newer without allow → fail
- **`test_youtrack_bootstrap.py`** against an in-process fake YouTrack (`http.server`):
  - the expected first-run POSTs
  - **zero POSTs on the second run**
  - never a DELETE
  - a missing human login → exit 2 and no create
  - `agents` never added to a project team
  - the agent password never written to stdout
  - `CHANGEME` or an empty token refused before any request
  - `--dry-run` writes nothing
- **Extended:** `test_traefik_config_shape.py` (§4.5); `test_gen_inventory_shape.py` (the youtrack group with fallback); `test_ansible_layout_shape.py`; `test_justfile_shape.py` (`*ARGS`, `venv-sync` dependency).
- **`test_youtrack_runbook_shape.py`:** the §4.9 sections and the key commands; no literal `perm:` token anywhere in the repo.
- **Mutation discipline:** every guard goes red against an artifact mutated so its claim is false. Mutants are restored from copied snapshots, never with `git checkout`.

### 7.2 Live verification (maps to §2.10)
- **Build:** two `play-youtrack` runs → `changed=0`. *License Details* shows Free. *Update Info* is present. AI is off.
- **Exposure, from an off-LAN client:**
  - `curl -I` → a redirect to Access
  - the webhook path without a token → 403, and with the token from a non-GitLab IP → 403
  - `curl -6` to the WAN address → nothing
  - from a LAN host other than .111: `nc 192.168.1.112 8080` is filtered
  - from VM 112: `curl https://192.168.1.111` fails (egress), and the WAN-IP hairpin is measured
- **Fail-closed drill:** temporarily remove the youtrack Access app → the guard monitor goes red, and the tunnel returns 403 (not YouTrack). Then restore it.
- **Identity:** OIDC for the operator from all three paths. Break-glass with the Cloudflare team domain blocked. The phone app over the tailnet at `https://youtrack.comet-wrasse.ts.net` (gate 1484; it cannot pass Access, DEC-012). The second person's checks are the last step of §4.9 item 6, run only if they join.
- **Agents:** MCP `create_issue`, `update_issue`, `create_article`, `update_article`. DELETE on a **throwaway** issue → 403. History shows `agent`.
- **GitLab:** a `LUMO-n` commit and MR attach. The disable→enable header test. The rotation rehearsal.
- **Backups (L0):** the first archive exists after 02:00. Record `tar -tzf | head`, its file mode, and whether it is written atomically (§8 D3). The deferred phase's live checks are in Appendix G.

## 8. Appendices

### A. Technology choices

| Choice | Pros | Cons |
|---|---|---|
| Official Docker image | The only supported install since 2025.1; upgrades are a tag swap | Published ports bypass in-VM ufw, so the PVE firewall is used instead |
| VM (`dev_vm`) over LXC | Reuses VM 120's path; isolation; vzdump | No bind-mount to `/tank`; more RAM |
| File-provider Traefik route | Matches the Plex pattern; hot reload | Touches the large CT 111 guard file |
| Cloudflare Access as OIDC IdP + Protect with Access | One identity/policy; fail-closed at origin | Depends on Cloudflare; free-plan availability Unverified |
| PVE VM firewall, no LAN egress | Tamper-proof from inside; no lateral path into CT 111 | IP-based egress can't name CDN hosts |
| Pull-based health (node-exporter textfile + keyword), **deferred** (Appendix G) | No credential or egress on VM 112; reusable by Prometheus later | Adds node-exporter and a 9100 in-rule |
| Python REST bootstrap | No young dependencies; testable with a fake server | Our code to maintain |

### B. Research findings that shaped the design (summary)
- **License:** the free plan is 10 users + 3 agents, with no expiry. **Bots count as users.** A trial ends in admin-only lock.
- **Upgrades:** the base URL is baked into hooks, OAuth and MCP. Upgrades are forward-only, and restore is wizard-only (confirmed).
- **Traefik:** `security-headers` sets DENY, and YouTrack needs SAMEORIGIN (confirmed: DENY causes periodic logouts).
- **GitLab:** webhooks only. On GitLab.com Free, a PAT only (≤365 d). The webhook path `/api/vcsHooksReceiver/gitlab/<id>` comes from JetBrains' tracker. Hooks are auto-disabled after 4 failures and permanently after 40 (confirmed).
- **MCP:** built in at `/mcp`. Tokens are all-or-nothing per account. `--header` must come last in `claude mcp add` (confirmed).
- **OIDC:** matches existing accounts by email, and 2FA applies only to password logins (confirmed).
- **YouTrack CVEs:** 96 in 2026, 3 of them critical **pre-auth**; none in CISA KEV.
- **Repo:**
  - `/tank` is RAID0 over USB.
  - There is no Alertmanager.
  - The tunnel enters at `http://traefik:80`, and `internal-allowlist` admits the cloudflared hop via `172.16.0.0/12`. Hence Protect with Access.
  - The runner firewall resources have generic names, and the runner guards scan every root `*.tf`.
  - `ansible.posix` isn't vendored.

### C. Alternatives considered (not adopted)
- **Exposure:** internal-only; a public webhook host (kept as the fallback); fully public.
- **Identity:** local + TOTP; Google module (fallback); GitLab OIDC.
- **GitLab:** links only; VCS later; a bot user; commit commands; GitHub for HOMELAB.
- **Agents:** hybrid OAuth + bot; a bot per agent; agents as humans; CI/off-LAN; global Observer; agents in project teams.
- **Backups:** host pull + restic → B2; VM restic → B2 (offsite deferred).
- **Email:** Gmail; a transactional provider.
- **VM:** copied hardening; bigger; no egress limits.
- **Config:** UI only; the OpenTofu provider `elcait/youtrack`.
- **Template:** Scrum.
- **Version:** 19766. AI on.
- **Rejected at review:**
  - the push heartbeat with a `.111:443` egress exception (a lateral path into CT 111)
  - the admin token in `mise.local.toml` (exported to every shell)
  - a backups ACL (needs the unvendored `ansible.posix`; widens who can read the DB)
  - `qmrestore` onto the bridge (a duplicate `.112`)

### D. Unverified items (measured in the eval, written back to research)
1. The webhook URL path and events on 2026.2; whether the custom hook headers survive disable→enable.
2. Whether the Zero Trust Free plan includes OIDC SaaS apps; whether Cloudflare sends `email_verified`; the first OIDC login linking to the pre-created account.
3. Archive contents (Hub DB? `conf/`?), the file mode, **whether writes are atomic** (temp name + rename?), and how `backupStatus` reads during a backup.
4. (Measured 2026-11-18: wizard state -> 404 `InstallerServletDispatcher`; after setup -> 200 `{"version":"2026.2"}` without auth, so the version is public.) `/api/config?fields=version` without auth, **in wizard state** (Step 2) and after setup.
5. Live updates (SSE) through Traefik's 60 s `readTimeout`.
6. (Measured 2026-11-18: no. Through the Cloudflare edge, the app's unauthenticated `GET /api/config` and Hub's `/hub/api/rest/oauth2/auth` and `/token` all answer 302 to the team domain, and the app sends neither the Access cookie nor `CF-Access-*` headers. The phone app moves to the ts.net node, DEC-012.) The phone app through Cloudflare Access, off-LAN (OIDC browser flow).
7. (Measured 2026-11-18: no; the Free license shows no date.) Whether the Free key carries a "valid until" date.
8. (Partly measured 2026-11-18: "Create Admin Username" was not used in the wizard; the admin login is editable afterwards and was renamed in place, one account. The Hub base-URL list is read in the ts.net gate, DEC-007.) Whether the wizard registers extra Hub base URLs; whether "Create Admin Username" renames or adds an account.
9. (Measured 2026-11-18: yes, a project created without `template` has Type with Epic; `swimlaneSettings` is writable on board create when the field is referenced by id (the custom field's id), not by name; effective permissions are not readable over REST, so they stay a UI check.) REST: project creation without `template` = the Default template (Type includes Epic); writable `swimlaneSettings`; effective-permission read-back.
10. (Measured 2026-11-18: yes, each project's team is assigned **Contributor** in that project automatically, and the project leader also gets Project Admin. Contributor includes Delete Issue, so `agents` must never be in a team.) Whether project-team membership grants a role on 2026.2 (and which one).
11. (Measured 2026-11-18: yes, one call is accepted; the role uses a single call.) Whether `configure` accepts `--base-url` and `-J` options in one call; whether `disable.configuration.wizard.on.upgrade` affects a fresh install's wizard.
12. Throttling scope (per login or per IP) and how the `-J` flag and the UI toggle interact.
13. Whether YouTrack calls its own base URL from VM 112.
14. WAN-IP hairpin from VM 112; IPv6 reachability of CT 111's published ports from the WAN.
15. The tailnet ACL/grant for the youtrack node (DEC-007, C4b): which tagged identities reach it. No subnet route is involved.

### E. Accepted risks
- **Backups deferred; live may start on L0 alone** (user directive, 2026-11-17).
  - The only copies are the 7 in-app archives on VM 112's own disk, so a VM-disk loss or a deleted VM loses everything.
  - A failing backup isn't alerted (no email; alerting deferred). The upgrade guard catches it only at upgrade time.
  - The restore procedure is untested until the deferred drill.
  - Mitigations until the backup phase: the runbook's monthly check of *Database Backup*, and a by-hand copy of the newest archive off the VM before any risky change.
  - Adding the Appendix G phase later is purely additive.
- **No email** (Q10). Every alert depends on Uptime-Kuma, whose notification channel is Unverified, so DOWN may show only on its dashboard. It also shares CT 111 with Traefik.
- **No disk encryption** (Q11). Archives hold the whole DB plus the GitLab PAT and the OIDC secret (§5.5).
- **The password-SSH window** on VM 112 between `tofu apply` and the first converged play, from the LAN only (runner precedent).
- **The webhook path is internet-reachable** for service-token holders from GitLab's IP ranges, then authenticated by YouTrack's hook secret.
- **Observer-level reads are not granted**, but `Agent` still reads all of HOMELAB and LUMO.

### F. Review log (2026-11-17, revisions 2–3)
Four fresh-context reviewers. Every finding below was verified against the files or vendor docs before being applied.

| Source | Finding | Resolution |
|---|---|---|
| Security | Tunnel path fails open if an Access app is deleted (`internal-allowlist` admits 172.16/12) | Protect with Access at `cloudflared` + Access-guard monitor (R2.1, R7.7) |
| Security | Team membership + global Observer undo the no-delete role and grant read on every project | `agents` out of project teams; `Agent Directory` global role; effective-permission check; delete probe on a throwaway issue (R5.2, X3) |
| Security, traceability | Drill VM can't install Docker under DNS-only egress, and fails before hardening, exposing password SSH | Staged drill firewall (`build` → `locked`), ingress only from `drill_admin_cidr` (§4.7a) |
| Security, traceability | Upgrade guard bypassable (missing container), ordered after render/configure, accepts half-written archives, lets a downgrade through | `.deployed-image` stamp, version compare, integrity + in-progress checks, runs first (R1.6, §4.4) |
| Security | The `.111:443` heartbeat egress opens CT 111's internal services to VM 112 | Pull model via node-exporter textfile; the egress rule is removed (R2.6, R7.4) |
| Traceability, security, fact-check | Heartbeat alerts about 52 h late; Uptime-Kuma retries delay DOWN | 10-min keyword poll, Retries 0, ≤ 27 h (R7.4) |
| Traceability, fact-check, security | Configure stamp outside `conf/` survives a restore; a stopped container looks converged | Stamp inside `conf/` + jvmoptions check; `State.Running` (§4.4) |
| Security | Secrets reach: the DB holds the PAT and OIDC secret; the ACL; laptop copies; the token exported by mise; the agent password printed; the token in shell history | §5.5 corrected; no ACL; streamed copies; session token entered per run; discarded agent password; secret-store MCP config (R8.3, R5.1, R5.4) |
| Security | Hub password form bypasses Cloudflare MFA; break-glass lockout | The second person gets a discarded password; one admin account `yoonda` with TOTP + throttling (DEC-008); `agents` without 2FA (DEC-017), scoped tokens only; throttling scope in §8 D |
| Security | Firewall rollback exposes YouTrack; link-local missing | The rollback runbook stops YouTrack first; `169.254/16` DROP (R2.6) |
| Security | Tailnet access may give the second person more than YouTrack | No subnet route: the ts.net node is the only tailnet path, limited by the D15 grant (R2.2, DEC-007) |
| Security | needrestart can restart dockerd | `vm_harden_needrestart_exclude` (§4.3) |
| Security | vzdump has no alert and weak retention | Hookscript push monitor; keep-monthly 2; dedicated 0700 storage (R7.2) |
| Repo fit | Runner firewall guards red on any new firewall file | Guards narrowed to their subject, polarity kept (§4.1) |
| Repo fit | Firewall resource names would collide | Distinct `youtrack*` names; all eight options pinned (§4.1) |
| Repo fit | `just play-youtrack -e …` / `yt-bootstrap --dry-run` fail | `*ARGS` recipes; `venv-sync` dependency (§4.8) |
| Repo fit, traceability | Precondition rename destroys/creates in the plan | `moved {}` block + guard re-point (§4.1) |
| Repo fit | Runner refactor isn't `changed=0` as written | `vm_harden` new for VM 112 first; runner adoption late with a `--check --diff` proof (§4.3) |
| Repo fit | `ansible.posix.acl` not vendored | ACL dropped (R1.3) |
| Repo fit, traceability | Drill hosts get no vars; phantom drill host | Role defaults; drill group without fallback (§4.2, §4.4) |
| Repo fit | Aligned YAML fails `yaml[colons]` | §5.4 fixed |
| Repo fit | Missing `docker_restart_handler_state: started` | Added (R1.2) |
| Traceability | Humans never added to `humans` | Match-only membership in the bootstrap (R8.2) |
| Traceability | Update check/AI/SMTP/email-verification not set anywhere | C5/C6 + X1 |
| Traceability | Non-dry-run bootstrap ungated; prints the password | Operator-only (R9.1); password discarded |
| Traceability | Second-person ordering vs X2; C4 bundled | Ordering note §2.10; C4a/C4b split |
| Traceability | X3 lacks an article update; X4 lacks MRs; no Import-commits catch-up | Added (X3, X4, C8) |
| Traceability | R2.7/R7.6 unsourced; R5.2 vs Observer mismatch | Sources labelled; R5.2 reconciled |
| Fact-check | Contributor lacks Apply Commands Silently | Asserted absent, not removed (R5.2) |
| Fact-check | Swimlanes likely writable; "no template" means default settings | §4.6 steps 6, 8; §8 D9 |
| User (rev 3) | "Actually, let's defer backups". Follow-ups: keep YouTrack's built-in daily backup; go-live may happen without the deferred work | R7.1 stays. R7.2–R7.4, the drill (§4.7a), C9, the backup monitors in C10, the 9100 rule, `health.yml` and the drill tofu, inventory, recipe and tests move to Appendix G. X5 becomes L0-only. §3.4, §6 and §8 E are updated |
| User (after review) | "Second person may never join — don't block on it, simply plan for it" | No step, exit criterion or go-live condition depends on them. Policies, group and seats are sized to take them later. Onboarding is the guarded runbook procedure §4.9 item 6 (§1, R2.1, R2.2, R3.1, §2.10, C1, C2, C6, §5.4, §5.6) |
| User (DEC-008, 2026-11-18) | One account for the operator instead of an obscure-named admin plus a separate human | `yoonda` is the wizard admin, daily OIDC login and break-glass (strong password + TOTP + throttling); accepted cost: the everyday session is full admin. Seats 2 of 10. |
| User (DEC-012, 2026-11-18) | The phone app cannot authenticate through Cloudflare Access (D6 measured) | The phone app uses the ts.net node (C4c); gate 1484 is un-deferred. R2.2, X2, §3.1, §4.9 item 6, §7 and §8 D6 re-pointed. Rejected: the Cloudflare One Client (one VPN at a time on phones, so no Tailscale beside it), a Bypass on `/api` and `/hub/api` (internet-facing token endpoint) |
| User (2026-11-18) | The tailnet's DNS name was changed from `taile69cf7.ts.net` to `comet-wrasse.ts.net` | Every ts.net URL re-pointed to `youtrack.comet-wrasse.ts.net` (one variable, `docker_host_youtrack_tsnet_host`); Hub's YouTrack service gains the new base URL. The Service name `svc:youtrack` and its address are unchanged |
| User (DEC-015, 2026-11-19) | The operator deleted HOMELAB and rebuilt LUMO from the kanban template (2026-11-18 05:05–05:12Z) | LUMO only: the bootstrap config drops HOMELAB; an existing board on the project with Type: Epic swimlanes counts as the Epics board; the Step 6 demo runs in LUMO. Earlier HOMELAB mentions in this document are historical. |
| Measured (DEC-016, 2026-11-19) | `agent` had no Hub identity (ringId null), so no token could be minted for it | The bootstrap session token needs scopes YouTrack **and YouTrack Administration**; without the latter Hub refuses YouTrack's forward of the user create while YouTrack answers 200. The bootstrap now checks the token reaches Hub and refuses a managed user with ringId null. |
| Measured (DEC-017, 2026-11-19) | `agent` reached `/mcp` only with a token scoped to YouTrack **and** YouTrack Administration, and only after "2FA Required" was cleared from `agents` | C6 no longer puts 2FA Required on `agents` (a required, unenrolled second factor strips the bot to profile-updateSelf). Agent tokens carry both scopes; scope only narrows a token, and `agent` holds no admin role. |

### G. Deferred: backup phase (designed, not scheduled)
The user deferred backups after review (2026-11-17): "Actually, let's defer backups". YouTrack's built-in daily archive (R7.1) stays in scope. Everything below is kept as designed at revision 2, so a later backup phase can pick it up as a plan of its own. None of it is a go-live condition.

**Pieces this phase would add back** to the main design:
- **R2.6:** in-rule `9100/tcp` from `192.168.1.111`.
- **§4.4:** task 6 `health.yml` (node-exporter + `youtrack-backup-check` timer, skipped on drill hosts) and its role defaults: `youtrack_backup_max_age_h: 26`, `youtrack_backup_check_period: 1h`, `youtrack_drill: false`, a drill `-J-Djetbrains.youtrack.dumbMode=true`, and a drill base URL `http://<ip>:8080`.
- **§4.1, §4.2, §4.8:**
  - `local.youtrack_drill` (empty in the tree), its module, output and firewall resources
  - variables `youtrack_drill_stage`, `drill_admin_cidr`
  - an inventory group with no fallback
  - `play-youtrack-drill *ARGS`
- **§4.7 console steps:**
  - C9: the PVE storage, the vzdump job, the hookscript
  - C10 additions: the keyword monitor on `:9100/metrics` (10 min, Retries 0), the `youtrack-vzdump` push monitor (8 d)
- **§7 tests:** the check-script unit tests, drill guards, and health shape checks.
- **X5:** monitors green and one restore drill with RTO recorded.
- **Optional offsite** (research `backup-restore.md`): host pull + restic → B2. It's additive.

#### G.1 Requirements as designed (formerly R7.2–R7.4)
- **R7.2 L1:** a weekly Proxmox `vzdump` of VM 112 (snapshot, guest-agent fsfreeze, after 02:00).
  - It goes to a **dedicated 0700 directory storage** on `/tank`, outside the Plex bind-mount trees.
  - Retention: keep-last 2 + keep-monthly 2.
  - A PVE vzdump hookscript pushes an Uptime-Kuma push monitor `youtrack-vzdump` (8 d) on success.

  [Q9, revised]
- **R7.3** **No offsite copy** (accepted risk, §8 E). [Q9]
- **R7.4 Backup health (pull):** an hourly systemd timer on VM 112 runs `youtrack-backup-check`. It writes node-exporter textfile metrics: `youtrack_backup_ok` (1 only if the newest archive is under 26 h old, passes `tar -tzf`, is not still being written, and free disk is at least 2× its size) and `youtrack_backup_newest_age_seconds`.
  - Uptime-Kuma on CT 111 polls `http://192.168.1.112:9100/metrics` with an HTTP-keyword monitor for `youtrack_backup_ok 1` (interval 10 min, **Retries 0**).
  - DOWN comes within about 1 h of the check failing, so at most about 27 h after the last good archive.
  - VM 112 holds no monitoring credential and needs no egress to CT 111.
  - Invariant: monitor interval ≤ timer period ≪ max age.

  [Q10, revised]

#### G.2 Restore-drill VM as designed (formerly §4.7a)
- **Tofu:**
  - `local.youtrack_drill` is **empty in the committed tree**. For a drill the operator adds one entry (e.g. `youtrack-drill`, vmid 119, `192.168.1.119/24`, same size) and sets `drill_admin_cidr` (the operator box `/32`; required by validation whenever the map isn't empty).
  - The drill's firewall resources (`*.youtrack_drill*`) are staged by `youtrack_drill_stage`:
    - **`build`:** egress like VM 112 (internet yes, LAN no), so `common`, Docker and the image pull work.
    - **`locked`:** egress DNS only.
    - In both stages: in `22/8080` only from `drill_admin_cidr`, so neither the template's password SSH nor the restored copy is ever open to the LAN.
- **Ansible:** group `youtrack_drill` (`youtrack_drill: true`) gives:
  - base URL `http://<drill-ip>:8080`
  - `-J-Djetbrains.youtrack.dumbMode=true` (no notifications or hook updates; VCS API calls and the update check are stopped by the `locked` egress instead)
  - no `health.yml`
- **Procedure:**
  1. Add the entry and apply in `build`.
  2. `just play-youtrack-drill` (runs `common` and `vm_harden` to completion).
  3. Switch to `locked` and apply.
  4. Stream the archive VM 112 → drill (`ssh 112 sudo cat <archive> | ssh drill sudo tee …`), so nothing lands on the laptop.
  5. Wizard restore. Checks. Record the time.
  6. Remove the entry and apply: the drill VM is destroyed.
- **Guards:** the map is empty in the tree; the `locked` stage has no internet egress; ingress comes only from `drill_admin_cidr`; the drill group renders no hosts when the map is empty.

#### G.3 Full backup data flow as designed (formerly §3.4)

```mermaid
flowchart LR
  YT["YouTrack"] -- "02:00 daily, keep 7" --> BK["/srv/youtrack/backups/*.tar.gz"]
  BK --> HC{"hourly check:<br/>newest < 26 h, tar -tzf ok,<br/>not being written, disk ≥ 2× size"}
  HC -- yes --> M1["youtrack_backup_ok 1"]
  HC -- no --> M0["youtrack_backup_ok 0"]
  M1 --> NE["node-exporter :9100"]
  M0 --> NE
  NE -- "poll every 10 min, keyword" --> UK["Uptime-Kuma"]
  VM["VM 112 disk"] -- "weekly vzdump after 02:00" --> T[("/tank 0700 dir, keep-last 2 + monthly 2")]
  T -- "hookscript push" --> UK
  subgraph Restore["Restore (drill VM, or VM 112 itself)"]
    R1["stop YouTrack; MOVE data/ and conf/ aside; remove .deployed-image"] --> R2["stream archive into backups/ (13001)"]
    R2 --> R3["run same-or-newer tag; wizard: Upgrade → select backup"]
    R3 --> R4["play re-applies configure (stamp lives in conf/, so it's gone)"]
    R4 --> R5["verify, then delete the moved-aside copies"]
  end
  BK -. "ssh sudo cat | ssh sudo tee" .-> R2
  T -. "qmrestore --unique, NIC link_down, new vmid only" .-> R1
```
