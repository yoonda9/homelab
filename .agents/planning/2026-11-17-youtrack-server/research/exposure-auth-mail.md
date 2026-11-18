# YouTrack Server: exposure for non-browser clients, authentication, outbound mail, egress

Researched 2026-11-17. Sources:
- Cloudflare One docs (each page's "last updated" date is given inline)
- GitLab docs (current, unversioned) and the YouTrack Server **2026.2** docs
- Claude Code 2.1.326 CLI help, Claude connector docs, Google and mail-provider pages

Pointers to earlier notes: `reverse-proxy.md` §C6 (exposure options A–D, the GitLab inbound requirement, MCP reachability) and `repo-conventions.md` §4 (one Access app per host, a one-email Allow policy, Plex excluded). This note doesn't repeat them.

## Summary

Cloudflare Access can keep `youtrack.yoonnation.com` behind Google SSO while letting machines through on narrow terms:
- A second self-hosted Access app on a **more specific path** takes precedence over the host-wide app.
- That app can use **Bypass** (for example, only GitLab.com's published source ranges) or **Service Auth** (a service token in `CF-Access-Client-Id`/`CF-Access-Client-Secret`).

GitLab.com webhooks can carry those headers. Custom webhook headers have been GA since GitLab 17.0, but YouTrack creates the webhook itself, so the headers would be a manual, Unverified-to-persist edit. **Claude Code** can send them (`-H` is repeatable) next to YouTrack's own `Authorization: Bearer` token. **Cloud MCP connectors** can't send arbitrary headers. The **YouTrack mobile app** needs a "publicly accessible" server for push and logs in through the phone's browser, so behind Access it's expected to fail (Unverified). Over Tailscale it should work without push.

On authentication:
- Built-in Hub can **require TOTP/FIDO2 2FA for all users** via the All Users group.
- Login throttling exists, but its JVM switch **defaults to off**.
- GitLab sign-in is available either as a pre-configured module (which asks for the broad `api` scope) or as a least-privilege OIDC module (2026.1+).

For mail, a dedicated Gmail account with an app password works with zero DNS work. A transactional provider (Resend, Brevo, or Cloudflare Email Sending in beta) needs SPF/DKIM records on `yoonnation.com`.

**Recommended exposure:**
- Tunnel + Access for browsers, with both users' emails in the Allow policy
- Tailscale for phones and the Claude Code laptop
- a Service Auth path app for the GitLab webhook only if the GitLab VCS integration is wanted

```mermaid
flowchart LR
  subgraph Clients
    BR["Browser off-LAN"]
    TS["Tailnet device: phone app, laptop<br/>split DNS: youtrack to 192.168.1.111"]
    CC["Claude Code off-LAN<br/>-H CF-Access-Client-Id/Secret<br/>-H Authorization: Bearer perm token"]
    GL["GitLab.com webhook<br/>from 34.74.90.64/28, 34.74.226.0/24<br/>+ custom headers (service token)"]
    CLOUD["claude.ai / ChatGPT connectors<br/>from 160.79.104.0/21 (Anthropic)"]
  end
  subgraph CF["Cloudflare edge"]
    A1["Access app 1: youtrack.yoonnation.com<br/>Allow: 2 emails, Google SSO + MFA"]
    A2["Access app 2: youtrack.yoonnation.com/WEBHOOK-PATH<br/>Service Auth: service token + Require IP = GitLab ranges"]
    A3["Access app 3 (optional): .../mcp<br/>Service Auth: service token for Claude Code"]
  end
  CFD["cloudflared on CT 111"]
  T["Traefik CT 111<br/>:80 youtrack-web twin (tunnel)<br/>:443 youtrack (internal-allowlist)"]
  YT["VM 112 YouTrack :8080<br/>Hub 2FA required, throttling on"]
  BR --> A1 --> CFD
  GL --> A2 --> CFD
  CC --> A3 --> CFD
  CLOUD -- "no CF headers possible: blocked" --x A1
  CFD --> T
  TS --> T
  T --> YT
  YT -- "SMTP 587/465" --> MAIL["smtp.gmail.com or provider"]
  YT -- "HTTPS" --> EXT["gitlab.com API, JetBrains update/AI,<br/>Docker Hub on upgrade"]
```

## 1. Cloudflare Access and non-browser clients

### 1.1 Path-scoped apps with Bypass or Service Auth: yes

- **Path precedence:** "When multiple rules are set for a common root path, the more specific rule takes precedence." A path with no specific rule inherits the parent's rules ([Application paths](https://developers.cloudflare.com/cloudflare-one/access-controls/policies/app-paths/), updated Apr 17, 2026).
  - Limits: "Query strings ... are not supported", "At most one wildcard in between each slash in the Path", and a wildcard path "does not cover the parent path".
- **Pattern:** Cloudflare's own "Bypass a public endpoint" example is "a separate Access application for a sub-path ... then applies a Bypass policy" ([Common Access policies](https://developers.cloudflare.com/cloudflare-one/access-controls/policies/common-policies/), Oct 12, 2026). This fits the repo rule of one app per hostname and never a wildcard: it's a second app on a longer path.
- **Bypass vs Service Auth** ([Access policies](https://developers.cloudflare.com/cloudflare-one/access-controls/policies/), Nov 2, 2026):
  - "Bypass does not enforce any Access security controls and requests are not logged."
  - Bypass can't use identity rules. **IP ranges** is a non-identity selector, so `Bypass + Include IP ranges` is valid.
  - Service Auth enforces "authentication flows that do not require an identity provider IdP login, such as service tokens and mutual TLS".
  - "Bypass and Service Auth policies are evaluated first."
  - Cloudflare's Service Auth example adds a **Require IP range** to a service token ([Common Access policies](https://developers.cloudflare.com/cloudflare-one/access-controls/policies/common-policies/)). Its advice: "maintaining authentication and logging, use a Service Auth policy instead."
- **Blocker: the webhook path is unknown.** YouTrack doesn't document the URL it registers in GitLab ([GitLab Integration](https://www.jetbrains.com/help/youtrack/server/integration-with-gitlab.html), 17 Sep 2026). **Unverified.** Create one integration during the eval and read the URL in *GitLab project > Settings > Webhooks*.
- **Alternative to path scoping:** `-Djetbrains.youtrack.webHooksBaseUrl=<url>` makes YouTrack register webhooks under another base URL ([Configuration Parameters](https://www.jetbrains.com/help/youtrack/server/youtrack-java-start-parameters.html), 17 Sep 2026). A dedicated host such as `yt-hooks.yoonnation.com` can then get its own whole-host Service Auth app. That takes one more tunnel ingress and Traefik router, but it can't accidentally widen the main host's policy.

### 1.2 Service tokens

From [Service tokens](https://developers.cloudflare.com/cloudflare-one/access-controls/service-credentials/service-tokens/), Nov 11, 2026:
- **Credentials:** a Client ID and Client Secret, sent as `CF-Access-Client-Id` and `CF-Access-Client-Secret`. The secret is shown once.
- **Lifetime:** tokens expire after the chosen duration. *Refresh* extends by a year, and "An alert can be configured to notify a week before a service token expires".
- **Single-header option:** a self-hosted app can accept the token as JSON in one header such as `Authorization`. **Don't use it here.** YouTrack's MCP and REST auth already use `Authorization: Bearer <permanent token>` ([MCP Server](https://www.jetbrains.com/help/youtrack/server/model-context-protocol-server.html), 27 Oct 2026), so the two would collide. Keep the two-header pair.
- **Strict mode:** in strict mode Access returns `401`/`403` and no `CF_Authorization` cookie, so every request must carry the headers. Strict mode is on by default for organizations created on or after **2026-10-05**. Older organizations instead get "prompt for an identity provider login" on a failed Service Auth. Which mode this account is in is **Unverified**; check *Zero Trust > Settings*.

### 1.3 GitLab.com webhooks with custom headers: possible, but manual

- **Feature history:** custom headers were introduced in GitLab 16.11 behind a flag and became GA in **17.0**, with "Up to 20 custom headers per webhook". Values are masked in *Recent events* ([Webhooks](https://docs.gitlab.com/user/project/integrations/webhooks/)). The REST endpoint `PUT /projects/:id/hooks/:hook_id/custom_headers/:key` arrived in **17.1** ([Project webhooks API](https://docs.gitlab.com/api/project_webhooks/)).
- **Header rules:** headers must "Contain only alphanumeric characters, periods, dashes, or underscores", so `CF-Access-Client-Id` qualifies.
- **The catch:** YouTrack creates the webhook through GitLab's API (its troubleshooting refers to "the request to create a webhook", [GitLab Integration](https://www.jetbrains.com/help/youtrack/server/integration-with-gitlab.html)). We would add the two headers afterwards by hand or via the API, which needs Maintainer/Owner on the project. Whether YouTrack later re-creates or overwrites the hook and drops the headers is **Unverified**.
- **Failure behaviour on GitLab.com:**
  - "automatically disables project or group webhooks that fail four consecutive times", and permanently after 40 ([Webhooks](https://docs.gitlab.com/user/project/integrations/webhooks/))
  - the timeout is 10 s ([GitLab.com settings](https://docs.gitlab.com/user/gitlab_com/))
  - So an expired service token silently kills the integration. Turn on Cloudflare's expiry alert.
- **Source IPs:** "GitLab.com uses the IP ranges `34.74.90.64/28` and `34.74.226.0/24` ... Connections from webhooks or repository mirroring come from these IP addresses" ([GitLab.com settings](https://docs.gitlab.com/user/gitlab_com/), current docs). That makes `Service Auth (token) + Require IP ranges` a sound policy. An IP-only `Bypass` is the no-manual-header fallback.

### 1.4 MCP clients

- **Claude Code:** the local CLI (2.1.326) help says `-H, --header <header...>  Set headers for HTTP/SSE servers, repeat for more`. So this works:
  ```
  claude mcp add --transport http youtrack https://youtrack.yoonnation.com/mcp \
    -H "CF-Access-Client-Id: …" -H "CF-Access-Client-Secret: …" -H "Authorization: Bearer perm:…"
  ```
  - `.mcp.json` `headers` support `${VAR}` expansion, and `headersHelper` can produce headers from a script at connect time ([Claude Code MCP docs](https://code.claude.com/docs/en/mcp)).
  - YouTrack's MCP endpoint accepts a permanent token or OAuth via CIMD, but "doesn't support OAuth Dynamic Client Registration" ([MCP Server](https://www.jetbrains.com/help/youtrack/server/model-context-protocol-server.html), 27 Oct 2026).
  - Through Access, prefer **permanent token + service token**. The OAuth path's token calls from the CLI would also hit Access. That's an inference, **Unverified**.
  - Cloudflare's alternative is `cloudflared access login`, sent as a `cf-access-token` header. It is user-bound, needs a browser login, and expires with the session ([Authenticate coding agents](https://developers.cloudflare.com/cloudflare-one/access-controls/authenticate-agents/), Apr 15, 2026).
- **Cloud connectors (claude.ai, Claude Desktop/mobile):**
  - Traffic comes from Anthropic's cloud, "`160.79.104.0/21`".
  - Auth is OAuth (DCR/CIMD), or `static_headers`, which is "in beta and available to a limited set of organizations". Header names outside `authorization`/`x-api-key`/`x-auth-token` need Anthropic's approval ([Claude connector authentication](https://claude.com/docs/connectors/building/authentication.md)).
  - So connectors can't present `CF-Access-*` headers in practice. The only route would be a `Bypass + IP 160.79.104.0/21` app on `/mcp` *and* on whatever Hub OAuth/discovery paths CIMD uses (**Unverified paths**). That exposes YouTrack's own auth to the internet from that range.
  - The YouTrack MCP page says a private site needs "an MCP client that runs inside the network". ChatGPT needs the endpoint "over the public internet".
  - **Treat cloud connectors as out of scope** unless the install is made public.

### 1.5 YouTrack mobile app behind Access: fails (measured 2026-11-18)

- **Measured (design §8 D6, DEC-012):** through the Cloudflare edge, `/api/config`, `/hub/api/rest/oauth2/auth` and `/hub/api/rest/oauth2/token` all answer 302 to the team domain's Access login. The app's first call is an unauthenticated `GET /api/config`, and its token call is native. It sends neither the `CF_Authorization` cookie nor `CF-Access-*` headers (youtrack-mobile HEAD `eb30933`: `src/components/config/config.ts`, `src/components/auth/auth-base.ts`, `oauth2-helper.ts`). This install's `ring.url` is the relative `/hub`, which the app prefixes with the URL the user typed (`handleRelativeUrl`). So the app works from whatever host it is pointed at, and the phone uses the ts.net node (design C4c). The split-DNS bullet below predates DEC-004/DEC-007.

- **App requirements** ([YouTrack Mobile](https://www.jetbrains.com/help/youtrack/server/youtrack-mobile.html), 17 Sep 2026):
  - "Your YouTrack server is publicly accessible"
  - certificates must be "signed by a known authority"
  - client certificates aren't supported
  - login goes to "a login form in your mobile browser". For 2FA, use "Log in with Browser" or an application password
- **Push:** "only available when your installation is accessible over the internet", via JetBrains' *konnector* service on AWS. "The static incoming IP for konnector is `34.241.222.184`" (same page).
- **Why Access breaks it:**
  - No source documents YouTrack Mobile with Cloudflare Access.
  - The app's API calls come from the app, not the browser that holds the `CF_Authorization` cookie, and the app has no custom-header setting.
  - Community reports for other apps (e.g. [Home Assistant + Access](https://community.home-assistant.io/t/cloudflare-access-and-the-android-app/155372)) show this pattern failing. Those are not primary sources: **Unverified for YouTrack; test in the eval.**
- **On Tailscale:** the phone resolves the same hostname to 192.168.1.111, and the LE wildcard is "signed by a known authority". Everything except push should work (**Unverified**). Push would additionally need konnector's IP let in, through an Access `Bypass + IP 34.241.222.184` path app. The paths konnector calls are **Unverified**.

### 1.6 Tailscale-only for the two humans

- **Plan:** the Personal plan is "$0 for up to 6 users", with "Unlimited user devices", but "free tier plan for non-commercial use" ([Tailscale pricing](https://tailscale.com/pricing), no date shown). If the 2-person team is commercial, a paid plan applies.
- **Setup:** add a `youtrack` split-DNS override (`tailscale-split-dns.md`). Traefik's `internal-allowlist` already admits `100.64.0.0/10`.
- **Coverage:**
  - It covers browsers, the mobile app (minus push) and Claude Code with only the Bearer token.
  - It does nothing for GitLab.com or cloud connectors.

## 2. Exposure options matrix

The rows extend reverse-proxy.md §C6: A = internal-only, D = tunnel, C = split, B = public.

| Option | Browser on LAN | Browser off-LAN | Mobile app | GitLab.com webhooks | Claude Code MCP, laptop off-LAN | Cloud MCP connectors | Attack surface |
|---|---|---|---|---|---|---|---|
| **A. Internal-only** (LAN + Tailscale) | Yes¹ | Only via Tailscale | Via Tailscale, no push (U) | No | Via Tailscale (Bearer only) | No | Smallest: LAN + tailnet; YouTrack login never internet-facing |
| **D. Tunnel + Access, browsers only** (today's dashboard pattern) | Yes¹ | Yes, Google SSO + MFA, then YouTrack login | No (U); use Tailscale | No | Via Tailscale only | No | Cloudflare-authenticated users only; second email must be in policy |
| **D+. Tunnel + Access + Service Auth path apps** (webhook path; optional `/mcp`) | Yes¹ | Yes | Via Tailscale, no push (U) | Yes, with service-token custom headers + GitLab IP Require. Manual header step; persistence U | Yes, with `-H` service token + Bearer | No | D, plus one or two paths open to a token holder from known IPs; token expiry and rotation to manage |
| **C. Public webhook-only router** (`webHooksBaseUrl` → separate host, grey DNS → home IP :443 → Traefik path router + GitLab IP allowlist) | Per main host | Per main host | Per main host | Yes, no manual headers | Per main host | No | One YouTrack path on the existing Plex :443 port-forward, IP-allowlisted. No Cloudflare logging on that path |
| **B. Fully public** (Plex pattern) | Yes | Yes | Yes, with push | Yes | Yes (Bearer) | Yes (OAuth/CIMD) | All of YouTrack (Hub login, REST, `/mcp`) on the internet. Relies on YouTrack's own 2FA, throttling (off by default) and patching |

¹ How LAN clients resolve `youtrack.yoonnation.com` is open (reverse-proxy.md Q2). Without a LAN DNS override they hairpin through the tunnel and Access.

**Recommendation: D+ (with A for phones).**
- Browsers get Access SSO, and both users' emails go in the youtrack Allow policy.
- Phones use the YouTrack app over Tailscale.
- Claude Code off-LAN uses a service token plus Bearer, or simply Tailscale.
- Add the webhook Service Auth app only if GitLab VCS linking is wanted.
- Fall back to **C** if the manual GitLab header step doesn't survive YouTrack's webhook management.
- Skip cloud connectors; making the whole install public (B) for them isn't justified for two users.

## 3. Authentication in YouTrack (built-in Hub)

- **Local accounts:**
  - The Hub auth module's *Registration* "Enables the creation of accounts for users who register themselves". **Turn it off** ([Hub Auth Module](https://www.jetbrains.com/help/youtrack/server/hub-auth-module.html), 17 Sep 2026).
  - Password policy offers No Policy / Weak / Good / Very Strong, defined by entropy, for the Hub module only. The default isn't stated (**Unverified**) ([Set a Password Policy](https://www.jetbrains.com/help/youtrack/server/set-a-password-policy.html), 17 Sep 2026). Safeguard says "set the Password Strength to Good or Very Strong".
  - *Email verification* is "recommended" ([Common Settings](https://www.jetbrains.com/help/youtrack/server/auth-module-common-settings.html), 17 Sep 2026) and needs SMTP (§4).
- **2FA** ([App-based Authentication](https://www.jetbrains.com/help/youtrack/server/2fa-with-app.html), 17 Sep 2026):
  - TOTP apps ("compatible with any app that accepts a QR code or key") come with one-time recovery codes.
  - The second factor is requested "only ... for password-based logins". Google/GitHub-type modules don't prompt for it.
  - "You can still use a permanent token ... without having to disable 2FA". Basic auth to the Hub REST API "doesn't work with 2FA enabled". Use an application password for devices without 2FA.
  - FIDO2 hardware tokens are the other choice, limited to one 2FA type per user ([Token-based Authentication](https://www.jetbrains.com/help/youtrack/server/2fa-with-token.html); from a search snippet, page not fetched, **Unverified**).
  - **Enforce it for everyone:** *Access Management > Groups > All Users > Settings > Two-factor authentication: Required*. Users who skip setup get access that is "severely restricted" ([Require 2FA](https://www.jetbrains.com/help/youtrack/server/require-two-factor-authentication.html), 17 Sep 2026).
- **Throttling and banning:**
  - *Common Settings > Throttling by Login* covers Max failures per login, Max logins, Cooldown period/value and Trusted logins. Once triggered, attempts are rejected "even with the correct password" until cooldown, or until a reCAPTCHA is solved if configured ([Common Settings](https://www.jetbrains.com/help/youtrack/server/auth-module-common-settings.html)).
  - The JVM parameter `jetbrains.hub.auth.login.throttling.enabled` **defaults to `false`** ([Configuration Parameters](https://www.jetbrains.com/help/youtrack/server/youtrack-java-start-parameters.html), 17 Sep 2026). Set it with `configure -J-Djetbrains.hub.auth.login.throttling.enabled=true`, then enable the UI toggle. How the parameter and the toggle interact is **Unverified**.
  - The docs disagree on scope: Safeguard says limits apply "per IP address", while Common Settings says per login.
  - Banning: Safeguard says "Delete or ban unnecessary user accounts".
- **Guest:** untick "Enable login as guest" in the wizard (install-and-upgrade.md §B3). Safeguard also says to "Limit the permissions that are available to the Guest user account", or revoke its Global role or ban it.
- **External sign-in:**
  - **Google module:** offers "Restricted domains and emails", a *User creation* toggle and auto-join groups. Accounts match on "email address or username" ([Google Auth Module](https://www.jetbrains.com/help/youtrack/server/google-authentication-module.html), 17 Sep 2026).
  - **GitLab module (pre-configured OAuth 2.0)** ([GitLab Auth Module](https://www.jetbrains.com/help/youtrack/server/gitlab-auth-module.html), 17 Sep 2026):
    - Asks for the **`api`** and `read_user` scopes. `api` is broad read/write access to each user's GitLab account.
    - "YouTrack ties the GitLab user to the existing YouTrack user if a matching email address or username is found." This is a **username-collision risk**: a stranger's GitLab.com username equal to a local login. That's an inference.
    - No group mapping.
    - The redirect URI must be updated if the base URL changes.
    - The page doesn't say whether it targets GitLab.com or self-managed.
  - **Least-privilege alternative: the OpenID Connect module.** It "replace[s] OpenID 2.0" from 2026.1 and supports a discovery URL, scopes, claim mapping and a *User creation* toggle ([OpenID Connect Auth Module](https://www.jetbrains.com/help/youtrack/server/openid-connect-authentication-module.html), 17 Sep 2026).
    - Point it at `https://gitlab.com/.well-known/openid-configuration` with scope `openid` (+ `email`).
    - GitLab returns `nickname`/`preferred_username`. `email` is returned "only if the application has access to the `email` scope and the user's public email address" ([GitLab as OIDC provider](https://docs.gitlab.com/integration/openid_connect_provider/)), so a user without a public email may not match (**Unverified**).
    - Pre-create both users, turn *User creation* off, and keep 2FA enforced on GitLab.com, since YouTrack won't ask for a second factor on these logins.
- **Safeguard checklist for an internet-reachable install** ([Safeguard Your Installation](https://www.jetbrains.com/help/youtrack/server/secure-your-installation.html), 27 Oct 2026). Items not already covered by reverse-proxy.md:
  - keep the latest version
  - firewall, opening only the ports needed
  - an **egress firewall** that blocks private ranges and metadata endpoints (SSRF)
  - TLS 1.2+
  - a non-root service account (the image's 13001)
  - **full-disk encryption**, because "The database ... is not encrypted" (VM 112's `local-lvm` disk is not encrypted today; a decision)
  - a fixed CORS origin list
  - required 2FA, Good+ password strength, email verification, reCAPTCHA if registration is open, login rate limits
  - no auto-join with open registration, least privilege, few System Admins, no shared default admin
  - backups (backup-restore.md)
  - audit events, `security.log`/`hub-login.log` monitoring, central log copies

## 4. Outbound mail

- **Where:** *Administration > Server Settings > Global Settings > Notifications*, *Email notifications* on ([Connect YouTrack to an Email Service](https://www.jetbrains.com/help/youtrack/server/enable-email-notifications.html), 23 Jul 2026).
  - Fields: server address and port, *Connect anonymously*, username and password, *SSL key*, *From address*, optional *Reply-to*, and *Send test message*.
  - Microsoft 365 uses the Graph API instead of SMTP.
  - For Gmail the page says to "generate and use an application-specific password", which needs 2-Step Verification.
  - These are UI settings, so they live in the database and a restore carries them (inference; see the staging caution in backup-restore.md §3).
  - Mail can't use YouTrack's HTTP proxy: "notification services and mailbox integrations are not capable of routing traffic through a proxy server" ([Proxy Configuration](https://www.jetbrains.com/help/youtrack/server/proxy-configuration.html), 17 Sep 2026).
- **What two people need:**
  - Password-reset links (Hub "Password restore" emails a reset link; [Hub Auth Module](https://www.jetbrains.com/help/youtrack/server/hub-auth-module.html))
  - email verification
  - **backup-failure notices** to the admin ([Database Backup](https://www.jetbrains.com/help/youtrack/server/back-up-the-database.html))
  - @mentions and Star-tag subscriptions. Older default subscriptions like "Assigned to me" "were replaced with options to add the Star tag", and own changes are off by default ([Notifications](https://www.jetbrains.com/help/youtrack/server/notifications.html), 17 Sep 2026)
  - Everything else can stay in the in-app notification centre.
- **Options for sending to Gmail addresses:**

| Option | Limits / cost | DNS work on `yoonnation.com` | Notes |
|---|---|---|---|
| **Dedicated Gmail account + app password** | `smtp.gmail.com`, 587 TLS or 465 SSL ([Google: send from an app](https://knowledge.workspace.google.com/admin/gmail/send-email-from-a-printer-scanner-or-app?hl=en), updated 2026-11-10). Personal Gmail errors after "more than 500 emails sent in a day" ([Gmail limits](https://support.google.com/mail/answer/22839?hl=en)) | None (From = the Gmail address) | Google: "App passwords aren't recommended". Unavailable with Advanced Protection or security-key-only 2SV ([App passwords](https://support.google.com/accounts/answer/185833?hl=en)). An app password is a full-mailbox credential, so use a **new** account, not a personal one |
| **Resend** free | 3,000/month, "limited to 100 emails per day", 3 domains, SMTP relay yes ([pricing](https://resend.com/pricing)) | SPF + DKIM (provider records) | Good fit for a subdomain such as `notify.yoonnation.com` |
| **Brevo** free | 300/day, SMTP relay `smtp-relay.brevo.com:587`. **Unverified**: brevo.com pages didn't render; figures are from Brevo search snippets | SPF + DKIM | |
| **SMTP2GO** free | "up to 1,000 emails per month". Signup rejects public-domain emails such as Gmail ([pricing](https://www.smtp2go.com/pricing/)) | SPF + DKIM | |
| **Cloudflare Email Sending** (Beta) | SMTP `smtp.mx.cloudflare.net:465`, user `api_token`, password an API token with *Email Sending: Edit* ([changelog](https://developers.cloudflare.com/changelog/post/2026-06-08-smtp-submission/), Jun 8, 2026). Arbitrary recipients need **Workers Paid** (3,000/month included, then $0.35/1k). "Sends to verified destination addresses are free ... on any plan" ([pricing](https://developers.cloudflare.com/email-service/platform/pricing/), Jun 9, 2026; [limits](https://developers.cloudflare.com/email-service/platform/limits/), Oct 30, 2026) | Domain already on Cloudflare; "automatic DKIM and ARC signing" | The pricing table also lists Workers Free as "Not available". Whether two verified Gmail destinations work over SMTP on the free plan is **Unverified**. Beta |

- **Gmail's receiving rules for all senders** ([Email sender guidelines](https://support.google.com/mail/answer/81126?hl=en), in effect since 2024-02-01):
  - "Set up SPF or DKIM", valid forward and reverse DNS, TLS, and spam rate below 0.3%.
  - DMARC and alignment are required only for 5,000+/day.
  - For a provider sending as `@yoonnation.com`: add its SPF include and DKIM records in Cloudflare DNS. That is manual, because the repo doesn't manage DNS. Also add a `p=none` DMARC record for visibility.
  - Mail records must be DNS-only (grey). That's general practice, **Unverified** for each provider.
- **Inbound mail (optional, skip for now):** mailbox integration supports "only POP/POPS and IMAP/IMAPS" and creates issues from messages ([Mailbox Integration](https://www.jetbrains.com/help/youtrack/server/mailbox-integration.html); quoted from a search snippet, page not fetched). It's the basis of helpdesk email channels. It needs a dedicated mailbox and isn't worth it for two people.

## 5. Egress needs of VM 112 (input for a firewall policy)

| Destination | Port | Needed for | Source / status |
|---|---|---|---|
| Ubuntu archive/security mirrors | 80/443 | OS patches (Safeguard: "Install security updates") | Hostnames depend on the template's apt sources, **Unverified** |
| `download.docker.com` | 443 | Docker Engine apt repo (`geerlingguy.docker`) | Role default, **Unverified** for this config |
| `registry-1.docker.io`, `auth.docker.io`, `production.cloudfront.docker.com` | 443 | Image pulls at install and upgrade only | [Docker allowlist](https://docs.docker.com/desktop/setup/allow-list/). Blob CDN hosts observed elsewhere (`production.cloudflare.docker.com`) are **Unverified**: measure with a pull |
| JetBrains update check | 443 | *Update Info*. Can be disabled with `jetbrains.youtrack.disableCheckForUpdate=true` ([Configuration Parameters](https://www.jetbrains.com/help/youtrack/server/youtrack-java-start-parameters.html)) | Hostname **Unverified**: capture DNS during the eval |
| Usage statistics | 443 | Off unless chosen in the wizard (`statistics-upload` default `false`) | Hostname **Unverified** |
| JetBrains AI | 443 | Only if enabled. Needs "outbound connections" and a CA-signed cert ([JetBrains AI](https://www.jetbrains.com/help/youtrack/server/jetbrains-ai.html), 17 Sep 2026) | Hostnames not documented, **Unverified** |
| `gitlab.com` | 443 | VCS integration API (token scopes `api`, `read_repository`), GitLab/OIDC sign-in token exchange | [GitLab Integration](https://www.jetbrains.com/help/youtrack/server/integration-with-gitlab.html), [GitLab Auth Module](https://www.jetbrains.com/help/youtrack/server/gitlab-auth-module.html) |
| Google OAuth endpoints | 443 | Only if the Google module is used | Hostnames **Unverified** |
| SMTP host (e.g. `smtp.gmail.com`) | 587 or 465 | Notifications, resets, backup alerts. Not proxyable | §4 |
| reCAPTCHA verification | 443 | Only if reCAPTCHA is configured | **Unverified** |
| JetBrains konnector (`34.241.222.184`) | ? | Mobile push. Documented as konnector's "incoming" IP; the outbound need is **Unverified** | [YouTrack Mobile](https://www.jetbrains.com/help/youtrack/server/youtrack-mobile.html) |
| LAN resolver / NTP | 53/123 | Basics | Per `dns_servers` in tofu |

- **Deny:** RFC1918 except the resolver, plus link-local and metadata. Safeguard: "block private networks and cloud metadata endpoints unless an integration needs them". YouTrack never needs to *initiate* connections to CT 111; Traefik connects inbound.
- **Enforcement choice:**
  - The PVE VM firewall (`OUT` rules, the `gitlab_runner_firewall.tf` pattern) works on IPs. CDN-backed hosts (Docker Hub, Google, JetBrains) don't fit IP rules.
  - A pragmatic policy is "allow 443 and 587/465 to the internet, deny RFC1918, link-local and metadata".
  - The stricter option is a hostname-aware HTTP proxy via the documented `https.proxyHost` JVM properties ([Proxy Configuration](https://www.jetbrains.com/help/youtrack/server/proxy-configuration.html)), with SMTP still allowed directly.

## Open questions / decisions for the user

1. **Exposure:** D+ (Access for browsers, Tailscale for phones, Service Auth only where needed), A (Tailscale only), or C/B?
2. **GitLab.com VCS integration:** is it a must? If so, accept the manual custom-header step on the webhook (and a test that it persists), or use the `webHooksBaseUrl` public-router option C?
3. **Second user:** add their email to the youtrack Access policy, put them on the tailnet, or both? Is the use non-commercial (Tailscale Personal terms)?
4. **Mobile app:** acceptable to use it only over Tailscale, without push?
5. **Identity:** local Hub accounts with enforced TOTP, or GitLab as the identity source? If GitLab: the OIDC module with `openid email` (least privilege) or the GitLab module with `api` scope?
6. **Throttling:** enable `jetbrains.hub.auth.login.throttling.enabled=true` plus the UI toggle from day one?
7. **Mail:** a dedicated Gmail account with an app password (no DNS), or a provider (Resend/Brevo/Cloudflare) with SPF/DKIM/DMARC records added to `yoonnation.com`?
8. **JetBrains AI and update check:** on or off? This decides two egress lines and whether usage data leaves the host.
9. **Egress enforcement:** PVE firewall "internet yes, RFC1918 no", an HTTP proxy, or no egress policy?
10. **Service tokens:** what lifetime, who holds them (each laptop vs the vault), and turn on Cloudflare's expiry alert?
11. **Disk encryption for VM 112** (Safeguard recommends it): needed, or is the threat model "home server, physical access = game over" accepted?

## Addendum (2026-11-17, during requirements Q5): Cloudflare Access as YouTrack's OIDC provider

- **Cloudflare Access can be a generic OIDC IdP.** It issues a per-app Client ID, Client secret and Issuer `https://<team>.cloudflareaccess.com/cdn-cgi/access/sso/oidc/<client-id>`, plus a discovery URL. "By default, Cloudflare Access passes all standard claims that are included in the openid, email, profile, and groups scopes." PKCE is optional. "All Access applications are deny by default -- a user must match an Allow policy". Refresh re-checks policies. Source: [Generic OIDC application](https://developers.cloudflare.com/cloudflare-one/access-controls/applications/http-apps/saas-apps/generic-oidc-saas/).
  - **Unverified:** whether it's on the Zero Trust **Free** plan; the page doesn't say.
  - **Unverified:** whether it can coexist with the self-hosted app gating the same hostname. It's a separate app type, so it should.
- **YouTrack's OIDC module works with any generic provider.** It discovers the provider configuration automatically or takes manual endpoints, and the Attribute Mapping tab sets the user identifier, name and email claims. *User creation* can be switched off. For third-party modules, "the configuration and enrolment in two-factor authentication is also managed in the external service, not YouTrack." Sources: [OpenID Connect Auth Module](https://www.jetbrains.com/help/youtrack/server/openid-connect-authentication-module.html), [Auth Modules](https://www.jetbrains.com/help/youtrack/server/managing-auth-modules.html).
- **No header-trust module:** the Auth Modules page lists OAuth 2.0, SAML, LDAP and OpenID modules, and none that trusts a proxy header such as `Cf-Access-Jwt-Assertion`.
- **Egress:** YouTrack needs HTTPS to `<team>.cloudflareaccess.com` for the token and JWKS calls. That's an inference from the OIDC code flow.

## Addendum (2026-11-17, during requirements Q6): YouTrack's security track record (why Access stays in front)

Source: the NVD CVE API, `https://services.nvd.nist.gov/rest/json/cves/2.0?keywordSearch=YouTrack`, fetched 2026-11-17. Counts include only CVEs whose description names YouTrack, grouped by publish year, and some apply only to YouTrack Cloud (e.g. a cross-tenant token cache). JetBrains' own bulletin page wouldn't render for the fetcher. CISA KEV lists **no** YouTrack CVE as exploited in the wild. All 4 JetBrains entries in KEV are TeamCity, including the pre-auth CVE-2023-42793 and CVE-2024-27198, both used by ransomware ([KEV, vendor JetBrains](https://www.cisa.gov/known-exploited-vulnerabilities-catalog?f%5B0%5D=vendor_project%3A953)).

| Year | YouTrack CVEs |
|---|---|
| 2023 | 4 |
| 2024 | 28 |
| 2025 | 11 |
| 2026 (to Nov 17) | **96** |

Over 2023–2026 there were 139 in total: 3 Critical, 32 High, 80 Medium, 24 Low. 28 needed **no privileges**.

**Critical, unauthenticated, all in 2026:**
- **CVE-2026-62422** (CVSS 10.0, 2026-07-14): "authentication bypass via direct database access leading to administrative access".
- **CVE-2026-75045** (9.1, 2026-08-17): "an unauthenticated attacker could download database backups via shared draft signature".
- **CVE-2026-86478** (9.8, 2026-09-07): "improper authentication in YouTrack Helpdesk allowed unauthenticated account takeover via a self-asserted email address".

**High, no privileges needed (selected, 2026):**
- CVE-2026-100277 (8.9): account takeover by replaying a notification signature.
- CVE-2026-103493 (8.1): stored XSS via Mermaid/LaTeX.
- CVE-2026-123327 (7.5): the saved-query endpoint disclosed issue descriptions.

**Reading:**
- The pinned `2026.2.19840` postdates every fix above.
- Critical pre-auth bugs arrived roughly monthly in mid-2026 (Jul, Aug, Sep).
- Behind Cloudflare Access (or Tailscale), an unauthenticated internet attacker never reaches YouTrack's code, so this whole class is unreachable from the internet. Public exposure instead depends on patching faster than exploitation, but this repo pins images by hand, so the patch lag is whatever the operator's attention allows.
- The Service Auth webhook path in Q1 keeps that property, because no request reaches YouTrack without the service token *and* a GitLab source IP.
