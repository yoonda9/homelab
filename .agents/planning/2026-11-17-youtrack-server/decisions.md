<!-- Copied 2026-12-17 from the youtrack-eval worktree's untracked .ralph/agent/decisions.md, when the worktree was removed after go-live (DEC-020). This is the YouTrack decision log (DEC-001 to DEC-020) cited by the runbook, the plan and the role code. It is unrelated to the main checkout's .ralph/agent/decisions.md, which numbers its own DEC entries. -->

# Decision journal

Template (one entry per consequential decision, sequential IDs):
- **Decision**
- **Chosen Option**
- **Confidence** (0-100)
- **Alternatives Considered**
- **Reasoning**
- **Reversibility**
- **Timestamp** (UTC ISO 8601)

---

## DEC-001 — Block the Step 3 gate row on the Step 2 configure follow-ups
- **Decision:** Whether `gate-ct111-route-dns-wizard` (⛔ Traefik route + split DNS + first-run wizard) may be run by the operator before `configure-single-call` (f986) and `jvm-option-removal` (59ac) land.
- **Chosen Option:** Blocked by 59ac (which is blocked by f986). The gate row is filed now so the operator sees the full Step 3 scope, but it becomes ready only after both follow-ups close.
- **Confidence:** 75
- **Alternatives Considered:** (a) file the gate unblocked and let the operator order it; (b) fold f986/59ac into Step 9 and run the wizard now.
- **Reasoning:** 59ac's live demo ("drop one option, play, show the line gone from youtrack.jvmoptions") needs a scratch conf or the eval VM before the wizard; after the wizard the conf holds real admin state and a reconfigure cycle costs a graceful stop of a configured instance. f986 has no live effect (stamp unchanged, play stays changed=0) but is 59ac's prerequisite. The loop would work both rows before parking anyway, so the block costs no wall-clock; it only prevents an out-of-order operator run.
- **Reversibility:** High. The operator can run the gate early anyway (the loop never runs it); the block is advisory ordering in the queue, and `task ready --all` shows the dependency.
- **Timestamp:** 2026-11-18T01:05:00Z

## DEC-002 — Resume while gate 1286 is open; the Proof-first hold is already met
- **Decision:** Whether the loop stays parked until the operator closes gate 1286 (Step 3 live half), as the 01:09 park note said, or resumes on deploy-independent rows.
- **Chosen Option:** Resume and build (operator decision, 2026-11-18). Next row: Step 4 runbook-identity-breakglass; 8d03 runner-check-baseline released. Gate 1286 stays open and operator-only.
- **Confidence:** 85
- **Alternatives Considered:** (a) stay parked until 1286 closes; (b) resume but keep 8d03 held because its install.yml edit reaches VM 120 on an unrestricted play (rejected by the operator: the edit only makes a converged dry-run report changed=0).
- **Reasoning:** The park held 8d03 and Steps 4-9 "per Proof first until Step 3's live check passes", but the plan's Proof first is keyed to Step 2's live check (gate 824d, closed). The plan's Gates section parks only when the whole ready set is gated, and this plan's Step 3 entry names runbook-identity-breakglass as cuttable while the gate is open.
- **Reversibility:** High. Rows are deploy-independent; nothing touches a live host; the gate row is untouched.
- **Timestamp:** 2026-11-18T01:14:20Z

## DEC-003 — Step 4's runbook row also writes Step 3's First-install prose; Identity is a subsection
- **Decision:** Where the Step 3 route/C4a/C5 runbook steps and the Step 4 "Identity" section live, given that `test_youtrack_runbook_shape.py` pins exactly the ten design-§4.9 H2 headings.
- **Chosen Option:** `runbook-identity-breakglass` (067b) writes the route/C4a/C5 sub-steps into First install (unpinned apart from order), then a `### Identity` subsection; Break-glass fills its own H2; the Access-guard meaning is one Troubleshooting entry. No new H2, no extra row.
- **Confidence:** 80
- **Alternatives Considered:** (a) a separate `runbook-route-wizard` row for the Step 3 prose; (b) a new `## Identity` H2 and a guard re-pin to eleven headings.
- **Reasoning:** No Step 3 row owned the runbook text (the gate row carries only Traefik code), §4.9 item 2 orders route → C1–C7 inside First install, and the design's ten-section list has no Identity heading. A third row for three sentences costs an iteration; re-pinning the headings weakens a guard to fit prose.
- **Reversibility:** High. Prose only; the guard rows added by 067b can be re-anchored if Step 9 restructures the runbook.
- **Timestamp:** 2026-11-18T01:25:00Z


