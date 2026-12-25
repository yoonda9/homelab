# Runbook: YouTrack (VM 112)

Operator runbook for the YouTrack server on VM 112 (`youtrack-pve`,
`192.168.1.112`). Sections are filled in as the plan's steps land; a section
whose body says "not yet written" belongs to a later step.

## Table of contents

- [Architecture and gates](#architecture-and-gates)
- [First install](#first-install)
- [Upgrade](#upgrade)
- [Restore](#restore)
- [Token rotation](#token-rotation)
- [Add a project](#add-a-project)
- [Break-glass](#break-glass)
- [Firewall rollback](#firewall-rollback)
- [Troubleshooting](#troubleshooting)
- [Go-live checklist](#go-live-checklist)

## Architecture and gates

YouTrack runs as the official Docker image on VM 112 (`192.168.1.112`), behind
the existing Traefik on CT 111 at `https://track.yoonnation.com`. It is never
directly reachable from the internet. VM 112 can reach the internet but no LAN
host except the router's DNS; CT 111 polls it, so VM 112 holds no monitoring
credential.

`just play-youtrack` was ungated while the instance was under evaluation. It
becomes gated after go-live: from then on it is operator-run only. YouTrack went
live on 2026-12-17 (DEC-020), so it is operator-run only now.

### Public name (DEC-019)

The public name is `track.yoonnation.com` since 2026-12-17. It was
`youtrack.yoonnation.com`, which browser autofill confused with youtube. That
name redirected to track until it was retired on 2026-12-22: its tunnel
hostname, its Access domain and Traefik's `youtrack-legacy` redirect routers
are gone, so nothing answers it now. The tailnet name is
unchanged, `youtrack.comet-wrasse.ts.net` (`svc:youtrack`), so the phone app
and agent MCP configs need nothing.

The one-time switch, as it was run by the operator in this order (no hostname
was ever without Access):

1. In Zero Trust, add `track.yoonnation.com` as a second domain on the existing
   YouTrack Access app (C1), keeping the old domain. The same app keeps its
   AUD, so the tunnel's check of it does not change.
2. Add the tunnel public hostname `track` -> `http://traefik:80`, beside the
   existing `youtrack` one.
3. Turn on Protect with Access on that hostname, with the same team name and
   AUD as the `youtrack` one.
4. Add `https://track.yoonnation.com` to Hub's YouTrack service URLs, beside
   the ts.net URL. After step 6, check that the service's home URL reads the
   new name.
5. `ansible-playbook site.yml --limit docker_host` (from `ansible/`): the
   youtrack routers move to `track` and the redirect routers appear.
6. `just play-youtrack`: the base URL changed, so the options file is rendered
   again and the container restarts once.
7. On LAN machines change the hosts entry to
   `192.168.1.111 track.yoonnation.com` (during the switch it also carried the
   old name).
8. Update bookmarks.

Then check:
- Off-LAN, `curl -sI https://track.yoonnation.com/` answers a 30x to
  `cloudflareaccess.com`.
- From a LAN machine, `curl -sI https://track.yoonnation.com/` shows
  SAMEORIGIN and HSTS.
- A browser sign-in at `https://track.yoonnation.com` returns to the new name.

Retiring the old name: the tunnel hostname `youtrack` and its Access domain
were removed on 2026-12-22, then the `youtrack-legacy` routers and their
middleware, and Hub's old service URL. Any LAN hosts-entry alias for the old
name is removed by hand.

## First install

Operator-run, in this order:

1. `just apply` (the plan must show only VM 112, its ipset, options and rules).
2. `just gen-inventory`, then commit `ansible/inventory/hosts.yml`.
3. `just play-youtrack`, then `just play-youtrack` again: the second run must
   report `changed=0`.
4. `ssh user@192.168.1.112` works by key; a password login is refused.

5. Apply the CT 111 route: `ansible-playbook site.yml --limit docker_host`
   (run from `ansible/`). Traefik hot-reloads the file provider.
6. From a LAN machine add the hosts entry (no DNS override exists, DEC-004;
   off-LAN browsers use Cloudflare Access, Step 4; tailnet devices use the
   ts.net node, C4c below):

   ```
   192.168.1.111 track.yoonnation.com
   ```

7. C5: from that LAN machine open `https://track.yoonnation.com` and run the wizard. Confirm the
   base URL; create the admin account `yoonda` (display name David, email = the
   operator's Access email; login, password and TOTP recovery codes go to the
   vault; DEC-008); guest off; statistics off; Free Plan
   before any user exists; enrol TOTP. Then check that *Update Info* shows the
   update check on and that JetBrains AI is off.
8. Identity (next subsection), then the REST bootstrap (the Bootstrap subsection below).
9. C4c, the tailnet path (DEC-007, DEC-009; operator-run, after the Step 3 gate
   lands the code): a Tailscale container on CT 111 joins the tailnet as a
   generic tagged device (`tag:ct111`, hostname not `youtrack`; userspace
   networking, persistent state volume, `TS_AUTHKEY` from
   `vault_tailscale_ct111_authkey`) and hosts the Tailscale Service
   `svc:youtrack` (VIP 100.85.72.118) on HTTPS 443, proxying to Traefik's web
   entrypoint, which answers for Host `youtrack.comet-wrasse.ts.net` on both
   youtrack routers. In order:
   1. `ansible-playbook site.yml --limit docker_host` (from `ansible/`).
   2. Approve the host for `svc:youtrack` on the admin console Services page,
      unless `autoApprovers.services` already covers `tag:ct111`.
   3. Add `https://youtrack.comet-wrasse.ts.net` to Hub's YouTrack service URLs
      (the base URL stays `https://track.yoonnation.com`). If the C2 OIDC
      app exists, also add the URL there as a second redirect URL; while OIDC
      is deferred (DEC-011) the OIDC gate adds it instead.
   4. From an off-LAN tailnet device,
      `curl -sI https://youtrack.comet-wrasse.ts.net/` must show SAMEORIGIN and
      HSTS. If the VIP does not answer, add the grant `autogroup:member` ->
      `svc:youtrack` tcp:443 (D15).
   No DNS override and no subnet route are involved. This is also the phone
   app's path: the app cannot pass Cloudflare Access (D6, DEC-012), so set its
   server URL to `https://youtrack.comet-wrasse.ts.net` and use "Log in with
   Browser" (yoonda password + TOTP).

### Identity

Operator-run, in this order. Do not skip ahead: an Access app that does not
exist yet cannot protect anything, and a tunnel route without it is open.

1. C1, create the Access app first: a self-hosted Access app for
   `track.yoonnation.com` (Google + OTP, MFA, Allow = the operator's email).
2. C1, then the tunnel public hostname `track` -> `http://traefik:80`.
3. C1, last: turn on **Protect with Access** on that hostname (team name and
   this app's AUD). Protect with Access comes after the app exists and after
   the hostname exists; with it on, a missing or mistyped app fails closed
   (the tunnel answers 403 at cloudflared).
4. C2: create the OIDC SaaS app "YouTrack" (redirect URI from YouTrack's OIDC
   module screen, scopes `openid email profile`, Allow = the same emails as
   C1). Note the client ID and secret, the issuer, and whether `email_verified`
   is sent. If the Free plan does not offer a SaaS OIDC app, record that and
   take the R3.2 fallback: YouTrack's Google auth module, limited to the human
   emails.
5. C6: in YouTrack add the OIDC module with those values (attribute mapping
   including email-verified, *User creation* off). Registration off, throttling
   on, email verification off, SMTP left disabled. The operator's account is `yoonda`
   from C5 (DEC-008): no separate human account, and the first OIDC login
   matches on its email (D2). Set "2FA Required" on no group: `yoonda`
   enrolled TOTP in C5, and `agents` must never require 2FA. A required but
   unenrolled second factor strips `agent` to `profile-updateSelf`, and a bot
   that signs in only with tokens can never enrol one (measured 2026-11-19,
   DEC-017).
6. C10: check both by hand (nothing polls either one):
   - Access guard, from off-LAN: `curl -sI https://track.yoonnation.com/`
     answers a 30x to `cloudflareaccess.com`.
   - Liveness, from CT 111 (the VM firewall admits only it on 8080):
     `curl -sI http://192.168.1.112:8080/` answers.

### Bootstrap

Operator-run: a non-dry run needs an admin token, so no loop or agent runs it.
It converges the in-app baseline from `ansible/group_vars/youtrack/vars.yml`
(`youtrack_bootstrap:`): the daily backup schedule, the `humans` and `agents`
groups, roles, the `agent` user, the LUMO project (DEC-015) and its Epics
board. A board already on the project with Type: Epic swimlanes, such as the
kanban template's, counts as the Epics board. It only reads and creates/updates; it never deletes, never creates a
human account (a missing login is a drift row, exit 2) and never prints the
`agent` password.

1. Preview, from any machine (GET only, no token needed beyond the prompt):

   ```
   just yt-bootstrap --dry-run
   ```

2. Mint a session token: in YouTrack, *Profile -> Account Security -> New
   token* (scopes **YouTrack and YouTrack Administration**, name it
   `bootstrap-session`), signed in as the admin from C5. Copy it once. Without
   YouTrack Administration, Hub refuses YouTrack's forward of the `agent` create
   while YouTrack still answers 200, leaving a user with no Hub identity that
   cannot hold a token (measured 2026-11-19). The script now checks the token
   reaches Hub and refuses a user whose `ringId` is null.
3. Run it with the token in that one command's environment (or leave it unset
   and paste it at the hidden prompt). Empty and `CHANGEME` are refused before
   any request:

   ```
   YOUTRACK_ADMIN_TOKEN=<paste the session token> just yt-bootstrap
   ```

   Exit 0 means converged; exit 2 means drift the script refuses to fix (read
   the table). The second run changes nothing: run it again and expect 0
   writes.
4. Delete the token straight away: *Account Security*, revoke `bootstrap-session`,
   and clear your shell history line. The token is never stored on disk or in
   the repo, and it is never put in `mise.local.toml`, because mise would export
   it into every shell in the worktree.
5. Check in the UI: LUMO exists and the Type list includes Epic;
   `agents` holds `agent` and is not in the project team; the backup schedule
   reads `0 0 2 * * ?`, keep 7, TAR_GZ. Leave `agents` without "2FA
   Required" (DEC-017; see the Identity step).

### Agent access

Operator-run (C7). Claude Code reaches YouTrack as the `agent` user through
`/mcp`, with a named permanent token that lives only in the client's secret
store. Agents connect from a LAN machine (the hosts entry in First install,
`https://track.yoonnation.com/mcp`) or from a tailnet laptop
(`https://youtrack.comet-wrasse.ts.net/mcp`). Token auth involves no redirects, so
neither needs more.

Two measured preconditions (2026-11-19, DEC-017), or `/mcp` answers 403 "The
Read User Basic permission is required":

- The token's scopes are **YouTrack and YouTrack Administration**. A token
  scoped to YouTrack alone resolves none of `agent`'s role permissions (its
  effective set is `profile-updateSelf` only), contrary to JetBrains' MCP page.
  Scope only narrows a token; `agent` holds no admin role, so the second scope
  grants nothing beyond its roles.
- `agents` must never require 2FA (see the Identity step).

1. Mint a named token for `agent` with both scopes (see Revoke and mint below)
   and put it straight into the laptop's secret store. Never paste it into a
   command line: `claude mcp add --header` would leave the literal in shell
   history and in `~/.claude.json`. On a headless host GNOME Keyring has only an
   in-memory session collection; use an encrypted systemd user credential
   instead (`systemd-creds encrypt --user --name=youtrack-mcp - <file>`, file
   mode 0600) read by a `headersHelper` (step 2).
2. Configure Claude Code with a `.mcp.json` entry that expands the variable
   (env expansion works in `url` and `headers`):

   ```json
   {
     "mcpServers": {
       "youtrack": {
         "type": "http",
         "url": "https://track.yoonnation.com/mcp",
         "headers": { "Authorization": "Bearer ${YT_MCP_TOKEN}" }
       }
     }
   }
   ```

   If the secret store cannot export an environment variable, use a
   `headersHelper` command in the same entry instead: a small script that reads
   the token from the store and prints the `Authorization` header as JSON. The
   entry holds the command, never the token.
3. Check it with `claude mcp list`: `youtrack` must show connected. A
   `YT_MCP_TOKEN` that did not expand fails here, not later. Then use
   `search_issues` in LUMO.
4. Delete probe: create a throwaway issue titled "delete probe" in LUMO, send
   a DELETE for it with `Authorization: Bearer $YT_MCP_TOKEN` against
   `/api/issues/<id>`, and expect **403**. Then the operator deletes the issue
   by hand.

**Token register.** The register holds names only, never the token value; the
value exists in the secret store and nowhere else. One row per client:

| Token name | Client | Minted | Revoked |
|---|---|---|---|
| `claude-fab-2026-11` | Claude Code on fab, user scope; `headersHelper` `~/.local/bin/youtrack-mcp-headers` reading `~/.config/youtrack-mcp/agent.cred` (systemd-creds) | 2026-11-19 | |

**Revoke and mint.** Tokens do not expire, so rotation is policy, and a lost
laptop is an immediate revoke. Revoke first, then mint, in this order:

1. **Revoke** the token by its register name: as the admin, open Hub's user
   `agent`, find that token in its authentication tokens and revoke it. Tokens
   are all-or-nothing per account, so this cuts that client off at once; other
   clients' tokens are unaffected.
2. Remove the value from that client's secret store and unset `YT_MCP_TOKEN`
   there, so nothing stale is read.
3. **Mint** a replacement under a new name that records the client and the
   month, copy it once straight into the secret store, and add its name to the
   register (mark the old row revoked).
4. Re-run `claude mcp list` on that client, and repeat the delete probe above.

### GitLab

Operator-run (C8 and C3). LUMO issue IDs link from GitLab, and LUMO commits and
merge requests attach to issues through a webhook that only GitLab, holding the
service token, can reach. Do the steps in this order.

1. The PAT: on GitLab.com Free only a personal access token works (scopes `api`,
   `read_user`, `read_repository`; owner is Maintainer on `lumologic/lumologic`;
   365 days at most). Put it in the vault with its expiry date.
2. In YouTrack create the VCS integration LUMO <-> `lumologic/lumologic`:
   attach-only, branch references on.
3. Read the real webhook URL in GitLab *Settings > Webhooks*. The working
   assumption is `https://track.yoonnation.com/api/vcsHooksReceiver/gitlab/<integration-id>`
   (unverified on 2026.2); the path you read there is the measured path, and it
   is what the Service Auth app below must scope to. Write it back to
   `.agents/planning/2026-11-17-youtrack-server/research/gitlab-integration.md`.
4. Do C3 promptly, before GitLab's next delivery. Deliveries that hit Access
   without it fail, and 40 consecutive failures disable the hook permanently
   (see Failure handling below):
   - create the Cloudflare service token (1 year, expiry alert on);
   - create a path-scoped **Service Auth** Access app on the measured path:
     Include = the service token, Require = GitLab's source ranges
     `34.74.90.64/28` and `34.74.226.0/24`;
   - add that app's AUD to the Protect-with-Access list on the tunnel hostname;
   - on the YouTrack-made hook add the two custom headers `CF-Access-Client-Id`
     and `CF-Access-Client-Secret` (GitLab masks the values in *Recent events*);
   - click GitLab's **Test** on the hook: a 2xx re-enables it if it was paused.
5. Click *Import commits and open pull requests* once on the integration, to
   catch up history from before it existed, then link the integration on the
   project or group.
6. Persistence test: in YouTrack disable then enable the integration, and look
   at the hook's headers again. YouTrack may re-create its hook and drop the
   hand-added headers. If they are gone, do not improvise: take the R2.3
   fallback through a design addendum and a new plan row.

Failure handling. GitLab disables a hook temporarily after 4 consecutive
failures (backing off up to 24 hours) and permanently after 40 consecutive
failures; only a 2xx from **Test** re-enables a disabled hook. A Cloudflare
login redirect or a 403 counts as a failure, so a broken Service Auth app can
kill the hook within 40 pushes. Missed commits are recovered with *Import
commits and open pull requests* (outbound only, so it needs no inbound path).

## Upgrade

Operator-run. Upgrades are forward-only: the base URL is baked into hooks, OAuth
and MCP, and the upgrade guard refuses a pin older than the deployed image.
Rolling back a failed upgrade is a restore (next section), never a downgrade.

1. Take a backup now: trigger one in *Administration > Database Backup* and wait
   until it finishes. The guard wants the newest archive under 60 minutes old,
   passing `tar -tzf`, with no partial file beside it. The archive must hold files
   under both `hub/` and `youtrack/`.
2. Copy that archive off the VM by hand (see Restore, by-hand off-VM copy). The
   backup phase is deferred, so this copy is the only one that survives the VM.
3. Bump the `youtrack_image` pin (tag and digest together) in
   `ansible/roles/youtrack/defaults/main.yml`.
4. Run the play with the explicit flag. Without it, a newer pin is refused:

   ```
   just play-youtrack -e youtrack_allow_upgrade=true
   ```

   The flag also sets `JETBRAINS_YOUTRACK_UPGRADE_BACKUP_CONFIRMED`, which 2026.3
   and later require before they migrate an older database.

5. Verify: the readiness wait passes, sign in, open LUMO, and run
   `just yt-bootstrap --dry-run` (expect no drift). Then `just play-youtrack`
   again: it drops the confirmation and restarts the container once. A third run
   gives `changed=0`.
6. If it breaks, go to Restore and bring the **old** pin back. Do not lower the
   pin and re-run the play: the guard refuses decreases.

## Restore

Restore is also the rollback for a failed upgrade. It is
untested until the deferred restore drill, so move things aside and never delete
first.

**Monthly check.** Alerting is deferred, so once a month open *Administration >
Database Backup* and confirm the newest archive is under 24 hours old with a
plausible size; on the VM, `tar -tzf` the newest file in
`/srv/youtrack/backups/`. If it is missing or failing, check the disk and the
Quartz cron, and trigger a backup from the UI.

**By-hand off-VM copy.** Before any risky change (an upgrade, a firewall change),
copy the newest archive to another machine, for example
`scp user@192.168.1.112:/srv/youtrack/backups/<newest>.tar.gz ~/`. This stands
in for the deferred off-VM backup.

Procedure:

1. Stop YouTrack: `docker compose stop` in `/srv/youtrack`.
2. Move `data/` and `conf/` aside (for example to `/srv/youtrack/aside-<date>/`)
   and remove `/srv/youtrack/.deployed-image`. Do not delete them yet.
3. Put the archive into `/srv/youtrack/backups/`.
4. Create empty `data/` and `conf/` owned by `13001:13001`. Since 2026.3 the image
   restores from the command line, there is no wizard. Use the image that made the
   archive:

   ```
   cd /srv/youtrack
   docker run --rm -v $PWD/data:/opt/youtrack/data -v $PWD/conf:/opt/youtrack/conf \
     -v $PWD/logs:/opt/youtrack/logs -v $PWD/backups:/opt/youtrack/backups \
     <image> restore /opt/youtrack/backups/<archive>.tar.gz
   ```

   Rolling back to 2026.2 is different: check out the repo at `d843ab5` (its role
   still runs the old `configure` command), start the 2026.2 pin, open the wizard on
   `http://192.168.1.112:8080` from the LAN, choose *Upgrade*, then the backup.
5. Run `just play-youtrack`: it renders `conf/youtrack.jvmoptions` again (base URL,
   port, heap). On 2026.2 the configure stamp lived in `conf/`, so that role
   reapplies too.
6. Verify (sign in, projects present), and only then delete the moved-aside
   copies.

## Token rotation

Two rotations live here. The agent token (C7) is under Agent access ->
Revoke and mint.

### GitLab PAT

The PAT in the VCS integration expires in at most 365 days, and YouTrack has no
bulk rotation, so calendar the renewal and rotate it **per integration**, and
at once after any archive exposure (a leaked backup or config copy).

1. Create the new PAT on GitLab.com (same scopes, same owner) and vault it with
   its expiry date.
2. In YouTrack open the VCS integration and replace the token. Do not delete
   the integration: a fresh integration creates a new hook.
3. Revoke the old PAT in GitLab (the original is inactive at once on rotation).
4. Check: the next commit referencing `LUMO-1` still attaches, and GitLab
   *Recent events* shows 2xx.
5. If a webhook was paused meanwhile, click **Test** (2xx re-enables it), then
   run *Import commits and open pull requests* once.

### Service token and headers

The Cloudflare service token lasts 1 year, with its expiry alert on. Rotate it
before expiry; the headers on the hook are the second half of the job.

1. Create the new service token in Cloudflare and add it to the Service Auth
   app's Include rule next to the old one.
2. Replace `CF-Access-Client-Id` and `CF-Access-Client-Secret` on the hook in
   GitLab *Settings > Webhooks*, then click **Test**: a 2xx proves the new pair.
3. Only then remove the old token from the Include rule and delete it.
   Deleting it first makes every delivery fail, and 40 consecutive failures
   disable the hook permanently.
4. Re-check the Demo: a commit `LUMO-1 test webhook` attaches to LUMO-1.

## Add a project

Not yet written (Step 9).

### Add the second person

Run this only if they join, at any time, before or after go-live. It is
**not a go-live condition**: X1-X7 are proven with the operator alone and
nothing in the exit review waits on it. Step 9 writes and guards this
procedure; it never runs it.

1. Add their email to the C1 and C2 Allow policies (the Access app and the
   OIDC SaaS app), beside the operator's.
2. If they join the tailnet: invite them, then add the D15 grant of DEC-007,
   limited to the youtrack node, so they reach only that node and nothing
   else on the tailnet. Skip this step if they use only a browser through
   Cloudflare Access; the YouTrack app on a phone needs it (step 5).
3. Create their YouTrack account: email = their
   Access email, a random discarded password. OIDC *User creation* stays off.
4. Add their login to the bootstrap `humans` list, then run
   `just yt-bootstrap` (operator-run, with a minted session token, deleted
   afterwards; see Bootstrap).
5. Set up the phone app over the tailnet: server URL
   `https://youtrack.comet-wrasse.ts.net` (it cannot pass Cloudflare Access,
   DEC-012).
6. Verify their OIDC login on the LAN (hosts entry) and off-LAN.

Seats go from 2 to 3 and `humans` from 1 member to 2.

## Break-glass

Use this when Cloudflare is out of the path (Access outage, a broken OIDC app)
or the OIDC login fails. With Cloudflare down, reach YouTrack from the LAN with
the hosts entry below, or from a tailnet device at
`https://youtrack.comet-wrasse.ts.net` (C4c; it does not touch Cloudflare).

1. On the operator machine add this hosts entry, so the name resolves to
   Traefik on the LAN and skips the tunnel:

   ```
   192.168.1.111 track.yoonnation.com
   ```

2. Open `https://track.yoonnation.com` and sign in with the admin username
   and password from the vault (the yoonda admin made in C5, DEC-008), then the
   TOTP code. Use a recovery code if the authenticator is lost. The Hub login
   form is throttled, so do not retry fast; wait out the lockout.
3. Fix the OIDC module or the Access app, then remove the hosts entry.

Agents (Claude Code with the bot token) reach `/mcp` the same way: from a LAN
machine with the hosts entry, or from a tailnet laptop at
`https://youtrack.comet-wrasse.ts.net/mcp`. Token auth involves no redirects, so
the second hostname needs nothing more.

The admin account is local to YouTrack and does not depend on Cloudflare. If
the Free plan lacks the OIDC SaaS app, the R3.2 fallback (the Google auth
module) is the normal path, and this section is the second one.

## Firewall rollback

Use this when a firewall rule locks you out (Traefik answers 502, SSH is
refused). Stop YouTrack first, because stage 0 removes all filtering and the
VM would then run exposed.

1. Stop YouTrack: `docker compose stop` in `/srv/youtrack` (reach the VM from
   the Proxmox console if SSH is refused).
2. Operator-run and gated: set `youtrack_firewall_stage` to `0` (tofu variable,
   `-var youtrack_firewall_stage=0`) and `just apply`. The plan must show only
   VM 112's ipset, options and rules going away.
3. Fix the rule in `tofu/youtrack_firewall.tf`.
4. Roll forward: set `youtrack_firewall_stage` back to `1`, `just apply`, then
   start YouTrack again with `just play-youtrack`. Never leave stage 0 with
   YouTrack running.

## Troubleshooting

### Access-guard check fails

The Access-guard check (C10) is run by hand; nothing polls it. It expects
`https://track.yoonnation.com/`, fetched from off-LAN, to answer with a 30x to
`cloudflareaccess.com`. A failure means that redirect is gone, so
YouTrack may be reachable without Cloudflare Access: treat it as an exposure,
not as an outage. In particular, if the check got a 200 (not the 30x), that is
fail-open: the Access app was deleted or mistyped, and the tunnel path admits
anyone the internal allowlist admits. Check the Access app and its policy, then that **Protect
with Access** is still on for the tunnel hostname. A 403 from cloudflared is the
fail-closed state (safe, but the app is broken). Restore the app or policy and
run the check again.

### Hub's service URLs are greyed out

Hub marks the YouTrack service `immutable`, so its admin page (Server settings
-> Services -> YouTrack) greys out Base URLs and Redirect URIs, even for an
admin. Change them over Hub's REST API instead, with a temporary token that has
the YouTrack Administration scope: read the service first, then
`POST /hub/api/rest/services/<id>?fields=baseUrls,redirectUris` with the edited
lists, read it back, and revoke the token.

Other troubleshooting entries are not yet written (Step 9).

## Go-live checklist

Operator-only. Each line is one exit criterion (design §2.10); tick it only
with evidence recorded in the exit-review table in `implementation/progress.md`.

- [ ] **X1 Build:** VM 112 exists, R1.7 holds, `just test` is green, the base URL is correct, the Free Plan is active, the update check is on and AI is off.
- [ ] **X2 Access:** the operator signs in through Cloudflare OIDC on the LAN and off-LAN; break-glass works with Cloudflare blocked; the phone app logs in over the tailnet at `https://youtrack.comet-wrasse.ts.net` (D6: it cannot pass Access, DEC-012); from outside, YouTrack is unreachable without Access or a service token and the Access-guard check (C10) passes.
- [ ] **X3 Agents:** Claude Code creates and updates an issue and a KB article over `/mcp`, and a delete attempt on a throwaway issue is refused (403).
- [ ] **X4 GitLab:** LUMO IDs render as links, a `LUMO-n` commit and an MR attach through webhook and Service Auth, the headers survive a disable then enable (or the fallback is adopted), and the PAT rotation has been rehearsed.
- [ ] **X5 Backups (L0 only):** the in-app schedule is set (`0 0 2 * * ?`, keep 7, TAR_GZ) and the first archive exists and passes `tar -tzf`.
- [ ] **X6 Runbook:** this runbook is complete and its shape guard is green.
- [ ] **X7 Unverified:** every design §8 D item is measured and written back.

Accepted risk: the backup phase is deferred (design Appendix G: the vzdump to
`/tank`, backup-health alerting, the restore drill) and does not block
go-live. Running live on L0 alone (YouTrack's built-in daily archive on the VM
disk) is an accepted risk; until that phase lands, use the by-hand off-VM copy
in [Restore](#restore) before risky changes.

"Add the second person" is not a go-live condition: run it if and when they
join, before or after go-live.

The go-live decision is the operator's. Record it, with its date, in the
exit-review table. From that date `just play-youtrack` is gated after go-live:
it is operator-run only and no loop runs it.
