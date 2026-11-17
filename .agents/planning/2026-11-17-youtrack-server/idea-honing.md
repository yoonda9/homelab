# Idea Honing — YouTrack Server

Requirements clarification, one question at a time. Source: [rough-idea.md](rough-idea.md).

## Q1. How should YouTrack be exposed beyond the LAN? (research decision D1)

Exposure decides which clients can reach `https://youtrack.yoonnation.com` and which can't (research: `research/exposure-auth-mail.md` §2, `research/reverse-proxy.md` §C6):
- GitLab.com's VCS integration only works through webhooks. YouTrack must be reachable from the internet, with no polling fallback; the only fallback is a manual "Import commits" button or a CI job inside the LAN.
- The YouTrack mobile app can't get through a Cloudflare Access login; over Tailscale it should work, but without push notifications (Unverified).
- claude.ai's hosted connector needs `/mcp` reachable from the public internet. Claude Code works from the LAN/tailnet, or off-LAN with a Cloudflare service token.

Options:
- **(A) Internal only:** LAN + Tailscale; Traefik `internal-allowlist`. No GitLab webhooks; GitLab's own link integration still turns issue IDs into links. Smallest attack surface.
- **(D) Tunnel + Access for browsers:** today's dashboard pattern, with both users' emails in a new `youtrack` Access app, plus Tailscale for phones and Claude Code. No GitLab webhooks.
- **(D+) D, plus path-scoped Service Auth Access apps:** one for the GitLab webhook path (service token in custom webhook headers + GitLab's IP ranges), optionally one for `/mcp` (Claude Code off-LAN). It needs a manual header step on the YouTrack-made webhook, and whether that header survives is Unverified. *(research recommendation)*
- **(C) Separate public webhook host:** `-Djetbrains.youtrack.webHooksBaseUrl=https://yt-hooks.yoonnation.com` → Plex-style public :443 router limited to the webhook path and GitLab's IPs; the main host stays as in A/D.
- **(B) Fully public, like Plex:** everything works, including push and cloud connectors, but YouTrack's own login, REST and `/mcp` face the internet.

**Answer:** **(D+)**, Cloudflare tunnel + Access for browsers, plus Tailscale.
- Browsers off-LAN go through a new per-host `youtrack` Access app (Google SSO + MFA). Both users' emails go in its Allow policy, following the repo rule of creating the Access app before publishing the ingress.
- Phones (YouTrack app) and Claude Code use Tailscale, through the split-DNS override → `192.168.1.111`.
- GitLab.com webhooks get their own path-scoped **Service Auth** Access app: a service token in custom webhook headers plus GitLab.com's source IP ranges. This app is built only if the GitLab VCS integration is wanted (Q2).
- An optional Service Auth app for `/mcp` (Claude Code off-LAN without Tailscale) is deferred to the agent-access question.
- Not adopted: (A) internal-only, (C) a separate public webhook host, (B) fully public. Fallback if the manual webhook-header step doesn't survive YouTrack re-creating the hook: (C).

## Q2. How much GitLab linking do you want? (research decision D2)

There are two separate integrations (research: `research/gitlab-integration.md`):
- **GitLab → YouTrack links** (GitLab project/group *Settings > Integrations > YouTrack*): GitLab turns `ABC-12` in commits, MRs and comments into links to YouTrack. It needs no inbound access and is free on GitLab.com. Group Owners can set it as a group default.
- **YouTrack VCS integration**: commits and MRs attach to the issues they mention, can run commit-message commands (`#ABC-12 Fixed`) as the email-matched human, and branch names link. It needs the Q1 webhook path, a GitLab **personal access token** (on GitLab.com Free; ≤365 days, rotated by hand per repository), and Maintainer role on each repo. There's one integration per repository; there's no group-level option.

Options: links only · links + VCS integration from day one of the eval · links now, VCS integration later (after the eval has proven the base).

**Answer:** **Both integrations, from day one of the evaluation.**
- GitLab's YouTrack link integration (issue IDs → `https://youtrack.yoonnation.com/issue/:id`), set as a group default where a group exists.
- YouTrack's VCS integration per repository, with the Q1 Service Auth webhook path built in the first wave.
- The eval must prove all of these before go-live: the real webhook URL, the custom-header step (and whether it survives the hook being re-created), commit/MR attachment, and the token rotation procedure.
- Not adopted: links now with VCS later, or links only.

## Q3. Whose GitLab token does the YouTrack VCS integration use?

On GitLab.com, project and group access tokens need Premium/Ultimate. On Free, the only option is a **personal access token** (scopes `api`, `read_user`, `read_repository`). Its owner must be Maintainer on each linked repo, it lasts at most 365 days, and it's replaced by hand in each YouTrack integration. Options:
- the operator's own GitLab.com account (simplest; integration actions appear as you; expiry emails go to you)
- a dedicated GitLab.com bot user (decoupled from a person; counts toward Free's 5-user limit in a private top-level namespace)
- a project/group access token (only if the namespace is Premium/Ultimate)

**Answer:** **The operator's own GitLab.com personal access token** (`api`, `read_user`, `read_repository`, expiry ≤ 365 days).
- It's entered in each YouTrack VCS integration through the UI (there's no public API for that).
- The rotation runbook covers the yearly replacement in every integration. GitLab's 60/30/7-day expiry emails go to the operator.
- A vault copy is optional, because no automation consumes it.
- Not adopted: a dedicated GitLab bot user, or project/group tokens (the namespace is not Premium).

## Q4. Should commit messages be able to run YouTrack commands?

With a command-applying processing scheme, a line like `#ABC-12 Fixed` changes the issue. It runs **as the YouTrack user whose email matches the commit author**, and only if that user is in the integration's Committers group. Claude Code commits carry the human's git identity, so an agent-written `#ABC-12 Fixed` acts as that human. Options:
- **Add commits, ignore commands:** commits and MRs attach and nothing changes state. Agents and humans change state through the UI, MCP or REST.
- **Apply commands:** the Committers group holds the 2 humans. Commit messages can move issues, which is convenient, and agent commits can too.

**Answer:** **Attach only, no commands.** Processing scheme: "Add commits, ignore commands".
- Commits and MRs attach to the issues they mention (commit message, branch name, MR title/description).
- Nothing in git changes issue state. State changes go through the UI, MCP or REST, so an agent's commit message can never move an issue as a human.
- A Committers group isn't needed for commands. Revisit after the eval if commands are missed.
- Not adopted: apply commands, with the 2 humans in the Committers group.

## Q5. How do the two humans sign in to YouTrack? (research decision D3)

Off-LAN browsers already pass Cloudflare Access (Google SSO + MFA) before reaching YouTrack; on the LAN or tailnet they reach YouTrack's own login directly. YouTrack's built-in Hub offers (research: `research/exposure-auth-mail.md` §3):
- **Local accounts + required TOTP 2FA** for All Users. Self-registration off, guest off, password strength Good+, login throttling on (default off).
- **Google sign-in module**, the same identity Access uses: restrict it to the two emails and turn user creation off. YouTrack doesn't ask its own 2FA for external-module logins, so Google's MFA is the factor.
- **GitLab via the OIDC module** (`openid email`, least privilege): GitLab becomes the identity source. It needs public emails on GitLab for matching (Unverified), and GitLab's own 2FA is the factor.
- Any of these keeps a local `admin` break-glass account with TOTP.

**Follow-up (user):** "Can we do a combination of the tunnel auth and one other non local?"
Checked on 2026-11-17 (sources in `research/exposure-auth-mail.md` §3.1):
- Cloudflare Access can be a generic **OIDC identity provider** (an "Access for SaaS" OIDC app with issuer/discovery, client ID and secret, `openid email profile groups`, optional PKCE, and Access Allow policies deciding who gets a token).
- YouTrack 2026.2's OIDC auth module accepts any generic OIDC provider by discovery URL, with claim mapping and a *User creation* toggle.
- YouTrack has no module that trusts proxy headers (`Cf-Access-Jwt-Assertion`), so pure edge-only auth isn't possible.

**Answer:** **Cloudflare Access is YouTrack's identity provider**, through YouTrack's OIDC module pointed at a Cloudflare Access OIDC app.
- One identity (Google + MFA, through Cloudflare) and one allow list (both users' emails) cover both the tunnel gate and YouTrack's login, on and off the LAN. Off-LAN, the existing Access session makes YouTrack's login nearly silent.
- Both user accounts are created in advance, OIDC *User creation* is off, and accounts match on the `email` claim.
- YouTrack defers 2FA to the external provider. MFA is enforced in Cloudflare/Google.
- **Break-glass:** the local `admin` account, with a password and TOTP, kept for when Cloudflare is down or misconfigured. Self-registration and guest are off.
- **Unverified:** whether the Zero Trust Free plan includes OIDC SaaS apps. **Fallback:** YouTrack's Google sign-in module, limited to the two emails.
- Not adopted: local accounts + TOTP as the primary login; the Google module as the primary login; GitLab OIDC.

## Q6. Does the second person join the tailnet, or use YouTrack only through Cloudflare Access?

With Q5, both people sign in through Cloudflare from anywhere, so a browser works without Tailscale. Tailscale adds two things:
- the **YouTrack phone app**, which can't pass Cloudflare Access; push still won't work, because push needs a public server (Unverified)
- direct LAN-speed access that skips the tunnel

Tailscale's free Personal plan (up to 6 users) is for **non-commercial use**; commercial use needs a paid plan. The split-DNS override for `youtrack.yoonnation.com` is set per tailnet.

**Follow-up (user):** "How insecure is it to skip tailscale and expose directly?"
Answered with NVD data (`research/exposure-auth-mail.md`, the CVE addendum):
- Human logins would stay strong either way, because Q5 routes them through Cloudflare OIDC.
- What direct exposure adds is *unauthenticated reachability of YouTrack's own code*. YouTrack had 96 CVEs published in 2026 so far, 3 of them **critical and pre-auth**: an auth bypass to admin (10.0), unauthenticated backup download (9.1), and Helpdesk account takeover (9.8). None are in CISA KEV yet.
- Public exposure would mean patching faster than exploitation, with images pinned by hand. That isn't worth the native app, push notifications and the claude.ai connector for two people.

**Answer:** **The second person joins the tailnet.**
- Both humans use the YouTrack phone app over Tailscale, through the split-DNS override `youtrack.yoonnation.com` → `192.168.1.111`. There's no push, which needs public exposure.
- The use is **non-commercial**, so the free Tailscale Personal plan applies.
- Browsers keep using Cloudflare Access off-LAN. Both users' emails are in the `youtrack` Access policy and in the Q5 OIDC app policy.
- **No direct public exposure.** YouTrack is never reachable from the internet without either a Cloudflare Access login, a Cloudflare service token (+ GitLab IPs), or tailnet membership.
- Not adopted: browser-only through Access for the second user; direct public exposure.

## Q7. Which YouTrack account do AI agents act as? (research decision D4)

The built-in MCP server (`/mcp`) and the REST API act as whichever account owns the token or OAuth login. A permanent token is all-or-nothing for its account and never expires. **Every separate bot account takes one of the 10 free seats.** The MCP tools can create and update issues, comments, links and KB articles, and log work; none of them delete (research: `research/api-and-mcp.md` §7.4). Options:
- **Shared `agent` bot** (1 seat): a custom role cloned from Contributor with no delete, no admin and no silent commands, assigned per project. Each client (laptop Claude Code, CI, …) gets its own named token, so revoking one doesn't affect the others. Changes show as `agent`.
- **One bot per agent** (1 seat each): per-agent attribution, at the cost of seats.
- **Agents as the human** (OAuth through Claude Code's `/mcp` login): no seat, but agent and human changes look the same, and the agent has the human's full rights.
- **Hybrid:** OAuth-as-human for interactive Claude Code sessions, plus the shared bot for unattended jobs.

**Answer:** **One shared `agent` bot account (1 seat), with a named permanent token per client.**
- **Role:** a custom role cloned from Contributor, minus Delete Issue, Delete Attachment, Delete Issue Comment and Apply Commands Silently, plus Update Article for KB work. It's assigned only on the chosen projects, plus Read User Basic globally (MCP needs it). It never gets Update Project, Low-level Admin or the app-content permissions.
- **Tokens:** an admin mints one token per client (e.g. `laptop-claude-code`, `ci`). Revoking one leaves the others working. Tokens never expire, so rotation is policy; the runbook names the revocation steps.
- The bot's password is random and vaulted, and nobody logs in as it interactively.
- Agent changes appear as `agent`, apart from the humans.
- Seat budget: 2 humans + `admin` + `agent` = 4 of 10.
- Not adopted: hybrid OAuth-as-human + bot, one bot per agent, or agents acting as the human.

## Q8. Where will agents connect to YouTrack from?

Claude Code on a laptop on the tailnet reaches `/mcp` directly. Other places need more:
- **CI jobs on the homelab runner (VM 120):** its Proxmox firewall **drops egress to 192.168.1.0/24** (gate 2506), so a job can't reach Traefik at .111. It needs either a narrow firewall exception (VM 120 → .111:443), or to go out through the Cloudflare tunnel with a service token (a Service Auth Access app on `/mcp` and/or `/api`).
- **Off-tailnet machines** (a cloud VM, GitLab.com's hosted runners) need that Service Auth app.
- **claude.ai's hosted connector** is ruled out by Q6, because it would need public exposure.

**Answer:** **Tailnet machines only.**
- Agents (Claude Code on the two humans' laptops) reach `https://youtrack.yoonnation.com/mcp` and `/api` over Tailscale, through Traefik's `internal-allowlist`.
- No `/mcp` or `/api` Service Auth Access app, and no change to VM 120's firewall.
- CI or off-tailnet agent access is a later, separate change if a real need appears. Both paths are documented in research (`api-and-mcp.md` §7.2, `exposure-auth-mail.md` §1.4).
- Not adopted: homelab CI (a VM 120 → .111:443 exception), or off-tailnet hosts (a Service Auth app on `/mcp` and `/api`).

## Q9. Where do backup copies go, and which machine runs the copy job? (research decision D5)

Facts (research: `research/backup-restore.md`):
- YouTrack's daily in-app TAR.GZ archive is the only supported backup. It sits on VM 112's own disk.
- `/tank` is RAID0 over USB, so it can hold an on-site copy but never the last one.
- The **`pve` host is not managed by Ansible today**; host-level changes are manual runbooks.
- A copy job that pulls from VM 112 keeps a compromised VM from deleting its own history. A job running on VM 112 puts offsite credentials on the VM.

Options:
- **(a) Host pulls:** a `pve` timer pulls archives + `conf/` over a read-only SSH key into `/tank` (30 days), and restic on `pve` copies them to Backblaze B2 (new account, ~$0 at this size). The strongest isolation, but it brings the hypervisor into automation: either a new Ansible `pve` play (a new operator gate) or a manual runbook install.
- **(b) VM pushes:** restic on VM 112 sends archives + `conf/` straight to B2, configured by the `youtrack` role. A weekly Proxmox `vzdump` of VM 112 to `/tank`, set up in the PVE GUI per a runbook, is the on-site layer. All automation stays in the VM's role. The B2 credentials live on the VM, so restricting the key or Object Lock is needed to protect history (Unverified).
- **(c) On-site only:** the in-app archive + a weekly `vzdump` to `/tank`. No offsite copy; a fire, theft or DAS failure loses everything.

**Answer:** **(c) On-site only.**
- **L0:** YouTrack's in-app TAR.GZ backup, daily (Quartz `0 0 2 * * ?`, keep 7), on VM 112's disk. `conf/` comes back from Ansible-driven `configure` after any restore.
- **L1:** a weekly Proxmox `vzdump` of VM 112 (snapshot mode, guest-agent fsfreeze) to a `/tank`-backed PVE storage, scheduled after the in-app backup so each image also carries the latest archive. It's set up in the PVE GUI per a runbook; Ansible doesn't manage `pve`.
- **Accepted risk:** no offsite copy. A fire, theft, power surge or failure of the RAID0 USB DAS (which holds L1) together with VM 112's `local-lvm` disk loses everything. The design records this risk and leaves offsite (host pull + restic → B2, or VM-side restic) as a later, additive option.
- Not adopted: (a) host pull + restic to B2; (b) VM-side restic to B2 + vzdump.

## Q10. Should YouTrack send email, and through what? (research decision D6)

With Q5, people log in through Cloudflare, so YouTrack's own password-reset and verification emails matter only for the break-glass `admin`. What email still buys:
- **backup-failure notices**, which with Q9's on-site-only layout and **no Alertmanager** in the repo are the main way a failing backup gets noticed
- @mention and starred-issue notifications for the 2 people (the in-app notification centre works without email)

Options (research: `research/exposure-auth-mail.md` §4):
- **Dedicated Gmail account + app password:** `smtp.gmail.com:587`, no DNS work, sent from that Gmail address. Use a new account, never a personal one.
- **A transactional provider** (Resend / Brevo / Cloudflare Email Sending) sending as `@yoonnation.com`: SPF/DKIM/DMARC records added by hand in Cloudflare DNS.
- **No email:** in-app notifications only. Backup failures then need another signal, such as an Uptime-Kuma push heartbeat from VM 112.

**Answer:** **No email.** YouTrack's SMTP stays disabled.
- Notifications are in-app only (the notification centre, @mentions, starred issues).
- **Backup monitoring instead:** a systemd timer on VM 112 checks that the newest archive in `backups/` is younger than about 26 h and passes `tar -tzf`. Only then does it push an **Uptime-Kuma push monitor** on CT 111, which goes DOWN when pushes stop. That means one Uptime-Kuma monitor (UI) and an egress exception VM 112 → Traefik `192.168.1.111:443` for the push URL.
- **Unverified:** whether Uptime-Kuma has a notification channel configured. Without one, DOWN shows only on its dashboard.
- **Consequences:**
  - The break-glass `admin` has no email reset; its password + TOTP recovery codes are kept in the vault.
  - Hub email verification stays off.
  - YouTrack's own backup-failure email isn't available.
- Not adopted: a dedicated Gmail + app password, or a transactional provider on `@yoonnation.com`.

## Q11. VM 112 baseline: size, storage, firewall, hardening (research decision D7)

Proposed baseline, from the research and the runner VM 120 pattern:
- **Size:** 2 vCPU / 4 GB RAM / 40 GB disk on `local-lvm`. YouTrack needs ≥2 CPUs and ≥1.5 GB; default heap 1 GB, which can grow itself; the image is ~2.2 GB compressed, two images during an upgrade, 7 local archives.
- **Data path:** `/srv/youtrack/{data,conf,logs,backups}`, owned by 13001, mode 750.
- **Proxmox VM firewall** (runner pattern, tofu-managed):
  - inbound `8080` only from `.111` (Traefik), SSH from the LAN
  - egress: internet allowed; RFC1918/link-local denied except router DNS and `.111:443` (the Uptime-Kuma push)
- **Hardening:** pull the runner's `harden.yml` out into a shared role used by both VMs (key-only SSH, cloud-init password drop-in removed, admin password locked). Proof: `just play-runner` reports no changes afterwards.
- **No disk encryption.** Threat model: physical access to the home server is out of scope.

**Answer:** **Accept the baseline as proposed.**
- **VM:** vmid 112, `192.168.1.112/24` (the operator confirms the address is free and outside the DHCP pool), 2 vCPU / 4 GB / 40 GB on `local-lvm`, through `dev_vm` with operator keys and a static IP. All values are variables in a `locals` entry.
- **Data:** `/srv/youtrack/{data,conf,logs,backups}`, owner 13001:13001, mode 750.
- **Proxmox VM firewall** in tofu, following the `gitlab_runner_firewall.tf` pattern:
  - inbound `8080/tcp` only from `192.168.1.111`, SSH from `192.168.1.0/24`
  - egress: internet allowed; `10/8`, `172.16/12`, `192.168.0.0/16`, link-local and the tailnet range denied, except router DNS and `192.168.1.111:443` (the Uptime-Kuma push)
  - IPv6 handled as on the runner
- **Hardening:** the runner's `harden.yml` moves into a shared role applied to both VMs. Proof that it changes nothing: `just play-runner` reports no changes on VM 120 (operator gate).
- **No disk encryption** (accepted threat model: physical access is out of scope).
- Not adopted: copying the hardening steps, a bigger VM, or no egress limits.

## Q12. How much of YouTrack's in-app setup should be scripted? (research decision D8)

The eval install *is* the live install, so in-app configuration never has to move between instances; backups carry it. Scripting buys a reviewable baseline, a drift check, and a faster rebuild if the instance is ever recreated instead of restored. REST covers most settings but **not** the GitLab VCS integration, OAuth/OIDC clients or tokens (research: `research/config-as-code.md`). Options:
- **A small idempotent REST bootstrap** (`just yt-bootstrap`, Python in `scripts/` with a shape guard, declared YAML in the repo; GET by name, POST only on difference, never DELETE) for the backup schedule, groups, the custom agent role, the `agent` bot user and team membership, and projects from a template. Everything else is a UI runbook checklist.
- **UI only:** every setting by hand, following a runbook checklist; nothing scripted.
- **OpenTofu provider `elcait/youtrack`:** 28 resources, fits `tofu/`, but 6 months old with one maintainer.

**Answer:** **A small idempotent REST bootstrap plus a UI runbook checklist.**
- `just yt-bootstrap` runs a Python script under `scripts/`, guarded by a `scripts/test_*.py` shape test.
- It reads declared YAML in the repo, looks objects up by natural key (`shortName`, `name`, `login`), POSTs only on a difference, never DELETEs, and prints a drift report with a non-zero exit on unexpected drift.
- **Scope:** the backup schedule, groups, the custom agent role and its assignments, the `agent` bot user and its project-team membership, and projects from a template (plus any extra Type values or fields). Its admin token comes from the vault.
- **UI checklist (runbook):** the wizard (base URL, admin, guest off), Free Plan activation, the OIDC auth module (Cloudflare), agent token minting, the GitLab VCS integration and PAT, board tweaks.
- Not adopted: UI only; the OpenTofu provider `elcait/youtrack` (on the watch list).

## Q13. Which project template should the bootstrap use for Epics?

Epics in YouTrack are an issue Type (`Epic`), joined to children by the built-in Subtask link and shown on a board with Epic swimlanes (research: `research/config-as-code.md` §8.2):
- **Scrum template:** Types Epic / User Story / Task / Bug; two boards (a "Project Management" board with Epic swimlanes, and a "Development" board with sprints, story points and ideal days); the Scrum workflow. Epic-ready out of the box.
- **Default template + one Epics board:** Types already include Epic (alongside Bug, Feature, Task, …), with no boards or sprints. The bootstrap adds one Kanban-style board with Epic swimlanes. Lighter, with no sprint ceremony.
- **Kanban template:** has no Type field and no Epics. Not a fit.

**Answer:** **Default template + one Epics board.**
- The bootstrap creates each project from the Default template; its `Type` set already includes `Epic`.
- It adds one board per project (Kanban-style, no sprints) whose swimlanes are issues with `Type: Epic`. Children attach through the built-in **Subtask** link (`parent for` / `subtask of`).
- Board column fine-tuning is a UI step, because the REST entity marks column settings read-only.
- Not adopted: the Scrum template (two boards, sprints, story points).

## Q14. Which projects does the bootstrap create first?

Project keys must be ALL-CAPS: GitLab's link integration ignores keys that start lowercase or with a digit. The key is permanent in practice, because it's in every issue ID (`HOMELAB-12`). Candidates: a project for this homelab repo, one per GitLab.com repo the team works in (e.g. lumologic/lumologic), or a throwaway sandbox for the evaluation.

**Answer:** **HOMELAB + LUMO**, both from the Default template with an Epics board (Q13), and both used for real work from the first day of the evaluation.
- **LUMO** ↔ GitLab.com `lumologic/lumologic`: the GitLab-side YouTrack link integration plus YouTrack's VCS integration, attach-only (Q2–Q4).
- **HOMELAB:** this repo's origin is **GitHub** (`github.com/yoonda9/homelab`), not GitLab.com. Follow-up answer: **no VCS link for HOMELAB**. It's a planning-only project with no GitHub integration and no GitHub webhook path.
- More projects are a line added to the bootstrap YAML.
- Not adopted: HOMELAB only; a sandbox project first; a GitHub integration for HOMELAB.

## Q15. Which version, and should the optional extras be on? (research decisions D9, D10)

- **Version pin:** `2026.2.19840` (released 2026-11-16; newer than every 2026 critical fix) or `2026.2.19766` (2026-11-09; a week of soak). Pinned by tag + digest either way; there's no `latest` tag.
- **JetBrains AI Assistant:** sends issue/article text to JetBrains' LLM providers and needs outbound internet and a CA-signed cert (the LE wildcard qualifies). Free weekly credits.
- **Daily update check:** VM 112 contacts JetBrains once a day and shows new builds in *Server Configuration > Update Info*. It's the only in-product signal that a security release exists, which matters given 2026's CVE rate.
- **Anonymous usage statistics:** a wizard checkbox. The research notes disagree on its default: the wizard page says on, the `statistics-upload` parameter says `false`. Either way it's set explicitly in the wizard.

**Answer:** **`jetbrains/youtrack:2026.2.19840@sha256:3415da5636d31531cb6878306aabb2ecd11a922d5c2f3c3188ac77095a22498a`**; daily update check **on**; JetBrains AI **off**; usage statistics **off** (set explicitly in the wizard).
- The pin is an Ansible variable, bumped deliberately through the upgrade runbook (backup first, 60 s graceful stop, forward-only).
- Egress for the update check is allowed by the Q11 "internet yes" policy.
- Not adopted: AI on; pinning 2026.2.19766.

## Q16. What has to be true before the evaluation counts as passed and YouTrack goes live?

Proposed exit criteria. Go-live is a decision, not a migration, because HOMELAB and LUMO are real from day one.
1. **Build:** VM 112 exists; two consecutive `just play-youtrack` runs succeed and the second changes nothing; `just test` is green; base URL `https://youtrack.yoonnation.com`; Free Plan active, never a trial.
2. **Access:**
   - both people sign in through Cloudflare OIDC on the LAN, the tailnet and off-LAN (Access)
   - the break-glass `admin` + TOTP works
   - the phone app works over Tailscale for both
   - from outside, YouTrack can't be reached without Access, a service token or the tailnet
3. **Agents:** Claude Code on a tailnet laptop uses `/mcp` with a bot token to create/update an issue and a KB article; a delete attempt is refused.
4. **GitLab:**
   - LUMO issue IDs render as links in GitLab
   - a commit mentioning `LUMO-n` attaches through the webhook → Service Auth path
   - the custom headers survive a YouTrack disable→enable (otherwise switch to fallback (C))
   - the PAT rotation steps have been run once
5. **Backups:**
   - a daily archive exists and the Uptime-Kuma push monitor is green
   - a weekly vzdump exists
   - **one restore drill** onto a throwaway, egress-blocked VM succeeds, with its duration recorded
6. **Runbook** `docs/runbooks/youtrack.md` covers install, upgrade, restore, token rotation (PAT, agent tokens), adding a project or user, and troubleshooting. It has a shape guard.
7. **Unverified items** from research are measured and written back: webhook URL, archive contents, `/api/config` without auth, and SSE through Traefik's 60 s `readTimeout`.

**Answer:** **All seven exit criteria, as proposed.**
- When they all hold, go-live is a decision: onboard the second person (Access/OIDC policy, tailnet, phone app) and declare YouTrack live.
- Nothing is migrated, because HOMELAB and LUMO have been real since day one.
- Not adopted: adding a minimum of two weeks' real use with an upgrade rehearsal; dropping the restore drill.

## Q17. Which steps must stop for the operator's go-ahead during implementation?

The runner project stopped before: `tofu apply`; any playbook run against a live host; anything touching CT 111 (Traefik, Uptime-Kuma, Prometheus); anything needing a token or a step in an outside console. This project adds:
- the Cloudflare Zero Trust steps (Access apps, the OIDC app, service token, tunnel ingress; Access before ingress)
- the Tailscale split-DNS override
- the GitLab steps (PAT, link integration, VCS integration, webhook headers)
- the YouTrack wizard
- the shared hardening role touching VM 120

VM 112 itself isn't live until go-live.

**Answer:** **The runner's gates, with VM 112 loose during the evaluation.** Stop for the operator's go-ahead before:
- any `tofu apply` (VM 112, its firewall)
- anything that touches **CT 111** (Traefik routers and middleware, Uptime-Kuma, any `docker_host` play)
- anything that touches **VM 120** (the shared hardening role's `just play-runner` proof)
- anything that needs a token or secret

During the evaluation, `just play-youtrack` (limited to VM 112) and in-VM checks can run **without asking**, because VM 112 isn't live. That ends at go-live. Outside-console steps are always the operator's: Cloudflare Zero Trust, Tailscale DNS, GitLab, the YouTrack wizard, the PVE vzdump job and the Uptime-Kuma monitor.
- Not adopted: gating every playbook run, including VM 112; gating only tofu and CT 111.

## Requirements checkpoint: assumptions stated and accepted (2026-11-17)

When asked whether requirements were complete, the user answered "Complete: write the design", accepting these stated assumptions:
- The hostname is `youtrack.yoonnation.com`.
- LAN browsers that aren't on Tailscale go through the tunnel and Access; there's no router DNS override (design R2.7).
- The operator confirms `192.168.1.112` is free and outside DHCP.
- If the Zero Trust Free plan lacks OIDC SaaS apps, the fallback is the Google sign-in module (design R3.2).

## Design-review revisions (2026-11-17)

Four fresh-context reviewers (traceability, repo fit, security/ops, vendor fact-check) checked the design. The user asked for their fixes to be applied. The answers above stay as given. These are the revisions to them, with the reason for each. Full log: design Appendix F.

- **Q5 (sign-in), extended:**
  - Break-glass uses a **non-default admin login** (wizard "Create Admin Username").
  - The two human accounts get random, discarded Hub passwords, so the password form is no route around Cloudflare MFA.
  - The `agents` group requires 2FA.
  - The tunnel hostname gets **Protect with Access** at `cloudflared`, plus an Access-guard monitor.

  Reason: the tunnel path fails open if an Access app is deleted, and password logins skipped MFA.
- **Q6 (second person on the tailnet), extended:** their tailnet access is limited by a grant to `192.168.1.111:443`. Reason: a subnet route under a default ACL would give them the whole /24.
- **Q7 (agent account), revised:**
  - The `agent` password is generated and **discarded**, not vaulted.
  - `agents` is **not** a project-team member.
  - The global read permission is a custom `Agent Directory` role (Read User Basic only), not Observer.

  Reason: team membership and Observer would undo the no-delete role and grant read on every project.
- **Q9 (backups), extended:**
  - vzdump goes to a dedicated 0700 storage on `/tank`, with keep-last 2 **+ keep-monthly 2**.
  - A PVE hookscript pushes a `youtrack-vzdump` monitor.

  Reason: vzdump had no failure signal, and two weekly copies could both postdate a slow compromise.
- **Q10 (no email → Uptime-Kuma), revised:** the backup signal is now **pulled**. VM 112 writes a node-exporter textfile metric, and Uptime-Kuma on CT 111 polls `:9100` for `youtrack_backup_ok 1` (10 min, Retries 0). The **push monitor and the `.111:443` egress exception are dropped.** Reasons: the egress exception gave a compromised VM 112 all of CT 111's internal web services (Prometheus, the Traefik API); and the push design alerted about 52 h late.
- **Q11 (VM baseline), revised:**
  - Egress has **no LAN exception except router DNS**; link-local is dropped explicitly.
  - Ingress adds `9100/tcp` from `.111`.
  - The runner adopts the shared `vm_harden` role last, in its own gated step, so the YouTrack milestone doesn't wait on a VM 120 gate.
  - Firewall rollback stops YouTrack first.
- **Q12 (bootstrap), revised twice:** the answer said the admin token "comes from the vault". The design moved it to `mise.local.toml` (approved at design review, choice 4). Review then showed that mise exports it into every shell in the worktree, loop shells included. **Final:** the token is never stored. It's minted per bootstrap session, passed to that one command (env or hidden prompt), and deleted afterwards. Non-dry-run bootstrap runs are operator-only.
- **Q15 (version/extras), clarified:** the upgrade guard compares against a `.deployed-image` stamp, refuses downgrades, and requires a fresh, `tar -tzf`-valid, non-partial archive.
- **Q16 (exit criteria), clarified:**
  - The second person's onboarding happens during the eval, because X2 requires both people. Go-live is the declaration only.
  - X3 adds a KB article update and a delete probe on a throwaway issue.
  - X4 adds MRs.
  - The conditional upgrade rehearsal added to the plan's last step was removed, because Q16 didn't adopt it.

## User directive after review (2026-11-17): the second person is optional

> "second person may not ever join - don't block on it, simply plan for it"

This supersedes the parts of Q1, Q5, Q6 and Q16 that assumed two people:
- No build step, exit criterion or go-live condition depends on the second person. X1–X7 are proven with the operator alone.
- Everything that holds their identity is sized to take them later without code changes:
  - the Access and OIDC Allow policies (email list)
  - the bootstrap `humans` list (match-only)
  - the seat budget: 3 now, 4 with them
  - the tailnet grant
- Q6's decision (they join the tailnet, limited to `192.168.1.111:443`) stands as the plan **for when** they join.
- Their onboarding is the guarded runbook procedure "Add the second person" (design §4.9 item 6), written in plan Step 11 and run only if they join.

## Confirmations (2026-11-17)

- The four design-review revisions listed in `summary.md` (the backup signal pulled instead of pushed with no `.111:443` egress; the bootstrap token never stored; vzdump keep-monthly 2 + hookscript; the agent account changes) are **confirmed** by the user ("1. ok").
- `192.168.1.112` is free and outside the router's DHCP pool: **confirmed** by the user ("2. confirmed"). This closes the checkpoint assumption above and the Step 1 precondition.

## User directive (2026-11-17): defer backups

> "Actually, let's defer backups"

Two follow-up questions settled the scope:
- **Should YouTrack's own built-in daily backup still be switched on?** → **"Keep built-in daily"**. YouTrack's in-app archive (daily at 02:00, keep 7, on VM 112's own disk) stays in scope. The bootstrap sets it, and the upgrade guard relies on it.
- **Should YouTrack be allowed to go live before the deferred backup work is done?** → **"Can go live without"**. Running live on the in-app archives alone is recorded as an accepted risk.

This supersedes Q9's L1 (weekly vzdump to `/tank`), the backup monitoring from Q10 and its design-review revisions (pull metric, vzdump hookscript, keep-monthly), and the restore drill in Q16's X5. They are kept, as designed, in design Appendix G for a later backup phase that will be planned on its own. X5 becomes "the in-app schedule is set and the first archive passes `tar -tzf`". Interim mitigations: a monthly check of *Database Backup*, and a by-hand off-VM copy before risky changes.