## DEC-004 — C4a dropped: no direct tailnet path to YouTrack (operator decision)
- **Decision:** How tailnet devices reach youtrack.yoonnation.com, given that C4a (a Tailscale split-DNS override to 192.168.1.111) assumed infrastructure that does not exist.
- **Chosen Option:** No direct tailnet path. LAN machines use a hosts entry (192.168.1.111 youtrack.yoonnation.com); off-LAN goes through Cloudflare Access (Step 4). C4a is dropped from gate 1286 and from the design; X1 is reworded to "the operator uses YouTrack through its hostname on the LAN".
- **Confidence:** 90 (operator's call, 2026-11-18)
- **Alternatives Considered:** (a) narrow Tailscale split DNS to a LAN resolver answering only youtrack.yoonnation.com; (b) public DNS-only A record to 192.168.1.111 (clashes with Step 4's Cloudflare record for the same name).
- **Reasoning:** Measured 2026-11-18 on fab with tailscale dns status: MagicDNS suffix taile69cf7.ts.net, the only split-DNS route is ts.net, so no yoonnation.com override exists; yoonnation.com is the public Cloudflare zone. youtrack.yoonnation.com has no public record. From fab no tailnet peer advertises 192.168.1.0/24 and pve shows offline on the tailnet. The Tailscale console forwards a domain to a nameserver; it cannot hold the record by itself.
- **Reversibility:** High. A split-DNS resolver plus a subnet route can be added later without touching the route or the wizard.
- **Timestamp:** 2026-11-18T01:30:00Z

## DEC-005 — Residual tailnet claims reworded under DEC-004
- **Decision:** Where agents and the phone reach YouTrack now that no tailnet path exists.
- **Chosen Option:** Claude Code and the bootstrap script run from a LAN machine with the hosts entry (X3, R5.4, Steps 5/6). The phone app goes off-LAN through Cloudflare Access (OIDC browser flow, measured in D6). R2.4 (no /mcp Access app) is unchanged. D15 and its C4b mentions are dropped.
- **Confidence:** 75
- **Alternatives Considered:** a Cloudflare service token for /mcp (reverses R2.4); restoring a tailnet path (reverses DEC-004).
- **Reasoning:** Smallest rewording consistent with DEC-004 and R2.4. Whether the phone app completes the Access OIDC flow is still unmeasured (D6).
- **Reversibility:** High (docs only).
- **Timestamp:** 2026-11-18T02:00:00Z

## DEC-006 — Amends DEC-004/DEC-005: split DNS stays dropped; a .ts.net tailnet path is the pending candidate (operator decision)
- **Decision:** Whether DEC-004's "no tailnet path" is final, or only its split-DNS mechanism (C4a).
- **Chosen Option:** Only C4a (split DNS to 192.168.1.111) is dropped for good. The candidate tailnet path is youtrack.taile69cf7.ts.net: a Tailscale container on CT 111 (hostname youtrack, userspace networking, so no tun device in the LXC) that terminates TLS with the ts.net cert (tailscale serve) and hands plain HTTP to Traefik's youtrack-web router, whose rule gains Host(youtrack.taile69cf7.ts.net). PENDING: the operator decides at gate 1286's close, after D8.
- **Confidence:** 70 (feasibility; adoption is the operator's call)
- **Alternatives Considered:** Traefik's own tailscale cert resolver (v3.7.5 has it; needs the container's LocalAPI socket mounted into Traefik); a Tailscale Services name; keeping DEC-004 as final.
- **Reasoning:** A ts.net name needs no split DNS and no subnet route (clients reach the node's 100.x address directly), which removes both blockers DEC-004 measured. Agents use token auth with no redirects, so /mcp over the ts.net name works whatever D8 says; this would supersede DEC-005's LAN-only agents. Browser login on a second hostname needs Hub to accept it as an extra service URL (D8) and a second redirect URL in the C2 OIDC app. Generated links stay on youtrack.yoonnation.com (the base URL).
- **Until the operator decides:** commits 2dfc8ed and fb15e13 stand (they describe the current state: no tailnet path exists). Do not file or build any ts.net row and do not re-flip the runbook guard pins; the adopting row, if any, carries that flip in its own acceptance.
- **Reversibility:** High (nothing built).
- **Timestamp:** 2026-11-18T02:10:00Z

## DEC-007 — Adopt the ts.net tailnet path (operator decision; resolves DEC-006)
- **Decision:** Whether tailnet devices reach YouTrack directly through youtrack.taile69cf7.ts.net.
- **Chosen Option:** Adopted by the operator at gate 1286's close, 2026-11-18. Supersedes DEC-004's "no tailnet path" and DEC-005's LAN-only agents. C4a (split DNS) stays dropped. The base URL stays https://youtrack.yoonnation.com; the ts.net name is an additional URL.
- **Shape (from DEC-006):** a Tailscale container on CT 111 in the docker_host role: hostname youtrack, userspace networking (no tun in the LXC), a persistent state volume, a tagged auth key from the vault. Two ways to terminate TLS; the gate row measures first whether tailscale serve preserves the Host header, then picks:
  - (a) tailscale serve HTTPS 443 with the ts.net cert -> plain HTTP to Traefik's web entrypoint; youtrack-web's rule gains Host(youtrack.taile69cf7.ts.net). Works only if the proxied Host is the ts.net name.
  - (b) tailscale serve TCP 443 passthrough -> Traefik websecure, cert from Traefik's tailscale resolver (v3.7.5) via the container's LocalAPI socket; the youtrack router's rule gains the ts.net Host.
  Either way the youtrack-headers and internal-allowlist middlewares stay on the route (traffic from the container arrives from the Docker range the allowlist admits; measure it).
- **Consequences:** Hub must list https://youtrack.taile69cf7.ts.net among the YouTrack service URLs for browser login on that name (operator, and record the list: D8's remaining half). Step 4's C2 OIDC app needs it as a second redirect URL. Agents (R5.4, X3, Step 6) use https://youtrack.taile69cf7.ts.net/mcp from tailnet laptops with their token (no redirects involved). D15 returns: the tailnet ACL/grant for the youtrack node. Generated links (notifications, issue links) stay on youtrack.yoonnation.com.
- **Rows for the queue master, in this order:**
  1. design-rev-tsnet-path (deploy-independent, docs + guards): design R2.2, X1, X3, R5.4, C4a's replacement (call it C4c: the ts.net node), D15 back, the diagram; plan Steps 3/4/6; runbook First install + Break-glass + agent access. The runbook guard pins that DEC-004 flipped to absent are re-flipped by THIS row's acceptance (split DNS stays absent; the ts.net path becomes present). Never delete a pin.
  2. gate-tsnet-node (operator gate, CT 111 + Tailscale admin + Hub): code lands WITH the gate (docker_host reaches CT 111 on any unrestricted play): the Tailscale container, the router Host rule, guards (test_traefik_config_shape: both hosts on the route, headers and allowlist unchanged; container shape: userspace, state volume, auth key only via the vault). Operator: tagged auth key into the vault; apply --limit docker_host; Hub service URL; demo from an OFF-LAN tailnet device: curl -sI https://youtrack.taile69cf7.ts.net/ shows SAMEORIGIN + HSTS, browser login works. Measure: Host preservation (picks a or b), the Hub URL list (D8), the tailnet ACL (D15).
  Step 6's agent demo (X3) depends on row 2. Step 4's gate 48d2 is independent of it but gains the C2 second redirect URL.
- **Confidence:** 70 (feasibility; the decision itself is the operator's)
- **Alternatives Considered:** keep DEC-004 (rejected by the operator); split DNS + subnet route (rejected: needs a LAN resolver and a subnet router, neither exists).
- **Reversibility:** High until row 2 lands; after that, remove the container and the Host rule in one gated play.
- **Timestamp:** 2026-11-18T03:00:00Z

## DEC-008 — One YouTrack account for the operator: the wizard admin (login yoonda, display name David) is both the daily login and the break-glass admin (operator decision)
- **Decision:** Whether to keep the design's split (R3.3 break-glass admin with an obscure login + C6 separate human account with a discarded password) or one account.
- **Chosen Option:** One account, login yoonda (display name David; the wizard admin, renamed from admin after C5): System Admin, strong password + TOTP (login, password and recovery codes in the vault), email = the operator's Cloudflare Access email so the first OIDC login (Step 4, D2) links to it. No separate human account; C6's "create the operator's human account" is satisfied by yoonda. Bootstrap's humans: [david] does NOT resolve (measured 2026-11-18: /api/users lists only guest and yoonda); the config must say yoonda.
- **Confidence:** 80 (operator's call, 2026-11-18)
- **Alternatives Considered:** the design's two accounts (obscure-named admin + david with a discarded password).
- **Reasoning:** The password form is reachable only from the LAN, the tailnet, or after Cloudflare Access (with Protect-with-Access failing closed). On the one admin account, strong password + TOTP + Hub login throttling are the controls that matter; an obscure login name adds little once TOTP is on. Accepted cost: the operator's everyday session is full admin, and the daily/break-glass separation is gone.
- **Docs to reword (one deploy-independent row, dec008-single-account):** design R3.3, C5, C6, section 4.9 item 7, the security-review row "Humans get discarded passwords; non-default admin login", the "Add the second person" procedure (the second person still gets a discarded-password human account); runbook First install, Identity and Break-glass, which pin "the non-default admin login made in C5" (scripts/test_youtrack_runbook_shape.py): re-pin to the yoonda admin under THIS row's acceptance (flip, never delete).
- **Reversibility:** High: create a separate admin later and remove david's System Admin role.
- **Timestamp:** 2026-11-18T03:40:00Z

## DEC-009 — The ts.net name is a Tailscale Service (svc:youtrack), not a device named youtrack (operator decision; amends DEC-007's shape)
- **Decision:** What owns youtrack.taile69cf7.ts.net.
- **Chosen Option:** The operator created the Tailscale Service svc:youtrack in the admin console (2026-11-18; the name resolves to VIP 100.85.72.118 / fd7a:115c:a1e0::1d3a:4878, no host yet). Gate 1484's container joins as a generic TAGGED device (not hostname youtrack, which would collide or become youtrack-1), runs userspace networking, and hosts the Service: tailscale serve --service=svc:youtrack --https=443 <Traefik web entrypoint> (DEC-007 option a; Host-header preservation still measured at the gate; the tag's tagOwners entry and the Service approval, manual or autoApprovers, are operator steps). Tailnet policy grants members access to svc:youtrack on tcp:443.
- **Confidence:** 75 (Services are documented for tagged Linux hosts in userspace mode; serving through a Docker container is not documented step by step, so the gate measures it)
- **Alternatives Considered:** delete the Service and join a device named youtrack (DEC-007 as written).
- **Reasoning:** The name and VIP are stable and decoupled from the host device; the host can move or later serve more Services; Services require tagged hosts, which the gate's tagged auth key already planned.
- **Reversibility:** High (delete the Service; fall back to a device named youtrack).
- **Timestamp:** 2026-11-18T04:00:00Z

## DEC-010 — Step 8 code half approved now; bcf4 split so X5 stops blocking (operator decision)
- **Decision:** (a) Whether Step 8's code (VM 120 adopts vm_harden) may land before the operator runs its demo. (b) Whether gate bcf4 stays open, blocking 10bb, 8f94 and aa0d, until the first 02:00 archive exists.
- **Chosen Option:** (a) APPROVED. The plan's "code lands with the gate" condition is met by this approval. The loop builds the Step 8 code half on youtrack-eval now as a normal row: site.yml runner play roles [vm_harden, gitlab_runner]; gitlab_runner/tasks/harden.yml shrinks to the needrestart part (import stays); re-point the test_gitlab_runner_role_shape.py harden checks and the role-order check, polarity kept; mutants (drop vm_harden from the runner play reds; delete the needrestart task reds); just test green. The loop runs NO play against VM 120, not even --check: the demo (just play-runner --check --diff shows exactly the one drop-in comment line, then play-runner twice ending changed=0, password SSH to .120 still refused) stays operator-run under gate c3f3, which stays open until then. (b) DEFERRED X5: bcf4's bootstrap half is done and verified, so bcf4 is closed and X5 is re-filed as its own gate, task-1794977032-63a1 (key code-assist:youtrack-server:step-05:gate-x5-first-archive), read-only, closed by the operator or the operator's agent after the first archive. Exit review 49ab still needs X5 evidence.
- **Confidence:** 90 (operator's call, 2026-11-18)
- **Alternatives Considered:** keep c3f3 as a code-with-demo gate the loop never touches (the loop parks with nothing to build); keep bcf4 open until about 07:00Z or 02:00Z+1d.
- **Reasoning:** The code half is offline-provable (guards plus mutants). Holding it only kept the loop parked. From here on, an unrestricted just play from youtrack-eval applies vm_harden to VM 120; the operator accepts that and runs the demo next. X5 is a timer, not a dependency of the Step 6/7/9 gates' setup.
- **Reversibility:** High: revert the Step 8 commit before any play; reopen bcf4 if X5 fails.
- **Timestamp:** 2026-11-18T04:50:00Z

## DEC-011 — OIDC login (C2 + the OIDC half of C6) deferred; gate 48d2 split (operator decision)
- **Decision:** Whether Step 4 waits for the Cloudflare OIDC SaaS app and YouTrack's OpenID Connect module.
- **Chosen Option:** Deferred. C1 is done and measured, so 48d2 is closed and split into two gates. task-1794978139-b44a (gate-hub-hardening-monitors-drills) is live: Hub hardening (registration off, throttling on, email verification off, SMTP disabled), C10 monitors, the fail-closed/liveness/break-glass drills, D6 and D12. task-1794978139-c59d (gate-oidc-deferred, P5) holds C2, the OIDC module, D2 and the OIDC demos, with the corrected setup order and a known doc defect. Until OIDC lands, the off-LAN path is Access (Google + MFA), then YouTrack's own login form (yoonda password + TOTP).
- **Confidence:** 85 (operator's call, 2026-11-18)
- **Alternatives Considered:** run C2/C6 now (the operator hit the runbook's wrong order and chose to defer); the R3.2 Google-module fallback.
- **Reasoning:** OIDC only removes the second login. Access already gates the hostname and yoonda has password + TOTP, so nothing is exposed while OIDC waits. Step 7 (8f94) needs the Access app for its Service Auth path, not OIDC, so it is unblocked.
- **Known doc defect (not fixed now, carried by c59d):** the runbook Identity step 4, plan Step 4 C2 and design C2 say to read the redirect URI from YouTrack's module screen before the Cloudflare app exists. The JetBrains OIDC wizard asks for the OIDC URL (Cloudflare's issuer) first and shows the redirect URI next. A docs row with a guard re-pin is cut when c59d is un-deferred.
- **Reversibility:** High: un-defer c59d and run it; nothing is built on the deferral.
- **Timestamp:** 2026-11-18T05:00:00Z

## DEC-012 — The phone app cannot pass Cloudflare Access (D6); it uses the ts.net node, and gate 1484 is un-deferred (operator decision)
- **Decision:** Where the YouTrack phone app connects, now that it fails through Access.
- **Measured (2026-11-18):** the operator reported that the app cannot authenticate at https://youtrack.yoonnation.com. Probed through the Cloudflare edge (`curl --resolve youtrack.yoonnation.com:443:104.21.20.47`): `/api/config?fields=version`, `/hub/api/rest/oauth2/auth` and `/hub/api/rest/oauth2/token` all answer 302 to mute-sun-0c20.cloudflareaccess.com/cdn-cgi/access/login/youtrack.yoonnation.com. The app's first call is an unauthenticated `GET /api/config`, its token call is native, and it sends neither the CF_Authorization cookie nor `CF-Access-*` headers (youtrack-mobile HEAD eb30933: src/components/config/config.ts, src/components/auth/auth-base.ts, oauth2-helper.ts). The phone fails on home Wi-Fi too: there is no router DNS override (R2.7), so the name reaches Cloudflare. D6 is answered: no.
- **Chosen Option:** The phone app uses https://youtrack.taile69cf7.ts.net (C4c, svc:youtrack per DEC-009). Gate 1484 (task-1794967208-1484) is UN-DEFERRED: it is the phone app's only path. Its operator prerequisites are the tailnet policy (tag:ct111 tagOwners, svc:youtrack approval or autoApprovers, the D15 grant on tcp:443) and the tagged auth key in the vault. Its demo gains a phone check: the app pointed at the ts.net URL logs in ("Log in with Browser", yoonda password + TOTP while OIDC is deferred). X2's phone criterion and runbook "Add the second person" step 5 now depend on 1484. Gate b44a's D6 item is done; b44a stays open for the rest.
- **Why the ts.net path should work:** LAN `GET /api/config` returns `ring.url: "/hub"` (relative). The app prepends the URL the user typed to a relative ring.url (config.ts handleRelativeUrl), so every call stays on the ts.net host and never touches Cloudflare. The config carries no mobile client secret, so the app goes straight to "Log in with Browser" (PKCE). Unverified until 1484's demo: whether Hub accepts the mobile service's auth request on the ts.net host (the Hub step already lists the URL).
- **Confidence:** 85 (operator's call, 2026-11-18)
- **Alternatives Considered:** (a) the Cloudflare One Client on the phone with "Authenticate with Cloudflare One Client": iOS and Android run one VPN at a time, so it excludes Tailscale; Free-plan availability and whether a public hostname needs Gateway/TLS decryption are unverified, and with TLS decryption the app would likely reject the inspection certificate. (b) A Bypass app on `/api` and `/hub/api`: puts Hub's password token endpoint on the internet behind Hub throttling only, and Access stops logging it. (c) Service tokens or mTLS: the app sends no custom headers or client certificates, and mTLS is not on the Free plan. (d) Drop the phone from X2: rejected by the operator.
- **Reasoning:** No Access setting lets this app through without widening the internet surface or displacing Tailscale on the phone. The ts.net path is already designed (R2.2), touches no Cloudflare policy, and keeps Access strict for browsers. Push stays unavailable on any non-public route (accepted).
- **Reversibility:** High: docs only; nothing is built on it yet.
- **Timestamp:** 2026-11-18T13:15:00Z

## DEC-013 — Shape of the ts.net code row: declarative TS_SERVE_CONFIG, digest pin with a guard extension, both youtrack routers gain the Host (strategist)
- **Decision:** How gate 1484's code half (cut 2026-11-18 on the operator's instruction) is shaped where the operator's note left a choice.
- **Chosen Option:** (1) The Service is declared through `TS_SERVE_CONFIG` (a directory mount holding `serve.json` rendered from a template, `Services`/`TCP`/`Web`/`Handlers`/`Proxy` per ipn.ServeConfig) rather than a `tailscale serve --service=...` command run after `up`: a rendered file is idempotent, readable by the shape guards, and re-applied by containerboot; the image is pinned at v1.104.7 so the v1.96+ auto-advertisement keeps the Service across restarts. (2) The image is pinned `tag@sha256:<index digest>` as the operator asked; `test_no_floating_service_image_tags` is extended to split the digest off before reading the tag (it currently reads the digest as the tag and would red). (3) Both `youtrack` and `youtrack-web` routers gain `Host(youtrack.taile69cf7.ts.net)`: tailscale serve hands plain HTTP to `http://traefik:80` (the web entrypoint, the cloudflared precedent), and the twin guard pins the twin's rule to its sibling's. (4) `TS_AUTHKEY` follows the role's `default('')` convention (no assert task): the key only matters at the first join and the gate demo checks the Services page. (5) The runbook/design "hostname youtrack" wording is a separate docs row blocked by the code row.
- **Confidence:** 70 (the JSON shape for `Services` under TS_SERVE_CONFIG is inferred from the Go struct, not a KB example; Host preservation is unmeasured)
- **Alternatives Considered:** an exec'd `tailscale serve --service` task (imperative, needs a status probe to stay idempotent); a tag-only image pin (rejected: the operator asked for a digest); the Host on the websecure router only (reds the twin guard and leaves the web entrypoint, which is what tailscale serve reaches, without the route); an assert on the vault key (rejected: breaks `--check` on a tree without the vault for no delivery gain).
- **Reasoning:** Offline-provable, guard-readable, one commit; every unmeasured claim is named in the row and the gate demo measures it. If Host arrives as `traefik`, DEC-007 option (b) (TCP passthrough to websecure with the tailscale cert resolver) is the fallback row; if `Services` is ignored by containerboot, the runbook gains the one-off `docker compose exec tailscale tailscale serve --service=svc:youtrack --https=443 http://traefik:80`.
- **Reversibility:** High: remove the service, the template, the env line and the two Host clauses in one gated play.
- **Timestamp:** 2026-11-18T17:35:00Z

## DEC-014 — Rename the subdomain youtrack → track: deferred until everything is validated (operator decision)
- **Decision:** Whether to move off the `youtrack` subdomain, which browser autofill confuses with youtube.
- **Chosen Option:** Deferred. Revisit after validation (the exit review). The candidate is `track` (track.yoonnation.com and track.comet-wrasse.ts.net). `yt` is rejected because it is YouTube's own abbreviation. On 2026-11-18, track, issues and tracker had no public record under yoonnation.com.
- **Scope when taken up:**
  - Repo: 67 references in 15 files (youtrack_base_url, docker_host_youtrack_tsnet_host, docs, guards).
  - YouTrack: `configure --base-url` re-run (container restart), plus Hub's YouTrack service record (homeUrl, baseUrls, redirectUris).
  - Cloudflare: the C1 Access app domain and the tunnel public hostname. Whether the AUD survives the edit is unverified.
  - Tailscale: a new Service svc:track (new VIP, approval, grant, port tcp:443).
  - Small items: LAN hosts entries, Uptime-Kuma monitors, the phone app URL.
  - **The cost grows with each gate that lands first:** after Step 7, GitLab's webhook URLs and issue-link pattern; after c59d, the OIDC redirect URIs; plus any agent .mcp.json files.
- **Not a go-live condition.** The loop must not route it. It becomes a row only when the operator un-defers it.
- **Superseded 2026-12-17 by DEC-019** (operator un-deferred it, public name only).
- **Confidence:** 90 (operator's call)
- **Alternatives Considered:** rename now, before Step 7, at the lowest cost; a browser-only fix (Shift+Delete the suggestion, or a site-search keyword).
- **Reversibility:** High: nothing is built on the deferral.
- **Timestamp:** 2026-11-18T19:38:00Z

## DEC-015 — LUMO only; HOMELAB dropped from the bootstrap config (operator decision)
- **Decision:** Which projects the bootstrap declares, after the live server was found to hold only a kanban-template LUMO (0-4).
- **Context (measured 2026-11-19 from the access log):** at 2026-11-18 05:05–05:07Z a browser session as yoonda deleted 0-0 (the wizard's demo project), 0-2 (the bootstrap's HOMELAB) and 0-3 (the bootstrap's LUMO); at 05:12Z it created LUMO 0-4 from the kanban template. Its "Lumologic Kanban Board" has Type: Epic swimlanes.
- **Chosen Option:** LUMO only. vars.yml drops HOMELAB from projects and from the Agent assignment. The bootstrap now accepts any board on the project with Type: Epic swimlanes as the Epics board, so it does not add a duplicate "LUMO Epics". The Step 6 (X3) demo runs in LUMO.
- **Confidence:** 90 (operator's call, chosen 2026-11-19)
- **Alternatives Considered:** keep LUMO and let the bootstrap recreate HOMELAB.
- **Reversibility:** High: add HOMELAB back to vars.yml and re-run the bootstrap.
- **Timestamp:** 2026-11-19T03:40:00Z

## DEC-016 — The `agent` user had no Hub identity; repaired, and the bootstrap now refuses it (operator decision)
- **Decision:** How to fix `agent` (YouTrack 2-2, ringId null), which made the Account Security page call `/hub/api/rest/users/null/permanenttokens` (404 "User with id=null was not found").
- **Root cause (measured 2026-11-19):** the bootstrap's `POST /api/users` at 2026-11-18T03:26:52Z answered 200, but YouTrack's own forward `POST /hub/api/rest/users` with the session token got 401 (youtrack.log). The runbook told the operator to mint `bootstrap-session` with scope YouTrack only; without YouTrack Administration, Hub refuses. YouTrack retries group writes with its service account but not user creates, so `agents` reached Hub while `agent` did not.
- **Chosen Option:** delete the orphan 2-2 with an admin token (the script never deletes), re-run the fixed bootstrap (dry run first) to recreate `agent` with a Hub identity, then mint `claude-fab-2026-11` via Hub REST straight into GNOME Keyring (never printed). Bootstrap fix: step_admin compares Hub's `/users/me` login with YouTrack's (Hub answers unattributed calls as guest with 200), step_users refuses a managed user with ringId null (before and after a create), runbook scope corrected. Guards: 6 new fake-server tests, 2 file mutants and 3 ad-hoc mutants all red.
- **Confidence:** 85 (that a re-create with the right scope gets a ringId is inferred from the 401 in the log; the re-run measures it)
- **Alternatives Considered:** create the Hub user separately via Hub REST next to the orphan (two `agent` records, unknown merge behaviour); the operator mints by hand after the repair.
- **Reversibility:** Medium: the old `agent` had no activity of its own, so nothing is lost by deleting it.
- **Timestamp:** 2026-11-19T03:40:00Z

## DEC-017 — The agent token needs both scopes, and `agents` must never require 2FA (operator decision, measured)
- **Decision:** How `agent` reaches `/mcp`, after the recreated `agent` (2-4, Hub d6884be2) with a YouTrack-scoped token got 403 "The Read User Basic permission is required to access the YouTrack MCP Server".
- **Measured 2026-11-19:** with a YouTrack-only token, `agent`'s effective permissions (`/api/permissions/cache`) were `profile-updateSelf` alone, although Hub listed Observer and Agent Directory in its transitive roles. Clearing "2FA Required" on `agents` alone did not change it (fresh YouTrack-only token: still 1 permission, still 403); a both-scope token minted BEFORE the clear did not either. A token with scopes YouTrack + YouTrack Administration minted AFTER the clear: 26 YouTrack permissions plus Hub user-read-basic, `/mcp` initialize 200. Both conditions are needed.
- **Chosen Option:** `agents` group: requireTwoFactorAuthentication false (the operator chose this over keeping 2FA; the bot signs in only by token and has no stored password). Token `claude-fab-2026-11` re-minted with both scopes; the YouTrack-only one (48-7) revoked. Runbook C6, Bootstrap step 5 and Agent access corrected, guarded (4 arms, 4 mutants red).
- **Confidence:** 85 (the both-scope requirement contradicts JetBrains' MCP page; measured on 2026.2.19840 only)
- **Alternatives Considered:** keep 2FA on `agents` and park X3; enrol TOTP for the bot (impossible without its password).
- **Reversibility:** High: tick 2FA Required again (the bot then stops working), or re-mint with one scope.
- **Timestamp:** 2026-11-19T04:40:00Z

## DEC-018 — Step 8 code reaches main as soon as it passes review (operator decision)
- **Decision:** Whether Step 8's code (the runner play gains vm_harden) waits on youtrack-eval until the operator runs the c3f3 demo, or follows to main right after review.
- **Chosen Option:** Main follows. After the code row (task-1796754548-3dfe) passes review, the operator's agent fast-forwards main. From then on, any runner play from main applies vm_harden to VM 120. Gate c3f3 stays open for the operator-run demo.
- **Confidence:** 90 (operator's call, 2026-12-08)
- **Alternatives Considered:** hold main until the demo, so a runner play from main stays unchanged until then.
- **Reasoning:** The demo baseline is converged: VM 120 already runs both runners (lumologic-pve, lumologic-protected-build; config.toml 12-07), so the first runner play from main shows exactly the one drop-in comment line, plus one sshd restart.
- **Reversibility:** High: revert the Step 8 commit on main before any runner play.
- **Timestamp:** 2026-12-08T00:00:00Z

## DEC-019 — Public name renamed youtrack → track before Step 7; tailnet name kept (operator decision)
- **Decision:** Take up DEC-014 now, and choose its scope.
- **Chosen Option:** Rename the public name only: `track.yoonnation.com` is the base URL and the Traefik host. The tailnet name stays `youtrack.comet-wrasse.ts.net` (`svc:youtrack`), so the phone app and the agent MCP config (`~/.claude.json`) are untouched, with no Tailscale console steps. The old public name stays for now behind the same Access app and only redirects: routers `youtrack-legacy` and `youtrack-legacy-web` bind `noop@internal` with a permanent redirectRegex to `https://track.<domain>${1}`. Built by the operator's agent outside the loop (not a loop row).
- **Measured on the pinned traefik:v3.7.5** (local, rendered template, stand-in backend, 2026-12-17): track 200 with SAMEORIGIN and HSTS, and the backend sees Host track, X-Forwarded-Port 443, Proto https; ts.net 200; old name GET 301 with path and query kept, POST 308, HTTPS 301; unknown host 404; all four routers enabled.
- **Operator steps:** runbook "Public name (DEC-019)": Access domain, tunnel hostname `track`, Protect with Access, Hub URL, then the CT 111 play and `just play-youtrack`, the hosts entry, Uptime-Kuma.
- **Why now:** GitLab linking (8f94) and OIDC (c59d) have not landed, so no webhook URL, issue-link pattern or OIDC redirect URI names the old host yet.
- **Retire the old name** after the 49ab exit review, once nothing uses it: the legacy routers and middleware, the tunnel hostname `youtrack`, its Access domain, Hub's old URL and the hosts-entry alias. Done 2026-12-22 for the tunnel hostname, the Access domain and the legacy routers + middleware; Hub's old URL and the hosts-entry aliases are by hand.
- **Confidence:** 90 (operator's call)
- **Alternatives Considered:** rename the tailnet name as well (svc:track; repeats the four Tailscale console gates and re-points the phone app and MCP config); a clean cut with no redirect; file the rename as a loop row.
- **Reversibility:** High until the old name is retired: revert the commit and replay both plays; the old hostname, Access domain and Hub URL are still in place.
- **Timestamp:** 2026-12-17T02:39:00Z

## DEC-020 — Go live 2026-12-17 with X2, X4 and X7 partly unverified (operator decision)
- **Decision:** Whether to wait for gates b44a, 8f94 and aa0d before go-live (gate 49ab), or go live now.
- **Chosen Option:** Go live now. The operator has used YouTrack daily since 2026-11-18 and judges that it "works well enough for my use case". From now on, `just play-youtrack` is operator-run only. The exit review table is in progress.md.
- **Accepted as unverified or open:**
  - X2: OIDC stays deferred (c59d). Sign-in is Cloudflare Access, then yoonda's password and TOTP. The break-glass and fail-closed drills have not run.
  - X4: GitLab is not linked (8f94).
  - X7: D5, D13 and D14 are unmeasured (aa0d). D12 is partly measured: throttling is per login, 3 failures, about 6 hours, and a restart clears it.
  - Backups stay on VM 112 only (L0), the plan's standing accepted risk.
  - **Self-registration is on:** the Hub module reported `register: true` on 2026-12-17. It stays on until the operator turns it off (b44a hardening). Until then, any LAN device or tailnet member that reaches the login form can create an account.
- **Follow-ups after go-live, not blockers:** b44a (hardening, monitors, drills), 8f94 (GitLab), aa0d (measurements), c59d (OIDC, deferred), and retiring the old public name (DEC-019).
- **Confidence:** 85 (operator's call)
- **Alternatives Considered:** finish b44a, 8f94 and aa0d first, as the plan's exit review intended.
- **Reversibility:** High. "Live" is a label plus the play-youtrack gate. The instance has been in daily use either way.
- **Timestamp:** 2026-12-17T03:50:00Z

