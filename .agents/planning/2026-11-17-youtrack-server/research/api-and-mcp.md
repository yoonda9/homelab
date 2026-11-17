# YouTrack Server 2026.2: REST API, built-in MCP server, and agent accounts

Researched 2026-11-17. Sources:
- YouTrack Server **2026.2** docs and the YouTrack Developer Portal (page dates inline).
- Anthropic's Claude Code MCP docs (`code.claude.com/docs/en/mcp`), cross-checked against `claude mcp add --help` from the locally installed Claude Code **2.1.326**.
- Claude Help Center and Claude Platform docs.

Seat counting (bots count as users) is in `licensing-free-tier.md`. Public reachability of `/mcp` is in `reverse-proxy.md` §C6. This note doesn't repeat either.

## Summary

YouTrack 2026.2 ships a built-in MCP server at **`https://youtrack.yoonnation.com/mcp`** (Streamable HTTP only; no stdio). There is no documented on/off switch.
- **Auth:** either a **permanent token as `Authorization: Bearer`** or **OAuth**. OAuth works through **CIMD** auto-registration (an admin toggle, off by default) or a manually created OAuth client. Dynamic Client Registration is *not* supported.
- **Tools:** 23 documented tools (issues, comments, tags, links, drafts, articles/KB, projects, groups, users, `log_work`), plus `add_attachment`. Several of them **write**. There is no delete tool and no free-form "apply command" tool.
- **Identity:** every call runs as the token owner or the OAuth user, with that account's permissions.
- **Claude Code:** `claude mcp add --transport http youtrack https://youtrack.yoonnation.com/mcp --header "Authorization: Bearer <token>"`. This is the form in both JetBrains' and Anthropic's docs. OAuth works too: add without the header, then `/mcp` (Claude Code discovers CIMD automatically).
- **claude.ai custom connector:** needs the endpoint **reachable from Anthropic's IP ranges on 443**.
- **REST API at `/api`:**
  - Permanent tokens **never expire** and are revoked by deletion.
  - Scopes are per *service* (YouTrack vs YouTrack Administration/Hub), **not** per permission.
  - Collections default to **42 items** (`$top`/`$skip`), and responses hold only `id`/`$type` unless you pass `fields`.
  - **No REST rate limit is documented** for Server.

**Recommendation under the 10-seat limit:** one shared bot account (1 seat) with a custom no-delete, no-admin project role and one named token per agent client. Humans' interactive sessions use OAuth as themselves.

```mermaid
flowchart LR
    subgraph Clients
        CC["Claude Code CLI<br/>(LAN / Tailscale)"]
        SCR["Scripts / youtrack-cli / CI<br/>REST"]
        CAI["claude.ai custom connector<br/>(Anthropic cloud, egress 160.79.104.0/21, 153.61.208.0/20)"]
    end
    subgraph Auth["Credential options"]
        PT["Permanent token<br/>Authorization: Bearer perm:...<br/>scope = YouTrack"]
        OA["OAuth 2.0 auth code + PKCE<br/>client via CIMD (admin toggle)<br/>or manual OAuth client"]
    end
    subgraph Edge["Exposure (reverse-proxy.md C6)"]
        TR["Traefik websecure<br/>youtrack.yoonnation.com"]
        CF["Cloudflare edge + Access<br/>(only on the public path)"]
    end
    subgraph YT["YouTrack 2026.2.19840 (VM 112)"]
        MCP["MCP endpoint: /mcp<br/>Streamable HTTP<br/>?toolSubsets= / ?readOnlyTools="]
        API["REST: /api<br/>Hub: /hub/api (Administration scope)"]
        HUB["Built-in Hub<br/>token / OAuth validation"]
        PERM["Permission + visibility check<br/>as token owner / OAuth user"]
    end
    CC --> PT
    CC --> OA
    SCR --> PT
    CAI --> OA
    CAI -. "or fixed Request headers (Bearer)" .-> PT
    PT --> TR
    OA --> TR
    CAI --> CF --> TR
    TR --> MCP
    TR --> API
    MCP --> HUB
    API --> HUB
    HUB --> PERM
```

