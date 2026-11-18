# Summary: YouTrack Server on VM 112

Planning finished 2026-11-17 on branch `youtrack-eval`, using the Prompt-Driven Development SOP. The design and plan are at **revision 3**. Revision 2 followed four fresh-context reviews (traceability, repo fit, security/ops, vendor fact-check). Revision 3 makes the second person optional and **defers backups** beyond YouTrack's built-in daily archive. The log is in design Appendix F; the deferred backup designs are in Appendix G. Implementation has not started.

## Artifacts

```
.agents/planning/2026-11-17-youtrack-server/
├── rough-idea.md                 the idea as given + generated parameters
├── idea-honing.md                Q1–Q17, checkpoint assumptions, design-review revisions
├── research/                     README.md index + 9 topic notes (with addenda: Cloudflare OIDC, CVE record)
├── design/
│   └── detailed-design.md        rev 3: R1.1–R9.1, X1–X7, 4 diagrams, appendices A–G (F = review log, G = deferred backup phase)
├── implementation/
│   └── plan.md                   rev 3: 9 test-driven steps with a checklist and ⛔ operator gates
└── summary.md                    this file
```

## Design in brief

- **Platform:** `jetbrains/youtrack:2026.2.19840` (pinned by digest) in Docker on **VM 112** (`192.168.1.112`, host `youtrack-pve`, 2 vCPU / 4 GB / 40 GB).
  - Built by the repo's `dev_vm` → inventory → `--limit` play path and hardened by a new shared `vm_harden` role.
  - A Proxmox VM firewall admits `:8080` only from CT 111. VM 112 can reach the internet but **no LAN host** apart from router DNS.
- **Exposure:** never public.
  - Browsers come in through the Cloudflare tunnel + Access, which is enforced again at `cloudflared` (Protect with Access), so a deleted app fails closed.
  - Phones come in off-LAN through the Cloudflare tunnel + Access (the app's OIDC browser flow, measured in D6). Claude Code runs from a LAN machine that carries the hosts entry `192.168.1.111 youtrack.yoonnation.com`. There is no tailnet path (DEC-004).
  - GitLab.com webhooks get a single Service Auth path.
- **Identity:** Cloudflare Access is YouTrack's OIDC identity provider. The operator has one account, the `yoonda` admin (DEC-008): daily OIDC login and break-glass, with strong password + TOTP. A second person would get a discarded Hub password.
- **Work model:** HOMELAB and LUMO (Default template + an Epics board each). LUMO ↔ `lumologic/lumologic` (links + attach-only VCS, commits and MRs). HOMELAB has no VCS link, because its repo is on GitHub.
- **Agents:** one `agent` bot (1 seat) with a no-delete role assigned directly on the projects (not via team membership), and a token per client from a secret store, over `/mcp` from a LAN machine (no `/mcp` Access app, R2.4).
- **Operations:**
  - **Backups: deferred.** Only YouTrack's built-in daily archive runs (7 kept on VM 112's own disk). The vzdump to `/tank`, backup alerting and the restore drill are designed in Appendix G for a later phase. Go-live doesn't wait for them, and running live without an off-VM copy is an accepted risk.
  - **Monitoring:** Uptime-Kuma checks liveness (`:8080`) and that Access is still in front (Access-guard).
  - **Upgrades:** guarded by a `.deployed-image` stamp, with downgrades refused.
  - **In-app baseline:** a session-token, operator-run `just yt-bootstrap`.
  - No email (accepted risk).
- **Seats:** 2 of 10 (3 if the second person joins).
- **Second person: optional.** They may never join, and nothing waits on them. Every policy, group and grant takes them later without code changes, and their onboarding is the guarded runbook procedure "Add the second person".

## Implementation approach

There are 9 steps. Each writes its guards first and proves them against mutants, and each ends in a demo:
1. VM 112 infrastructure + `vm_harden`
2. The container in wizard state, with guards
3. **The end-to-end milestone:** Traefik route, split DNS, wizard
4. Off-LAN access and OIDC identity (fail-closed drill)
5. REST bootstrap
6. Agents over MCP
7. GitLab webhook path, Import commits, PAT rotation
8. VM 120 adopts `vm_harden`
9. Runbook (including the ready-to-run "Add the second person" procedure), measurements, and the exit review (operator only) that leads to the go-live decision

Deferred and not in the plan: the backup phase (Appendix G).

⛔ gates: tofu applies, CT 111, VM 120, the pve host, tokens (including every non-dry-run bootstrap) and outside-console steps. `play-youtrack` runs freely until go-live.

## Revisions to your answers made at design review (confirmed by the user, 2026-11-17)

1. **Q10/Q11 backup signal** (since deferred with the backup phase; the no-LAN-egress rule stays): pulled (node-exporter metric polled by Uptime-Kuma) instead of pushed. The `.111:443` egress exception is dropped, because it gave VM 112 a path into CT 111's internal services.
2. **Q12 bootstrap token:** never stored. It's a per-session token passed to one command, replacing both "vault" and the later "`mise.local.toml`", because mise exports it into every shell, loop shells included.
3. **Q9 vzdump retention:** keep-last 2 **+ keep-monthly 2**, plus a hookscript failure signal. (Since superseded: backups beyond the built-in archive are deferred, Appendix G.)
4. **Q7 agent account:** the password is discarded, there's no team membership, and a custom `Agent Directory` role replaces global Observer.

## Areas that may need refinement

1. **Webhook headers** may not survive YouTrack re-creating the hook. Fallback: `webHooksBaseUrl` + a public webhook host, via a design addendum (Step 8 decides).
2. **OIDC SaaS apps on the free plan** are Unverified. Fallback: the Google module (Step 4 decides).
3. **Traefik's 60 s `readTimeout`** vs live updates is measured in Step 11. Any change is a separate, gated CT 111 change.
4. **15 Unverified items** (design §8 D) are measured during the eval and written back.
5. **Accepted risks to revisit:**
   - **Backups deferred:** every archive is on VM 112's own disk, a failing backup isn't alerted, and restore is untested. Plan the Appendix G phase before relying on YouTrack for anything you can't lose.
   - **No email:** alerts depend on Uptime-Kuma's notification channel, which is Unverified.
6. **Stale runbook:** `docs/runbooks/cloudflare-access.md` Step B still says `https://traefik:443`, while the templates use `http://traefik:80`. Worth fixing separately.

## Next steps

1. ~~Review the four revisions above~~: confirmed 2026-11-17.
2. ~~Confirm `192.168.1.112` is free and outside the router's DHCP pool~~: confirmed 2026-11-17.
3. ~~Commit the planning directory on `youtrack-eval`~~: done (`d7f4118`).
4. Start implementation with a Ralph loop. **You run it; the planning session doesn't.**
   - `ralph run --config ~/.ralph/workflows/pdd-to-code-assist.claude.yml --prompt "Implement .agents/planning/2026-11-17-youtrack-server/implementation/plan.md"`
   - or `ralph run -c ralph.yml -H builtin:pdd-to-code-assist -p "Implement .agents/planning/2026-11-17-youtrack-server/implementation/plan.md"`
   - or the shell function: `ralph-pdd "Implement .agents/planning/2026-11-17-youtrack-server/implementation/plan.md"`

   The loop files each ⛔ gate as a task and parks only when everything in its ready set is gated.
