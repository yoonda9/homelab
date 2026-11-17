# Summary: YouTrack Server on VM 112

Planning finished 2026-11-17 on branch `youtrack-eval`, using the Prompt-Driven Development SOP. The design and plan are at **revision 2**, after four fresh-context reviews (traceability, repo fit, security/ops, vendor fact-check); the log is in design Appendix F. Implementation has not started.

## Artifacts

```
.agents/planning/2026-11-17-youtrack-server/
├── rough-idea.md                 the idea as given + generated parameters
├── idea-honing.md                Q1–Q17, checkpoint assumptions, design-review revisions
├── research/                     README.md index + 9 topic notes (with addenda: Cloudflare OIDC, CVE record)
├── design/
│   └── detailed-design.md        rev 2: R1.1–R9.1, X1–X7, 4 diagrams, appendices A–F (F = review log)
├── implementation/
│   └── plan.md                   rev 2: 11 test-driven steps with a checklist and ⛔ operator gates
└── summary.md                    this file
```

## Design in brief

- **Platform:** `jetbrains/youtrack:2026.2.19840` (pinned by digest) in Docker on **VM 112** (`192.168.1.112`, host `youtrack-pve`, 2 vCPU / 4 GB / 40 GB).
  - Built by the repo's `dev_vm` → inventory → `--limit` play path and hardened by a new shared `vm_harden` role.
  - A Proxmox VM firewall admits `:8080` and `:9100` only from CT 111. VM 112 can reach the internet but **no LAN host** apart from router DNS.
- **Exposure:** never public.
  - Browsers come in through the Cloudflare tunnel + Access, which is enforced again at `cloudflared` (Protect with Access), so a deleted app fails closed.
  - Phones and Claude Code come in through Tailscale (a second person, if they ever join, is limited to `.111:443`).
  - GitLab.com webhooks get a single Service Auth path.
- **Identity:** Cloudflare Access is YouTrack's OIDC identity provider. The humans have no usable Hub password. Break-glass is a non-default admin login with TOTP.
- **Work model:** HOMELAB and LUMO (Default template + an Epics board each). LUMO ↔ `lumologic/lumologic` (links + attach-only VCS, commits and MRs). HOMELAB has no VCS link, because its repo is on GitHub.
- **Agents:** one `agent` bot (1 seat) with a no-delete role assigned directly on the projects (not via team membership), and a token per client from a secret store, over `/mcp` from the tailnet.
- **Operations:**
  - **Backups:** a daily in-app archive. Health is **pulled** by Uptime-Kuma from a node-exporter metric. A weekly vzdump goes to a 0700 `/tank` storage with its own monitor.
  - **Upgrades:** guarded by a `.deployed-image` stamp, with downgrades refused.
  - **In-app baseline:** a session-token, operator-run `just yt-bootstrap`.
  - No offsite copy and no email (accepted risks).
- **Seats:** 3 of 10 (4 if the second person joins).
- **Second person: optional.** They may never join, and nothing waits on them. Every policy, group and grant takes them later without code changes, and their onboarding is the guarded runbook procedure "Add the second person".

## Implementation approach

There are 11 steps. Each writes its guards first and proves them against mutants, and each ends in a demo:
1. VM 112 infrastructure + `vm_harden`
2. The container in wizard state, with guards
3. **The end-to-end milestone:** Traefik route, split DNS, wizard
4. Off-LAN access and OIDC identity (fail-closed drill)
5. REST bootstrap
6. Agents over MCP
7. Backup health and vzdump
8. GitLab webhook path, Import commits, PAT rotation
9. Staged restore-drill VM + one drill
10. VM 120 adopts `vm_harden`
11. Runbook (including the ready-to-run "Add the second person" procedure), measurements, and the exit review (operator only) that leads to the go-live decision

⛔ gates: tofu applies, CT 111, VM 120, the pve host, tokens (including every non-dry-run bootstrap) and outside-console steps. `play-youtrack` runs freely until go-live.

## Revisions to your answers made at design review (please confirm)

1. **Q10/Q11 backup signal:** pulled (node-exporter metric polled by Uptime-Kuma) instead of pushed. The `.111:443` egress exception is dropped, because it gave VM 112 a path into CT 111's internal services.
2. **Q12 bootstrap token:** never stored. It's a per-session token passed to one command, replacing both "vault" and the later "`mise.local.toml`", because mise exports it into every shell, loop shells included.
3. **Q9 vzdump retention:** keep-last 2 **+ keep-monthly 2**, plus a hookscript failure signal.
4. **Q7 agent account:** the password is discarded, there's no team membership, and a custom `Agent Directory` role replaces global Observer.

## Areas that may need refinement

1. **Webhook headers** may not survive YouTrack re-creating the hook. Fallback: `webHooksBaseUrl` + a public webhook host, via a design addendum (Step 8 decides).
2. **OIDC SaaS apps on the free plan** are Unverified. Fallback: the Google module (Step 4 decides).
3. **Traefik's 60 s `readTimeout`** vs live updates is measured in Step 11. Any change is a separate, gated CT 111 change.
4. **15 Unverified items** (design §8 D) are measured during the eval and written back.
5. **Accepted risks to revisit:** no offsite backup, no email (alerts depend on Uptime-Kuma's notification channel, which is Unverified).
6. **Stale runbook:** `docs/runbooks/cloudflare-access.md` Step B still says `https://traefik:443`, while the templates use `http://traefik:80`. Worth fixing separately.

## Next steps

1. Review the four revisions above, then `design/detailed-design.md` and `implementation/plan.md`.
2. Confirm `192.168.1.112` is free and outside the router's DHCP pool (needed at Step 1).
3. Commit the planning directory on `youtrack-eval`.
4. Start implementation with a Ralph loop. **You run it; the planning session doesn't.**
   - `ralph run --config ~/.ralph/workflows/pdd-to-code-assist.claude.yml --prompt "Implement .agents/planning/2026-11-17-youtrack-server/implementation/plan.md"`
   - or `ralph run -c ralph.yml -H builtin:pdd-to-code-assist -p "Implement .agents/planning/2026-11-17-youtrack-server/implementation/plan.md"`
   - or the shell function: `ralph-pdd "Implement .agents/planning/2026-11-17-youtrack-server/implementation/plan.md"`

   The loop files each ⛔ gate as a task and parks only when everything in its ready set is gated.