## 7.1 The built-in MCP server

- **Endpoint and transport.** "YouTrack exposes its MCP server over the Streamable HTTP transport at `<youtrack-base-url>/mcp`". "YouTrack doesn't expose an MCP server over `stdio`". Stdio-only clients can use the third-party `mcp-remote` proxy ([MCP Server](https://www.jetbrains.com/help/youtrack/server/model-context-protocol-server.html), 27 Oct 2026).
- **Versions:**
  - The MCP tools are "Available since YouTrack version 2025.3" ([Predefined MCP Tools](https://www.jetbrains.com/help/youtrack/devportal/predefined-ai-tools.html)). The 2025.2 Server docs have no MCP page (HTTP 404).
  - The ChatGPT plugin and Claude's verified connector need "YouTrack 2026.2.18687 or later" ([MCP Server](https://www.jetbrains.com/help/youtrack/server/model-context-protocol-server.html)). Our pinned build **2026.2.19840** satisfies that.
- **Enablement:**
  - Neither the 2026.2 MCP page nor *Server Configuration* documents an MCP on/off switch.
  - The only admin switch is *Administration > Access Management > OAuth Clients > "Allow automatic OAuth client registration via CIMD"*, which "is inactive by default" ([OAuth Clients](https://www.jetbrains.com/help/youtrack/server/oauth-clients.html), 17 Sep 2026).
  - That `/mcp` can't be turned off server-side is **Unverified**. Absence from the docs is not proof.
- **Auth methods** ([MCP Server](https://www.jetbrains.com/help/youtrack/server/model-context-protocol-server.html)):
  - **Permanent token:** "Generate a permanent token … and select YouTrack as the scope", then send "an HTTP authorization header with the value `Bearer <token>`". Use this "when the MCP client doesn't support OAuth or when an integration must always act as one YouTrack account".
  - **OAuth, automatic:** CIMD (admin enables the toggle above).
  - **OAuth, manual:** an admin creates an OAuth client and gives the client ID (and secret, for confidential clients) to the MCP client. "YouTrack supports automatic registration with CIMD but doesn't support OAuth Dynamic Client Registration."
  - **Client settings** ([OAuth Clients](https://www.jetbrains.com/help/youtrack/server/oauth-clients.html)):
    - Authorization Code with *Require PKCE*
    - *Require user consent*
    - Redirect URIs, which may be loopback such as `http://127.0.0.1:8080/oauth/callback`
    - auto-registered clients get an `auto-registered` badge, and you block one by disabling its Authorization Code flow rather than deleting it
  - **Egress note:** with CIMD, YouTrack has to fetch the client's metadata document from its HTTPS URL, so VM 112 needs outbound HTTPS. This is an inference from how CIMD works; **Unverified** in JetBrains' docs.
- **Tools.** Predefined tools by subset ([MCP Server](https://www.jetbrains.com/help/youtrack/server/model-context-protocol-server.html); same list in [Predefined MCP Tools](https://www.jetbrains.com/help/youtrack/devportal/predefined-ai-tools.html)):

  | Subset (`toolSubsets=`) | Tools | Writes? |
  |---|---|---|
  | `issue` | `search_issues`, `get_issue`, `get_issue_fields_schema`, `get_issue_comments`, `get_saved_issue_searches`, `create_issue`, `create_draft_issue`, `update_issue`, `change_issue_assignee`, `add_issue_comment`, `manage_issue_tags`, `link_issues` | yes (create/update/assign/comment/tag/link) |
  | `article` | `search_articles`, `get_article`, `create_article`, `update_article` (append or replace) | yes |
  | `project` | `find_projects`, `get_project` | no |
  | `group` | `find_user_groups`, `get_user_group_members` | no |
  | `user` | `find_user`, `get_current_user` | no |
  | `time-tracking` | `log_work` | yes |
  | (none) | `add_attachment` (excluded whenever `toolSubsets` is set) | yes |

  - **Not in the documented list:**
    - deleting anything
    - applying arbitrary YouTrack commands
    - agile boards and sprints
    - project or admin settings

    For those, use REST or write **custom MCP tools**. A custom tool is an app-package script with the `aiTool` rule type; it requires Low-level Admin to install and is exposed via `?customToolPackages=` ([Custom MCP Tools](https://www.jetbrains.com/help/youtrack/devportal/custom-ai-tools.html)).
  - `update_issue` "cannot change issue visibility".
  - The devportal note "all predefined MCP tools are read-only" means their *scripts* can't be edited (copy one into an app to change it). It does not mean they don't write data.
- **Per-connection filters:** `tools`, `ignoreTools`, `toolSubsets`, `readOnlyTools=true|false`, `customToolPackages`, `enableToolOutputSchema`. "A tool that a filter excludes can't be invoked through that endpoint URL" ([MCP Server](https://www.jetbrains.com/help/youtrack/server/model-context-protocol-server.html)).
  - The same token works on a filter-less URL and on `/api`. So `?readOnlyTools=true` is a convenience, **not** a security boundary. Real read-only comes from permissions (7.4). This is inference.
- **Permissions.**
  - "The authenticated YouTrack account must have the Read User Basic permission." Individual tools need more.
  - "MCP tools can return only data available to the authenticated account". YouTrack "can also apply additional visibility restrictions to MCP requests", which "can hide projects and issues that the account can view in the YouTrack interface".
  - A permanent token "authorizes every request as the YouTrack account that owns the token" ([MCP Server](https://www.jetbrains.com/help/youtrack/server/model-context-protocol-server.html)).
- **Rate limits.** None documented for MCP or REST on Server. The only throttling parameter is login throttling, `jetbrains.hub.auth.login.throttling.enabled` (default `false`) ([Configuration Parameters](https://www.jetbrains.com/help/youtrack/server/youtrack-java-start-parameters.html), 17 Sep 2026). **Unverified** that no internal limiter exists.

## 7.2 Connecting Claude Code and claude.ai

### Claude Code (CLI)

- **Bearer token, as documented.** JetBrains gives `claude mcp add --header "Authorization: Bearer <token>" --transport http youtrack <youtrack-mcp-endpoint-url>` ([MCP Server](https://www.jetbrains.com/help/youtrack/server/model-context-protocol-server.html)). Anthropic's form is `claude mcp add --transport http <name> <url> --header "Authorization: Bearer your-token"`; `-t`/`-H` are short forms and `--scope local|project|user` is available ([Claude Code MCP](https://code.claude.com/docs/en/mcp)). For this site:

  ```bash
  claude mcp add --transport http --scope user youtrack \
    https://youtrack.yoonnation.com/mcp \
    --header "Authorization: Bearer <permanent-token>"
  ```

  - **Put the header option last.** Local `claude mcp add --help` (2.1.326) shows `-H, --header <header...>` as a variadic option ("repeat for more"), so placing it last keeps it from swallowing the name and URL.
  - The literal token lands in `~/.claude.json`. To keep it out, use a `.mcp.json` entry with `"headers": {"Authorization": "Bearer ${YT_MCP_TOKEN}"}` (env expansion is supported in `url` and `headers`) or a `headersHelper` command ([Claude Code MCP](https://code.claude.com/docs/en/mcp)).
  - Claude Code reads some "credential variables" as empty in remote headers. A name like `YT_MCP_TOKEN` should expand, but **Unverified**: check with `claude mcp list`.
- **OAuth:**
  - Add without a header, then authenticate with `/mcp` or `claude mcp login youtrack` (`--no-browser` over SSH). Claude Code "supports servers that use a Client ID Metadata Document (CIMD) … and discovers these automatically" ([Claude Code MCP](https://code.claude.com/docs/en/mcp)).
  - Without CIMD, register a YouTrack OAuth client with redirect `http://localhost:<port>/callback`, then `claude mcp add --transport http --client-id <id> --callback-port <port> youtrack https://youtrack.yoonnation.com/mcp`. Add `--client-secret` only for a confidential client.
  - "If you configured `headers.Authorization` … and the server rejects that header, Claude Code reports the connection as failed instead of falling back to OAuth" (same page).
- **Through Cloudflare Access off-LAN** (if `/mcp` is behind Access): add `-H "CF-Access-Client-Id: …" -H "CF-Access-Client-Secret: …"` next to the Bearer header. Cloudflare needs a **Service Auth** policy for service tokens ([Service tokens](https://developers.cloudflare.com/cloudflare-one/identity/service-tokens/), 2026-11-11). That combination is an inference; **Unverified** end-to-end.
- **Read-only variant:** `https://youtrack.yoonnation.com/mcp?readOnlyTools=true` as a second server entry (see 7.1 for why it's not a boundary).

### claude.ai custom connector

- Claude "connects to your remote MCP server from Anthropic's cloud infrastructure". The server "must be reachable over the public internet from Anthropic's IP ranges" and "on the standard HTTPS port (443)" ([Custom connectors](https://support.claude.com/en/articles/11175166-get-started-with-custom-connectors-using-remote-mcp), "updated this week" as of 2026-11-17).
  - Anthropic's outbound ranges "when making MCP tool calls to external servers" are `160.79.104.0/21` and `153.61.208.0/20` ([IP addresses](https://platform.claude.com/docs/en/api/ip-addresses)).
- **Auth options:**
  - OAuth via "Use Claude's published identity (Recommended)", "Register automatically", or "Use your own OAuth client" (redirect `https://claude.ai/api/mcp/auth_callback`)
  - **Request headers**: "fixed credentials such as API keys … bearer token". On Team/Enterprise, "everyone who uses the connector reaches the service with that same credential".
- **Plans and permissions.** Free plans get one custom connector. On Team, only Owners and Primary Owners can add one (same page).
- **YouTrack side.** The verified directory connector "accepts only `*.youtrack.cloud` addresses". A public Server site uses a custom connector. For a private site, "Use an MCP client that runs inside the network … Claude's cloud infrastructure can't reach a private endpoint" ([MCP Server](https://www.jetbrains.com/help/youtrack/server/model-context-protocol-server.html)).
- **Implication:** behind `internal-allowlist` or an Access login, claude.ai can't connect. Opening it means a public `/mcp` path, optionally restricted to Anthropic's egress ranges at Cloudflare (inference).

## 7.3 REST API essentials for agents

- **Base URL:** `https://youtrack.yoonnation.com/api` ([REST API URL and Endpoints](https://www.jetbrains.com/help/youtrack/devportal/api-url-and-endpoints.html)). An OpenAPI 3.0 spec is served at `<base>/api/openapi.json` ([OpenAPI](https://www.jetbrains.com/help/youtrack/devportal/youtrack-openapi-specification.html)).
- **Permanent tokens** ([Manage Permanent Tokens](https://www.jetbrains.com/help/youtrack/server/manage-permanent-token.html), 17 Sep 2026):
  - **Creation:** *Profile > Account Security > New token*. The token is shown once.
  - **Scopes.** These are *services*, not permissions:
    - **YouTrack:** `/api/...` and `/rest/...`
    - **YouTrack Administration:** "manage user access and update server settings", i.e. `/hub/api/...` and `/hub/rest/...`
    - **Konnector**
    - **YouTrack Mobile**
  - **Effective rights** "cannot exceed the permissions that are granted to your account".
  - **Expiry and revocation:** "A permanent token does not have an expiration date". You revoke it by deleting it.
  - **Tokens for other accounts.** Admins can create tokens "on behalf of other users" (needs *Update User*, and the admin's own permissions must be ≥ the target's). The docs name bot accounts as the use case, "even when the bot account belongs to a group that requires 2FA" ([Manage Authentication Tokens](https://www.jetbrains.com/help/youtrack/server/manage-authentication-tokens.html)).
  - **No permission-level scoping.** JetBrains' CLI puts it this way: "YouTrack does not support granular token scopes; any token grants full account access" ([youtrack-cli security](https://github.com/JetBrains/youtrack-cli/blob/master/docs/security.md)).
  - Request header form: `Authorization: Bearer perm:…` ([Permanent Token Authorization](https://www.jetbrains.com/help/youtrack/devportal/authentication-with-permanent-token.html)).
- **Endpoints an agent uses:**
  - `GET/POST /api/issues` (search with `query=`, create; needs Create Issue) ([Issues](https://www.jetbrains.com/help/youtrack/devportal/resource-api-issues.html))
  - `/api/issues/{id}` and its `comments`, `links`, `tags`, `timeTracking/workItems`, `vcsChanges` sub-resources
  - `POST /api/commands` with `{"query": "State Fixed", "issues": [{"idReadable": "ABC-12"}]}`, which "requires Update Issue" ([Apply Commands](https://www.jetbrains.com/help/youtrack/devportal/api-usecase-commands.html))
    - `silent` and `muteUpdateNotifications` need *Apply Commands Silently*
    - **`runAs` (act as another login) requires Low-level Administration** ([Commands resource](https://www.jetbrains.com/help/youtrack/devportal/resource-api-commands.html))
  - `GET/POST /api/articles` (needs Create Article; `parentArticle` for nesting) ([Articles](https://www.jetbrains.com/help/youtrack/devportal/resource-api-articles.html))
  - `GET /api/users/me`
- **Search syntax.** The `query` parameter uses the same syntax as UI search, URL-encoded ([Query Syntax](https://www.jetbrains.com/help/youtrack/devportal/api-query-syntax.html); [Search Query Reference](https://www.jetbrains.com/help/youtrack/server/search-and-command-attributes.html)), e.g. `project: ABC #Unresolved Type: Epic`.
- **`fields`.** By default "the server returns only the database ID and `$type`". Nested selection looks like `idReadable,summary,project(name),customFields(name,value(name))` ([Fields Syntax](https://www.jetbrains.com/help/youtrack/devportal/api-fields-syntax.html)).
- **Pagination.** "For most resources, the server returns a maximum of 42 elements by default". Use `$top`/`$skip`. Activity streams use `cursor` ([Pagination](https://www.jetbrains.com/help/youtrack/devportal/api-concept-pagination.html)).
- **Users/groups/roles moved off Hub.** "Starting with YouTrack 2026.1, the YouTrack REST API supports user, group, and access management operations directly" (`/api/users`, `/api/groups`, `/api/roles`, `/api/assignedRoles`, `/api/permissions`). Hub project/team endpoints "are no longer available for YouTrack data" ([Users, Groups, and Access Management](https://www.jetbrains.com/help/youtrack/devportal/api-users-yt-vs-hub.html); [Hub endpoints deprecated in 2026.1](https://www.jetbrains.com/help/youtrack/devportal/hub-rest-api-deprecated-endpoints-2026-1.html)).

## 7.4 Agent account design under the 10-seat limit

| Design | Seats | Attribution in YouTrack | Blast radius | Fit |
|---|---|---|---|---|
| **A. One shared bot** (`agent`), one named token per agent client | 1 | Every change shows as `agent`. Which client did it is visible only by which token you revoke. Whether token names appear in any audit view is **Unverified**. | The bot's role only | **Recommended default** |
| B. One bot per agent (`agent-claude`, `agent-ci`, …) | 1 each | Per-agent author | Per-bot role | Only if per-agent attribution matters; 2 humans + admin + 3 bots already uses 6 of 10 |
| C. Agent uses the human's token or OAuth | 0 | Changes appear as the human; agent and human are indistinguishable | The human's full rights (admin, if the human is admin) | Good for *interactive* Claude Code sessions via OAuth. Avoid for unattended agents. |

- **Mechanics.** Seats: bots count as users (`licensing-free-tier.md`). An admin mints tokens for the bot under *Administration > Access Management > Users > Account Security* ([Manage Authentication Tokens](https://www.jetbrains.com/help/youtrack/server/manage-authentication-tokens.html)). `POST /api/users` needs `login` + `password` ([Users](https://www.jetbrains.com/help/youtrack/devportal/resource-api-users.html)), so give the bot a random vaulted password.
- **Custom role for the bot.** Predefined roles are read-only, so clone **Contributor** ([Default Roles](https://www.jetbrains.com/help/youtrack/server/default-roles.html), 16 Nov 2026):
  - **remove:** *Delete Issue*, *Delete Attachment*, *Delete Issue Comment*, and *Apply Commands Silently* (keeps notifications)
  - **add** for KB work: *Update Article*
  - **assign** it on the specific projects only, plus *Read User Basic* globally (MCP requires it; the **Observer** role grants Update Self + Read User Basic + Read User Details)
  - **never grant:** Update Project (it implies workflows, apps and integrations), Low-level Admin (it unlocks `runAs`), or the 2026.2 *Read/Update App Content* permissions ([Permission Updates](https://www.jetbrains.com/help/youtrack/server/permission-updates-2026.html))
- **What "read-only" means.**
  - A role with only Read Project Basic, Read Issue, Read Issue Comment, Read Article, Read Article Comment and Read Work Item (+ Read User Basic) is the only server-enforced read-only.
  - `?readOnlyTools=true` (MCP) and `YOUTRACK_RO=1` (CLI: "it is not a security boundary", [youtrack-cli security](https://github.com/JetBrains/youtrack-cli/blob/master/docs/security.md)) are client-side guards.
- **Audit trail.** Issue history and activity show the authenticated account (the token owner or the OAuth user). VCS commit commands run as the email-matched commit author, *not* any bot (see `gitlab-integration.md`). Agent-authored commits under a human's git identity are therefore attributed to that human.

## 7.5 Fallbacks: community MCP servers and the official CLI

- **Official CLI.** [JetBrains/youtrack-cli](https://github.com/JetBrains/youtrack-cli) is written in Go and licensed Apache-2.0.
  - Status: created 2026-02-27; **v0.8.2 released 2026-11-12**, so pre-1.0.
  - Coverage: issues, commands, articles, boards, users/groups/roles and `raw` REST.
  - It ships an Agent Skill for Claude Code (`youtrack skill install`).
  - It reads the token from the OS keyring, or from `YOUTRACK_TOKEN`.
  - A useful agent fallback where MCP lacks tools (commands, deletes, boards).
- **Community MCP servers** (GitHub, 2026-11-17):
  - [tonyzorin/youtrack-mcp](https://github.com/tonyzorin/youtrack-mcp) (~100 stars, pushed 2026-11-11)
  - [VitalyOstanin/youtrack-mcp](https://github.com/VitalyOstanin/youtrack-mcp) (pushed 2026-10-19)
  - [GaijinEntertainment/youtrack-rocket-mcp](https://github.com/GaijinEntertainment/youtrack-rocket-mcp) (pushed 2025-10-14)

  All wrap REST with a token. The built-in server makes them unnecessary unless a missing capability is needed; maturity is unreviewed.

## Open questions / decisions for the user

1. **Account model:** shared `agent` bot (1 seat, recommended), per-agent bots, or OAuth-as-human only? Should interactive Claude Code sessions use OAuth (attributed to the human) and unattended jobs use the bot token?
2. **CIMD toggle:** enable "Allow automatic OAuth client registration via CIMD" (any CIMD client can self-register; still needs user consent), or register OAuth clients by hand? CIMD also implies VM 112 egress to client metadata URLs (**Unverified**).
3. **claude.ai connector:** wanted at all? If yes, `/mcp` must be publicly reachable from `160.79.104.0/21` and `153.61.208.0/20` on 443 (an Access bypass by IP, or a dedicated public router). Otherwise Claude Code on the LAN/tailnet is the only client.
4. **Bot role contents:** may agents create articles and log work? May they link issues and change assignees? Confirm the no-delete, no-admin custom role, and which projects it's assigned to.
5. **Token storage:** where bot tokens live per client (`.mcp.json` env expansion vs `headersHelper` reading from a secret store), and a revocation runbook. Tokens never expire, so rotation is a policy, not a forced event.
6. **Verify on the eval install** (the **Unverified** items):
   - whether `/mcp` can be disabled
   - whether any rate limiting exists
   - whether `YT_MCP_TOKEN` expands in Claude Code headers
   - whether CF-Access headers and the Bearer token coexist end-to-end
