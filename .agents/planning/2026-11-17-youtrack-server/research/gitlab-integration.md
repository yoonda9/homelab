# YouTrack Server 2026.2 and GitLab.com: VCS integration, link rendering, webhook delivery

Researched 2026-11-17. Sources:
- YouTrack Server **2026.2** docs (page dates are given inline).
- JetBrains' public tracker (`youtrack.jetbrains.com/issue/JT-*`), read through its public REST API.
- docs.gitlab.com, fetched 2026-11-17. The docs site's current version was 19.5 (`docs.gitlab.com/versions.json`).
- Cloudflare One docs.

Exposure options and the Traefik side are in `reverse-proxy.md` §C6. The Cloudflare Access setup is in `repo-conventions.md` §4. This note doesn't repeat them.

## Summary

There are two separate integrations:
- **GitLab → YouTrack ("YouTrack" integration in GitLab).** GitLab renders `ABC-12` as a link. It is Free tier on GitLab.com, can be set as a group default, and needs no inbound access to YouTrack.
- **YouTrack → GitLab ("VCS Integration" in YouTrack).** YouTrack calls GitLab's API with an access token and **creates a project webhook** that pushes commits and merge requests back to YouTrack. That push is the part that needs YouTrack reachable from the internet.

Key facts:
- **Token on gitlab.com Free.** The YouTrack docs prefer project or group access tokens, but on GitLab.com those **need Premium/Ultimate**. On Free the only option is a **personal access token** (`api`, `read_user`, `read_repository`). Its owner must be Maintainer to create hooks. It expires in at most 365 days, and YouTrack has no bulk token rotation (JT-83179, open).
- **Webhook path.** It is not documented. JetBrains' tracker shows **`<base-url>/api/vcsHooksReceiver/gitlab/<integration-id>`**, with a YouTrack-generated secret token (GitLab case from 2021, same pattern for Gitea/Generic in 2024). **Unverified on 2026.2**: read it from GitLab's Webhooks page after the first setup.
- **Commit commands.** `#ABC-12 Fixed` (or `^ABC-12 …`) runs **as the YouTrack user whose email matches the commit author's email**. If no email matches, YouTrack falls back to the GitLab profile *Name* listed in that user's Hub "VCS usernames". The author must be in the integration's Committers group.
- **No-inbound fallbacks.** These only partly replace webhooks:
  - the manual *Import commits and open pull requests* action (outbound only)
  - adding commits by hash, in the UI or via `POST /api/issues/{id}/vcsChanges`
- **GitLab.com webhooks:**
  - They come from `34.74.90.64/28` and `34.74.226.0/24`.
  - **Custom headers** are GA since GitLab 17.0, so they can carry a Cloudflare Access service token.
  - There is no documented automatic retry.
  - A hook is auto-disabled after 4 consecutive failures (temporarily, backing off up to 24 h) and **permanently after 40**.

```mermaid
sequenceDiagram
    autonumber
    actor Dev as Developer
    participant GL as GitLab.com
    participant CF as Exposure layer (Cloudflare edge + Access, or WAN port)
    participant TR as Traefik (CT 111, websecure)
    participant YT as YouTrack (VM 112)
    participant BR as Browser
    Note over YT,GL: One-time setup: YouTrack VCS Integration calls the GitLab API with a PAT (api, read_user, read_repository) and creates a project hook at its base URL (or webHooksBaseUrl) plus /api/vcsHooksReceiver/gitlab/ID with a secret token
    Dev->>GL: git push (commit message "ABC-12 fix" and/or a command line such as "hash ABC-12 Fixed")
    GL->>CF: POST webhook from 34.74.90.64/28 or 34.74.226.0/24 with X-Gitlab-Token (+ optional custom headers), 10 s timeout
    alt exposure layer admits it (Access bypass by IP, or service-token headers, or public router)
        CF->>TR: forward to youtrack.yoonnation.com (tunnel :80 twin or :443)
        TR->>YT: /api/vcsHooksReceiver/gitlab/ID
        YT-->>GL: 2xx
        YT->>YT: match author email to a user, attach commit/MR to ABC-12, apply command if author is in Committers
    else blocked (Access login redirect, allowlist, timeout)
        CF-->>GL: 302/403/timeout counts as a failure
        Note over GL: 4 consecutive failures = temporarily disabled, 40 = permanently disabled
        Note over YT: fallback: admin runs Import commits and open pull requests (outbound pull)
    end
    Note over GL,BR: Independent of the above: GitLab "YouTrack" integration
    BR->>GL: view commit / MR / comment
    GL-->>BR: renders ABC-12 as link to https://youtrack.yoonnation.com/issue/ABC-12
    BR->>TR: follows link (LAN, Tailscale or Access-authenticated browser)
```

