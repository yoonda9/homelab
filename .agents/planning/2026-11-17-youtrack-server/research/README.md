# Research summary: YouTrack Server on VM 112

> **Superseded where it differs:** this index records research *before* requirements. The decisions, including several that differ from the "Target picture" and the recommendations below (no offsite backup, no email, pull-based health, no LAN egress), are in `../idea-honing.md` and `../design/detailed-design.md` (rev 2).

Completed 2026-11-17. There are eight topic notes in this directory, plus this index. Each claim in a note cites its source, and anything not confirmed from a primary source is marked **Unverified**. This page gathers what the design builds on, and lists the decisions the research raised, ranked by how much of the design each one decides.

| # | Note | One-line finding |
|---|---|---|
| 1 | [repo-conventions.md](repo-conventions.md) | VM 112 copies runner VM 120's shape: `dev_vm` with a static IP and keys, a gen_inventory group, a limit recipe, and geerlingguy.docker. The new work, and the operator gates, sit on CT 111. |
| 2 | [licensing-free-tier.md](licensing-free-tier.md) | The free plan covers 10 users and 3 agents, never expires, and is not an evaluation mode. **Bots count as users. Never start a trial.** |
| 3 | [install-and-upgrade.md](install-and-upgrade.md) | Docker is the only supported install (ZIP ended at 2025.1). Pin `jetbrains/youtrack:2026.2.19840@sha256:3415…498a`. Set the base URL before the first start. Upgrades are forward-only. |
| 4 | [reverse-proxy.md](reverse-proxy.md) | A dedicated hostname, which the wildcard cert already covers. **Repo `security-headers` sets DENY**, and YouTrack needs SAMEORIGIN, so it gets its own middleware. Traefik defaults cover the rest. |
| 5 | [backup-restore.md](backup-restore.md) | In-app TAR.GZ is the only supported backup. Restore only through the wizard. `conf/` is probably not in the archive. `/tank` is RAID0 over USB, so it can't be the last copy. The repo has **no Alertmanager**. |
| 6 | [gitlab-integration.md](gitlab-integration.md) | The VCS integration relies on **webhooks only**, so YouTrack must be reachable from the internet. On GitLab.com Free the token must be a PAT (≤365 d). The webhook path (from JetBrains' tracker) is `/api/vcsHooksReceiver/gitlab/<id>`. **Unverified** on 2026.2. |
| 7 | [api-and-mcp.md](api-and-mcp.md) | Built-in MCP at `/mcp`, with a Bearer permanent token or OAuth (CIMD). 23 tools, some of which write. A permanent token is all-or-nothing for its account. claude.ai needs public reachability. |
| 8 | [config-as-code.md](config-as-code.md) | Epics = `Type: Epic` + Subtask link + a swimlane board. The Scrum template sets all of that up in one call. REST covers most settings, but not VCS integrations or OAuth clients. No mature IaC tooling exists. |
| 9 | [exposure-auth-mail.md](exposure-auth-mail.md) | Access can carve out path-scoped Service Auth or Bypass apps. The mobile app needs Tailscale. 2FA can be enforced for all users. Login throttling is off by default. Gmail with an app password needs no DNS work. |

## Target picture the research converges on

```mermaid
flowchart TB
  subgraph People["2 humans + agents"]
    H["Browsers"]
    P["Phones (YouTrack app)"]
    CC["Claude Code<br/>MCP /mcp + REST"]
  end
  GL["GitLab.com<br/>webhooks 34.74.90.64/28, 34.74.226.0/24<br/>+ 'YouTrack' link integration (no inbound)"]
  subgraph Edge["Exposure layer (decision D1)"]
    ACC["Cloudflare Access<br/>SSO app + path-scoped Service Auth apps"]
    TSN["Tailscale split DNS → .111"]
  end
  subgraph CT111["CT 111 (operator gate)"]
    TR["Traefik: youtrack / youtrack-web routers<br/>youtrack-headers (SAMEORIGIN) · internal-allowlist"]
    UK["Uptime-Kuma push monitor"]
  end
  subgraph VM112["VM 112 · 192.168.1.112 · Ubuntu 26.04"]
    FW["PVE firewall: :8080 from .111 only;<br/>egress: internet yes, RFC1918 no"]
    YT["jetbrains/youtrack:2026.2.19840<br/>uid 13001 · :8080 · base URL https://youtrack.yoonnation.com"]
    D[("/srv/youtrack/{data,conf,logs,backups}")]
  end
  subgraph PVE["pve host"]
    PULL["pull timer → /tank (30 d)"]
    RS["restic → Backblaze B2"]
  end
  H --> ACC
  H --> TSN
  P --> TSN
  CC --> TSN
  CC -. off-LAN .-> ACC
  GL -. "only if D1 opens a path" .-> ACC
  ACC --> TR
  TSN --> TR
  TR --> FW --> YT --> D
  D -- "backups/ + conf/" --> PULL --> RS
  PULL -- heartbeat --> UK
```

## Settled by research (facts the design adopts, no decision needed)
- **Runtime:** the official Docker image, pinned by tag and digest. Host paths are bind-mounted and owned by 13001 with mode 750. Stops get a 60 s grace (`docker stop` alone risks corruption).
- **License:** activate the Free Plan in the wizard before creating users. Never start a Trial Subscription. The eval install becomes the live install, so nothing is ever migrated.
- **Base URL:** fixed at first `configure`, before the first start, and the first-run wizard is opened through the final hostname. Everything else (GitLab hooks, OAuth redirects, MCP clients, links) hangs off it.
- **Traefik:** a file-provider router and service pointing at `http://192.168.1.112:8080`. It uses a new `youtrack-headers` middleware (SAMEORIGIN + HSTS + XFP https) instead of `security-headers@file`. The wildcard cert needs no new issuance. Guards are extended in the same commit (`INTERNAL_SERVICES`, `EXPECTED_WEB_TWINS`, …).
- **Backups:** in-app TAR.GZ is the authoritative layer. Restore is a manual wizard pass, followed by re-applying `configure`. A restore drill on an egress-blocked staging VM is the only way to resolve the Unverified items (archive contents, `conf`).
- **Epics:** Scrum-template projects give Epic, User Story, Task and Bug, plus an Epic-swimlane board, out of the box. Project keys must be all-caps, or GitLab won't link them.
- **Agents:** MCP at `https://youtrack.yoonnation.com/mcp`. Claude Code connects with `claude mcp add --transport http --scope user youtrack <url> --header "Authorization: Bearer <token>"`, with the header last, or with OAuth. Permissions are the only real boundary: `?readOnlyTools=true` is a client convenience.
- **Commit commands** run as the human whose email matches the commit author, never as a bot.
- **Monitoring:** Prometheus alert rules fire nowhere (no Alertmanager). Staleness alerting goes through an Uptime-Kuma push monitor. Whether `/api/config` answers without auth (for a blackbox probe) is Unverified until we have an install.

## Decisions the research raised (ranked; input to requirements clarification)

| ID | Decision | Options (research recommendation in **bold**) | Drives |
|---|---|---|---|
| D1 | **Exposure model** | A internal-only (LAN + Tailscale) · D tunnel + Access (browsers) · **D+ = D plus path-scoped Service Auth apps for the GitLab webhook (and optionally `/mcp`)** · C public webhook-only router via `webHooksBaseUrl` · B fully public | GitLab linking, mobile, off-LAN agents, attack surface |
| D2 | **GitLab VCS integration** | a must or a nice-to-have? Is the GitLab namespace Free? Whose PAT (yearly rotation)? Commit commands on or off? The **GitLab-side link integration needs no inbound access**, so it is a cheap baseline | D1, runbook |
| D3 | **Identity and the second user** | **Local Hub accounts + enforced TOTP** · GitLab via OIDC (`openid email`) · GitLab module (`api` scope). Second user via Access policy, tailnet, or both (Tailscale's free tier is non-commercial only) | Access policy, onboarding |
| D4 | **Agent accounts** | **one shared bot (1 seat), custom no-delete role, a token per client** · a bot per agent · OAuth-as-human only. The CIMD toggle. A claude.ai connector (needs a public `/mcp`) | seats, D1 |
| D5 | **Backup layering** | RPO **24 h** or 12 h. **Pull to `/tank` + restic to B2 from pve** (new B2 account). Optional weekly vzdump. **A restore drill before go-live** | new pve-side automation, outside VM 112 |
| D6 | **Outbound mail** | **dedicated Gmail + app password (no DNS)** · Resend/Brevo/Cloudflare with SPF/DKIM/DMARC on `yoonnation.com` | password reset, backup-failure email |
| D7 | **VM shape and hardening** | size **2 vCPU / 4 GB / 40 GB** (estimate). Path **`/srv/youtrack`**. Backend firewall **PVE (runner pattern)** or DOCKER-USER. Egress **internet yes / RFC1918 no**. Disk encryption yes or no. Shared hardening role or a copied `harden.yml` | tofu + role |
| D8 | **Config-as-code scope** | **a small idempotent REST bootstrap (`just` recipe; backup schedule, groups/roles, bot user, Scrum projects) + a UI runbook checklist for the rest** · UI only · OpenTofu provider `elcait/youtrack` (too young) | scripts, guards |
| D9 | **Version pin** | **2026.2.19840** (released 2026-11-16) · 2026.2.19766 (a week of soak) | first install |
| D10 | **Optional extras** | JetBrains AI on or off (data leaves the host). Update check on or off. jmx_exporter vs a blackbox probe. Traefik `websecure` timeouts (**measure first**). Default TLS options (**leave as they are**) | egress, CT 111 |

## Unverified items that only an installed eval can settle
- The real GitLab webhook URL and its events, and whether hand-added custom headers survive YouTrack re-creating the hook.
- The archive's contents: Hub DB, and whether `conf/` is inside. File modes, and whether archives are written atomically.
- Whether the first wizard pre-fills the Free Plan or a trial key, and whether the free key has a date.
- Whether `/api/config` answers without auth. Whether `/mcp` can be turned off. Whether a rate limit exists.
- Whether the mobile app works over Tailscale and fails behind Access.
- Whether the 60 s `readTimeout` cuts live updates (SSE) through Traefik.

These become explicit verification tasks in the eval phase of the plan, not assumptions.