## 6.1 YouTrack-side VCS integration with gitlab.com

### Token type, scopes and expiry

- **What YouTrack accepts.** Personal, project or group access tokens. The docs discourage personal tokens "as it ties the integration to an account that belongs to a single person". Scopes:
  - project and group tokens: `api` + `read_repository`, with the Owner or Maintainer role
  - personal tokens: `api`, `read_user` and `read_repository`

  "You can use a single access token to set up multiple integrations." Setting up the connection needs the YouTrack *Update Project* permission. Sources: [GitLab Integration](https://www.jetbrains.com/help/youtrack/server/integration-with-gitlab.html) and [Integrate with GitLab](https://www.jetbrains.com/help/youtrack/server/integrate-project-with-gitlab.html), both 17 Sep 2026.
- **GitLab.com tier gate (key constraint).** "On GitLab.com, project access tokens require a Premium or Ultimate subscription", and group access tokens likewise; they are "not available during a trial" ([project tokens](https://docs.gitlab.com/user/project/settings/project_access_tokens/), [group tokens](https://docs.gitlab.com/user/group/settings/group_access_tokens/)). **On GitLab.com Free the only usable type is a personal access token.** JetBrains staff met the same question in [JT-75896](https://youtrack.jetbrains.com/issue/JT-75896) and redirected it to GitLab.
- **Role the PAT's owner needs.** GitLab's hooks API requires "the Maintainer or Owner role for the project" ([Project webhooks API](https://docs.gitlab.com/api/project_webhooks/)).
  - YouTrack's troubleshooting table says "Guest access is sufficient" for the *connect* error ([GitLab Integration](https://www.jetbrains.com/help/youtrack/server/integration-with-gitlab.html)). That conflicts with the hook-creation requirement.
  - Use Maintainer. That Guest is enough for anything at all is **Unverified**.
- **Dedicated GitLab account option.** A dedicated "youtrack-bot" GitLab.com user would decouple the PAT from a human. In a *private* top-level namespace on Free, it counts toward the "up to five users" limit ([Free user limit](https://docs.gitlab.com/user/free_user_limit/)).
- **Expiry:**
  - With no date set, a token gets "365 days from today", and by default "the expiry date cannot be more than 365 days from today". The 400-day extension (GitLab 17.6) sits behind a feature flag that is disabled by default. Whether it is on for GitLab.com is **Unverified**.
  - PAT owners get expiry emails at 60, 30 and 7 days, and there is an iCalendar feed at `/-/user_settings/personal_access_tokens.ics` ([PAT docs](https://docs.gitlab.com/user/profile/personal_access_tokens/)).
  - Rotation creates a new token and "the original token becomes inactive immediately" ([project tokens](https://docs.gitlab.com/user/project/settings/project_access_tokens/)).
- **Rotating in YouTrack:**
  - The token is replaced per integration: *Administration > Integrations > VCS Integration > Edit repository settings*, then "update the personal access token or credentials" ([Edit Repository Settings](https://www.jetbrains.com/help/youtrack/server/edit-repository-settings.html), 23 Jul 2026).
  - [JT-83179](https://youtrack.jetbrains.com/issue/JT-83179) (open, 2024): "Gitlab deprecated infinite access token … in the case of many integrations, it is excruciating". There is no bulk replace.
  - What breaks first when the PAT expires (outbound API calls vs inbound webhooks, which use YouTrack's own secret) is **Unverified**. Calendar the renewal.

### What YouTrack creates in GitLab, and the webhook URL path

- **Docs.** The integration needs webhooks that "exist and are enabled". The fix for a faulty one is to "delete or disable it … and set up a new VCS integration". If the base URL is `localhost` or a local-subnet IP, GitLab answers **HTTP 422** on hook creation. `-Djetbrains.youtrack.webHooksBaseUrl=<base URL>` makes "requests to create webhooks in external services use the specified alternative base URL" ([GitLab Integration](https://www.jetbrains.com/help/youtrack/server/integration-with-gitlab.html); [Configuration Parameters](https://www.jetbrains.com/help/youtrack/server/youtrack-java-start-parameters.html), 17 Sep 2026). The docs name **no URL path and no event list**.
- **Path, found in JetBrains' tracker (not in docs):**
  - [JT-65312](https://youtrack.jetbrains.com/issue/JT-65312) (2021-07-20, YouTrack 2021.3 build 21051) quotes GitLab's own request log for YouTrack's hook creation: `POST /api/v4/projects/2/hooks` with `url = y-track.domain.ru/api/vcsHooksReceiver/gitlab/149-94`, a `token` (filtered), and keys `push_events`, `merge_requests_events`, `job_events`.
  - The same `/api/vcsHooksReceiver/<vcs>/<id>` pattern appears for Gitea in 2024 ([JT-80703](https://youtrack.jetbrains.com/issue/JT-80703): `http://youtrack/api/vcsHooksReceiver/gitea/195-94`), Bitbucket in 2021 ([JT-63880](https://youtrack.jetbrains.com/issue/JT-63880): `POST /api/vcsHooksReceiver/bitbucket20/136-0`) and the Generic VCS receiver in 2024 ([JT-85669](https://youtrack.jetbrains.com/issue/JT-85669)).
  - **Working assumption:** `https://youtrack.yoonnation.com/api/vcsHooksReceiver/gitlab/<processor-id>` (or the `webHooksBaseUrl` host, if set). The id is a YouTrack entity id such as `149-94`, so a proxy rule should be a `PathPrefix` on `/api/vcsHooksReceiver/gitlab/`.
  - **Unverified on 2026.2**: confirm under GitLab *Settings > Webhooks* after the first integration is saved.
- **Authentication of the hook.** YouTrack sets a secret token on the hook. When it was cleared, "webhook calls fail with 401" ([JT-72168](https://youtrack.jetbrains.com/issue/JT-72168), fixed 2022). So the receiver isn't anonymously writable.
  - GitLab 19.x recommends *signing tokens* over the plain-text `X-Gitlab-Token` secret ([Webhooks](https://docs.gitlab.com/user/project/integrations/webhooks/)). [JT-99693](https://youtrack.jetbrains.com/issue/JT-99693) (opened 2026-11-02, "Collecting feedback") reports that YouTrack still creates hooks with the old secret-token method, which triggers a warning in GitLab.
- **Events:**
  - push and merge-request events (plus `job_events` in the 2021 request).
  - YouTrack does not react to MR note or emoji events, even if they are enabled on the hook ([JT-92122](https://youtrack.jetbrains.com/issue/JT-92122), open).
  - The exact 2026.2 event set is **Unverified**.
- **YouTrack rewrites its hook.** Disable→enable on the YouTrack side "should recreate a webhook automatically with the required configuration" ([JT-71049](https://youtrack.jetbrains.com/issue/JT-71049); also [JT-58970](https://youtrack.jetbrains.com/issue/JT-58970)). Changing the integration once cleared the hook's secret ([JT-72168](https://youtrack.jetbrains.com/issue/JT-72168)). **Implication:** anything added by hand to the YouTrack-managed hook, such as custom headers, may be lost on a re-create. **Unverified**, but likely.
- **Scope:**
  - The integration is one per repository. There is no group-level or instance-wide integration ([JT-52211](https://youtrack.jetbrains.com/issue/JT-52211), open since 2019).
  - YouTrack checks an incoming hook's `project.web_url` against the configured repository ([JT-64205](https://youtrack.jetbrains.com/issue/JT-64205)), so one hook can't serve many repos.

### What gets linked

- **Linking:**
  - Commit messages that mention an ID (`NP-1234 test fixes`) attach the commit.
  - With *Check branch names for issue references* on, a branch name containing an ID attaches commits that mention no ID ("Any commands in the commit message are ignored in this case").
  - MR **title or description** mentions attach the MR, with status updates. Commands there are ignored.

  Sources: [View and Edit VCS Changes](https://www.jetbrains.com/help/youtrack/server/vcs-changes.html) and [Link Issues in VCS Commits](https://www.jetbrains.com/help/youtrack/server/map-issues-to-vcs-change-commit.html), both 17 Sep 2026.
- **Settings:**
  - *Monitored branches* (`+:refs/heads/feature/*`, one wildcard per pattern)
  - *VCS changes visibility* (restrict to groups)
  - *Additional projects*

  Source: [GitLab Integration](https://www.jetbrains.com/help/youtrack/server/integration-with-gitlab.html).
- **MR images** show only if GitLab's "Require authentication to view media files" is cleared (GitLab 15.5+). This is a privacy trade-off; leave it on unless needed (same page).

### Commands in commit messages

- **Syntax:**
  - `[commit message text] #issueID [command 1] … [command n]`, or the same with `^issueID`.
  - The command runs to the end of the line. Wrapped text is truncated.
  - New lines starting with `#`/`^` add further commands.
  - `(#TST-12, #TST-324) Fixed` applies one command to several issues.
  - `${revision}` expands to the commit hash.
  - The example in the docs is `RD-2677 article and formatting issues #RD-2677 Ready`.

  Source: [Apply Commands in VCS Commits](https://www.jetbrains.com/help/youtrack/server/apply-commands-in-vcs-commits.html), 17 Sep 2026.
- **Gates (all three needed):**
  1. The processing scheme is not "Add commits, ignore commands". The schemes are "apply commands in main" or "apply commands to all projects" ([GitLab Integration](https://www.jetbrains.com/help/youtrack/server/integration-with-gitlab.html)).
  2. The author is in the integration's **Committers** group. Otherwise "commands … are ignored" while the commit still attaches.
  3. The matched user has the issue permissions, since the command "is applied based on the access permissions that are granted to the user account".
- **Who it runs as.** "YouTrack searches for a user account whose email address matches the email address of the **commit author**. If found, the command is executed on behalf of this user." The fallback compares GitLab's profile **Name** (not the username) with "VCS usernames … stored in the Hub accounts". If there's no match, the name shows red and nothing is applied ([Apply Commands in VCS Commits](https://www.jetbrains.com/help/youtrack/server/apply-commands-in-vcs-commits.html)).
  - **Agent implication:** Claude Code commits carry the developer's git identity. So `#ABC-12 Fixed` in an agent-authored commit executes **as that human**, not as any bot account. This is inference from the matching rule.
- **Comments from commits.** *Parse commits for issue comments* copies text after a command line into an issue comment. It is off by default and only offered with the two command-applying schemes.
- **Failures** show in the activity stream. Profile notifications exist for "Failed commands in commits processed by VCS and build server integrations" ([Apply Commands in VCS Commits](https://www.jetbrains.com/help/youtrack/server/apply-commands-in-vcs-commits.html)).

### When webhooks can't reach YouTrack

- **Import commits and open pull requests** "checks the commit history in the linked repository and adds VCS changes to issues that are referenced in commit messages". It is only for enabled integrations ([GitLab Integration](https://www.jetbrains.com/help/youtrack/server/integration-with-gitlab.html)).
  - It is an outbound pull, so it works without inbound access *as a manual catch-up*. That last point is an inference.
  - **Unverified:**
    - whether it applies commit **commands** or only attaches changes
    - how far back it scans
    - whether merged/closed MRs are picked up (the name says "open")
- **Adding a commit by hash:**
  - Through the UI, via *Show more > Add commit* (needs Read Issue, Update Issue, Update Issue Private Fields) ([View and Edit VCS Changes](https://www.jetbrains.com/help/youtrack/server/vcs-changes.html)).
  - Through REST: `POST /api/issues/{issueID}/vcsChanges` with `{"version": "<sha>", "state": 1}` ([REST: Issue VCS Changes](https://www.jetbrains.com/help/youtrack/devportal/resource-api-issues-issueID-vcsChanges.html)).
  - A CI job on the homelab GitLab runner (VM 120, on the LAN) could call that endpoint or `/api/commands` itself. That would be a **no-inbound "push from inside"** design. It's an inference; whether VM 120's firewall allows egress to VM 112 is **Unverified**.
- **Can the integration be created with no inbound path at all?** GitLab.com must accept the hook URL.
  - A local-subnet URL is refused with 422 ([GitLab Integration](https://www.jetbrains.com/help/youtrack/server/integration-with-gitlab.html)).
  - A public hostname that resolves (e.g. a Cloudflare-proxied record) should be accepted even if deliveries then fail. **Unverified.**
  - Once failing, GitLab auto-disables the hook (see 6.3), and the Import button is the only sync.

## 6.2 GitLab-side "YouTrack" integration

- **What it does.** References matching `<PROJECT>-<ID>` (project key starts with a letter) "in merge requests, commits, or comments are automatically linked to the YouTrack issue URL". A YouTrack link also appears on the project pages, and GitLab Issues can be turned off.
  - Tier: **Free, Premium, Ultimate**. Offering: GitLab.com, Self-Managed, Dedicated.
  - Fields: Project URL and Issue URL. The Issue URL must contain `:id`.

  Source: [GitLab docs: YouTrack](https://docs.gitlab.com/user/project/integrations/youtrack/).
- **Values for this deployment.** Per JetBrains' instructions: Project URL `https://youtrack.yoonnation.com`, Issue URL `https://youtrack.yoonnation.com/issue/:id`. "Issue prefixes that begin with lowercase letters or numeric values are not recognized" ([GitLab Integration](https://www.jetbrains.com/help/youtrack/server/integration-with-gitlab.html)), so **choose all-caps project keys**.
- **Group level.** Project integrations support "group default settings" that "subgroups and projects inherit", including for projects created later. This needs the group **Owner** role; Free tier ([Project integrations](https://docs.gitlab.com/user/project/integrations/)). It does not apply to projects in a personal namespace (inference).
- **Inbound access.** None. GitLab only writes hyperlinks, and the reader's browser follows them. The optional **Test settings** button may make GitLab.com fetch the YouTrack URL. **Unverified**; expect it to fail for an internal-only host, and that failure is harmless.

## 6.3 GitLab.com webhook delivery facts

- **Source IPs.** "GitLab.com uses the IP ranges `34.74.90.64/28` and `34.74.226.0/24` for traffic from its Web/API fleet … Connections from webhooks or repository mirroring come from these IP addresses" ([GitLab.com settings](https://docs.gitlab.com/user/gitlab_com/), fetched 2026-11-17). This matches the archived 16.11 list cited in `reverse-proxy.md`.
- **Behind the Cloudflare tunnel,** Traefik sees cloudflared as the source, so an IP allowlist for GitLab belongs at Cloudflare (Access *Bypass* with an IP selector, or WAF), not in Traefik's `ipAllowList`. This is an inference from the tunnel topology in `repo-conventions.md`.
- **Limits on GitLab.com:**
  - timeout **10 seconds**
  - max payload 25 MB
  - Free plan rate limit **500 calls/minute** per top-level namespace; above that, all hooks in the namespace are disabled until the next minute

  Source: [GitLab.com settings](https://docs.gitlab.com/user/gitlab_com/).
- **Custom headers.** "Introduced in GitLab 16.11 … Generally available in GitLab 17.0". There can be up to 20 per hook. Names may contain only alphanumerics, `.`, `-`, `_`, and may not override delivery headers. Values are masked in *Recent events* ([Webhooks](https://docs.gitlab.com/user/project/integrations/webhooks/)). The project hooks API exposes `custom_headers` ([Project webhooks API](https://docs.gitlab.com/api/project_webhooks/)).
  - **Cloudflare Access fit:** a service token is sent as `CF-Access-Client-Id` + `CF-Access-Client-Secret`. It needs a **Service Auth** policy; with Allow, "Access will prompt for an identity provider login" ([Service tokens](https://developers.cloudflare.com/cloudflare-one/identity/service-tokens/), updated 2026-11-11). Both names satisfy GitLab's header rules.
  - **Caveat:** the hook is created and owned by YouTrack (6.1), so hand-added headers may be dropped when YouTrack re-creates it. **Unverified.**
  - The alternative is an Access **Bypass** policy scoped to the webhook path with GitLab's IP ranges. Bypass "does not enforce any Access security controls and requests are not logged" ([Access policies](https://developers.cloudflare.com/cloudflare-one/policies/access/), updated 2026-11-02). It still leaves YouTrack's own hook secret as the authentication.
- **Retry and auto-disable:**
  - No automatic retry is documented. Failed deliveries can be **resent manually** from *Recent events* (last two days) "with the same data and the same `Idempotency-Key` header". GitLab says to "prepare for duplicate events if a webhook times out" ([Webhooks](https://docs.gitlab.com/user/project/integrations/webhooks/)).
  - A failure is a `4xx`/`5xx` or a timeout. After "four consecutive" failures a hook is **temporarily disabled**: "initially disabled for one minute, with the duration extending on subsequent failures up to 24 hours". After **40 consecutive failures** it is **permanently disabled** (since GitLab 17.11), and only a 2xx test request re-enables it (same page).
  - **Consequence:** a Cloudflare Access login redirect or a Traefik 403 will silently kill the YouTrack hook within 40 pushes.

## Open questions / decisions for the user

1. **GitLab.com tier.** If the namespace is **Free**, the only token is a PAT (365-day max), and project/group access tokens aren't available. Whose PAT? A human's, or a dedicated GitLab.com bot user (a seat in a private namespace)? Who owns the yearly rotation in YouTrack, given there's no bulk rotation?
2. **Inbound path for webhooks** (ties to `reverse-proxy.md` §C6):
   - (a) A public router/Access app limited to `PathPrefix(/api/vcsHooksReceiver/gitlab/)`, with an Access **Bypass + GitLab IP ranges** (simple; relies on YouTrack's hook secret; unlogged at Access).
   - (b) **Service Auth** with CF-Access headers added to the YouTrack-made hook (logged; fragile if YouTrack re-creates the hook).
   - (c) A separate public hostname via `-Djetbrains.youtrack.webHooksBaseUrl`, keeping `youtrack.yoonnation.com` fully internal.
   - (d) No inbound at all: manual *Import commits*, or a runner-side CI job that posts `vcsChanges`/commands.
3. **Commit commands:** enable a command-applying processing scheme and a Committers group (the two humans), or keep "Add commits, ignore commands"? Note that agent-authored commits run commands as the human whose email matches.
4. **Project keys:** use all-caps keys (GitLab's matcher ignores lowercase prefixes). Does the GitLab namespace have a group, so the YouTrack link integration can be a group default?
5. **Verify on first setup** (the **Unverified** items):
   - the real hook URL path and events in GitLab *Settings > Webhooks*
   - whether a manual custom header survives a YouTrack disable→enable
   - whether *Import commits* applies commands
