# YouTrack Server licensing: the free tier

Researched 2026-11-17 against the YouTrack Server **2026.2** docs, the **YouTrack Server Subscription Agreement v16.0** (effective 2026-06-23), and the older **License Agreement v15** (effective 2024-07-22, which governs perpetual licenses bought before 2026-06-23).

## Summary

YouTrack Server's free plan covers **10 Users and 3 helpdesk Agents on one instance**, plus one staging server on the same key. It has no stated expiry, and it is not an evaluation mode, so a free-plan install can go live as-is. Reporters (helpdesk customers) and banned accounts don't count toward the limit. **Bot accounts do count**: the agreement defines a User as "an individual or a bot with a user account". So every dedicated AI-agent or service account uses a seat, while extra permanent tokens on an existing account don't. The documented feature restrictions on the free plan are custom application logos (commercial licenses only) and JetBrains AI's external prerequisites. Epics, agile boards, the Knowledge Base, workflows, GitLab VCS integration, the REST API and the MCP server have no documented license gate. The one evaluation-to-live trap is the **Trial Subscription**. When a trial ends, the server drops into *limited functionality mode*, where only admins can log in, until someone buys a pack or activates the free plan. So activate the **Free Plan** on day one and don't start a trial. Paid Server licensing has been **annual user-pack subscriptions** since 2026-06-23. The smallest pack is 15 users at USD 900/year.

```mermaid
stateDiagram-v2
    [*] --> FirstRun: container first start
    FirstRun --> FreePlan: activate Free Plan (recommended, day one)
    FirstRun --> Trial: start a Trial Subscription (avoid)
    Trial --> Limited: trial ends
    FreePlan --> Paid: buy annual user pack, paste key
    Paid --> Grace: License valid until date passes
    Grace --> Paid: renew within 7 days (backdated)
    Grace --> Limited: 7 days elapse
    Limited --> Paid: buy or renew, apply key
    Limited --> FreePlan: admin clicks switch to our Free Plan
    Paid --> FreePlan: downgrade (limits revert to 10 users / 3 agents)
    note right of Limited
        Only admins can log in.
        Admins can still open license settings
        and work with backups.
    end note
```

## A1. What the free license covers

### User and agent limit (confirmed: 10 users)

- Docs: "A license for up to **10 users and 3 helpdesk agents** is granted for free. If you have multiple YouTrack Server installations, each installation must have its own license." See [Managing Your YouTrack Server License](https://www.jetbrains.com/help/youtrack/server/manage-youtrack-server-license.html) (2026.2, last modified 23 June 2026).
- Agreement v16.0 §3(b)(i): "The free plan is a basic, free-of-charge Subscription Plan that grants You a right to use YouTrack, if You have activated the free plan and no other Subscription Plan is active, for up to ten (10) Users and three (3) Agents." §3(a)(iii) also lets you "run one (1) production Server and one (1) staging Server with the same License Key." See the [YouTrack Server Subscription Agreement v16.0](https://www.jetbrains.com/legal/docs/youtrack/subscription/).
- JetBrains blog, June 2025: "YouTrack remains free for teams of up to 10 users. Helpdesk projects remain free for teams of up to 3 agents with unlimited reporters." See [New YouTrack Prices Starting from October 2025](https://blog.jetbrains.com/youtrack/2025/06/new-youtrack-prices-starting-from-october-2025/).

### How "users" are counted

| Account kind | Counts against the 10? | Source / status |
|---|---|---|
| Standard user (unbanned) | **Yes**: "Each unbanned standard user account takes up one user license." | [User Types](https://www.jetbrains.com/help/youtrack/server/manage-user-types.html) (17 Sep 2026) |
| Helpdesk **agent** | **Yes, twice**: it uses a user license *and* one of the 3 agent licenses. "In addition to a standard user license, every agent user needs an agent license." | [Manage User Accounts for Agents](https://www.jetbrains.com/help/youtrack/server/manage-user-accounts-for-agents.html) (17 Sep 2026); the user-type table marks Agent as "Requires a user license: Yes / agent license: Yes" ([User Types](https://www.jetbrains.com/help/youtrack/server/manage-user-types.html)) |
| Helpdesk **reporter** | **No**. Reporters "take up neither a standard user license nor an agent one", and the agreement says "The term User does not include Reporters." | [User Types](https://www.jetbrains.com/help/youtrack/server/manage-user-types.html); [Helpdesk License](https://www.jetbrains.com/help/youtrack/server/helpdesk-license.html); [Agreement v16.0](https://www.jetbrains.com/legal/docs/youtrack/subscription/) definitions |
| **Banned** account | **No**. "Banned users are not counted as active users for license restrictions." Banning frees a seat, and the user's data stays. | [Ban User Accounts](https://www.jetbrains.com/help/youtrack/server/ban-user-accounts.html) (26 Mar 2026) |
| **Bot / service account** (e.g. a dedicated account for AI agents or MCP) | **Yes**. The agreement defines a User as "an individual **or a bot** with a user account created by You". | [Agreement v16.0](https://www.jetbrains.com/legal/docs/youtrack/subscription/) definitions; same wording in [License Agreement v15](https://www.jetbrains.com/legal/docs/youtrack/license/) |
| **Permanent tokens / OAuth grants** | No extra seat. A token "authorizes every request as the YouTrack account that owns the token", so it rides on an account that is already counted. | Inference from [MCP Server](https://www.jetbrains.com/help/youtrack/server/model-context-protocol-server.html) (27 Oct 2026). **Unverified** as an explicit licensing statement. |
| **guest** account | **Unverified**. The docs don't say. A JetBrains staff forum answer (old, pre-2023) says an *active* guest counts and a banned one doesn't. The setup wizard lets you untick "Enable login as guest", which bans it. | [Forum: licensing and account limit](https://youtrack-support.jetbrains.com/hc/en-us/community/posts/205790579/comments/205935499); [Manage the Guest User Account](https://www.jetbrains.com/help/youtrack/server/managing-guest-users.html) |
| Default `admin` account | Presumably yes, as an unbanned standard user. **Unverified**: no explicit statement. | Inference from [User Types](https://www.jetbrains.com/help/youtrack/server/manage-user-types.html) |

The live count is shown under *Administration > System Settings > Global Settings > License Details > Users and agents*, as "active users and helpdesk agents ... compared to the limits stored in your license key" ([License Details](https://www.jetbrains.com/help/youtrack/server/license-details.html), 31 Aug 2026).

**Budget for this project:** 2 humans + `admin` (unless one human *is* the admin) + 1–2 bot accounts for AI agents + guest (if left active) comes to about 4–6 of 10 seats.

### Features: included vs excluded

| Feature | Free plan? | Source |
|---|---|---|
| Epics / parent–child issues, agile boards | Included; no license gate documented | [Agile Boards for Epics](https://www.jetbrains.com/help/youtrack/server/manage-epics-on-agile-board.html) (17 Sep 2026) |
| Knowledge Base articles | Included; no license gate documented | [Knowledge Base](https://www.jetbrains.com/help/youtrack/server/knowledge-base.html) (17 Sep 2026) |
| Helpdesk | Included: 3 agents, unlimited reporters. "Every YouTrack license that covers version 2023.1 or later supports helpdesk projects." | [Helpdesk License](https://www.jetbrains.com/help/youtrack/server/helpdesk-license.html) |
| Workflows | Included; no license gate documented | [Configuration Parameters](https://www.jetbrains.com/help/youtrack/server/youtrack-java-start-parameters.html) (workflow mail limit etc.); no gate found |
| VCS integrations (GitLab.com) | Included. **Requires inbound internet reachability for webhooks** (see reverse-proxy.md). | [GitLab Integration](https://www.jetbrains.com/help/youtrack/server/integration-with-gitlab.html) (17 Sep 2026) |
| REST API | Included: "the general REST API, which is always enabled" | [Server Configuration](https://www.jetbrains.com/help/youtrack/server/server-configuration-settings.html) (27 Oct 2026) |
| MCP server (`<base-url>/mcp`) | No license gate documented. The ChatGPT/Claude directory connectors need build **2026.2.18687+** and CIMD. | [MCP Server](https://www.jetbrains.com/help/youtrack/server/model-context-protocol-server.html) (27 Oct 2026) |
| JetBrains AI Assistant | "For YouTrack Server, this feature is available for all users except on installations whose paid subscriptions have expired." It needs **outbound internet**, a **CA-signed TLS cert** on the install, a supported location, and it runs on weekly free credits. | [JetBrains AI](https://www.jetbrains.com/help/youtrack/server/jetbrains-ai.html) (17 Sep 2026) |
| Custom application logos | **Excluded**: "only supported for YouTrack installations that use a commercial license" | [Server Configuration](https://www.jetbrains.com/help/youtrack/server/server-configuration-settings.html) |
| Vendor support on the free plan | **Unverified**. The blog says "full feature set, support, and AI Assistance continue to be included ... with the YouTrack subscriptions", which is ambiguous for the free plan. Agreement v15 let a *downgraded* server "receive support even without a User Pack Subscription", but v16 doesn't restate that. | [Blog, June 2025](https://blog.jetbrains.com/youtrack/2025/06/new-youtrack-prices-starting-from-october-2025/); [License Agreement v15](https://www.jetbrains.com/legal/docs/youtrack/license/) §3(b)(iv) |

I found no other free-vs-paid feature matrix. The buy page is JS-rendered and its feature text couldn't be read. Its embedded pricing data names the free SKU "YouTrack Server Subscription Paid agents. 10 free users" (`YTS10A`). See [Buy YouTrack](https://www.jetbrains.com/youtrack/buy/?section=server&server-pricing-type=new).

## A2. How the free license is obtained and applied

- **Activation path (documented):** *Administration > System Settings > Global Settings > License Details*, click "switch to our Free Plan", then **Save**. "The values in the License username and License key fields are replaced with the credentials for the free plan." See [Managing Your YouTrack Server License](https://www.jetbrains.com/help/youtrack/server/manage-youtrack-server-license.html) and [License Details](https://www.jetbrains.com/help/youtrack/server/license-details.html). The docs mention no JetBrains Account step for the free plan. A JetBrains Account is required to *purchase* packs ([Agreement v16.0](https://www.jetbrains.com/legal/docs/youtrack/subscription/) §3(d)(iii)).
- **On first start:** the wizard has a *Confirm License* step: "verify the license name and key". The screenshot caption reads "license name, key, and expiration" ([Installation](https://www.jetbrains.com/help/youtrack/server/youtrack-docker-installation.html), 17 Sep 2026). **Unverified:** whether a fresh 2026.2 install is pre-filled with the free plan or with an expiring trial key. The agreement's wording "if You have activated the free plan" suggests it's an explicit activation. *Check on first run, and switch to Free Plan before creating users.*
- **Config parameters:** `jetbrains.youtrack.licenseName` and `jetbrains.youtrack.licenseKey` exist, with Location "Global Settings | License Details" ([Configuration Parameters](https://www.jetbrains.com/help/youtrack/server/youtrack-java-start-parameters.html), 17 Sep 2026). Seeding them via `configure -J-D...` is **Unverified**; the UI is the documented path.
- **Expiry / renewal:** neither the docs nor agreement v16 give the free plan a term or a renewal step. Only *annual subscriptions* have a "License valid until" date. **Unverified** whether the free-plan key itself carries a date. Read the *License valid until* field after activation. **Measured 2026-11-18 (2026.2.19840, Free plan chosen in the wizard before any user existed):** License Details shows no date.
- **Internet access:**
  - The agreement requires "a suitable internet connection in order to access Your JetBrains Account and to receive any deliverables" (§3(d)(v), both [v16.0](https://www.jetbrains.com/legal/docs/youtrack/subscription/) and [v15](https://www.jetbrains.com/legal/docs/youtrack/license/)). Neither agreement has a license-verification or phone-home clause.
  - **Unverified:** that the free plan runs indefinitely with no egress at all.
  - Features that do need egress:
    - the daily update check ("YouTrack automatically checks for available updates once a day"; disable with `jetbrains.youtrack.disableCheckForUpdate`), per [Server Configuration](https://www.jetbrains.com/help/youtrack/server/server-configuration-settings.html) and [Configuration Parameters](https://www.jetbrains.com/help/youtrack/server/youtrack-java-start-parameters.html)
    - JetBrains AI ([JetBrains AI](https://www.jetbrains.com/help/youtrack/server/jetbrains-ai.html))
    - GitLab.com API calls
    - Docker Hub image pulls
    - optional anonymous usage statistics (`statistics-upload`, default `false`, set in the wizard)

## A3. Exceeding the limit; paid tiers (upgrade path only)

- **When the limit is hit:**
  - Changing a user's type past the limit shows "a message [that] warns you about the license limitations". You then reallocate seats or buy more ([User Types](https://www.jetbrains.com/help/youtrack/server/manage-user-types.html)). Adding helpdesk agents works only "if the number of free agent licenses allows it" (same page).
  - **Unverified for 2026.2:** what happens when an 11th user is created or self-registers. A very old forum thread (YouTrack 3 era) shows "Can't create user due to license restrictions: users limit exceeded" ([forum](https://youtrack-support.jetbrains.com/hc/en-us/community/posts/206574815/comments/205637995)). Nothing documents auto-banning.
  - The documented way to stay within the limit is to ban accounts ([Ban User Accounts](https://www.jetbrains.com/help/youtrack/server/ban-user-accounts.html)).
- **Model since 2026-06-23:** "Commercial YouTrack Server usage is available as a perpetual license (for licenses purchased before June 23, 2026) or an annual user pack subscription (starting from June 23, 2026)." Packs can't be combined, so buy the smallest one that covers the head-count ([Managing Your YouTrack Server License](https://www.jetbrains.com/help/youtrack/server/manage-youtrack-server-license.html)). Under agreement v16 a pack is a "time-limited right to use" ([§3(b)(ii)](https://www.jetbrains.com/legal/docs/youtrack/subscription/)).
- **Prices.** USD, US storefront, taken from the pricing JSON embedded in the [buy page](https://www.jetbrains.com/youtrack/buy/?section=server&server-pricing-type=new) on 2026-11-17. Regional pricing and VAT vary.

  | SKU | Users | Price / year |
  |---|---|---|
  | `YTS10A` | 10 (free) | $0 |
  | `YTS15` | 15 | $900 |
  | `YTS25` | 25 | $1,500 |
  | `YTS50` | 50 | $3,000 |
  | Additional agent (`ADD-A`) | n/a | $72 per agent |

  The buy page's `agents` block also shows a renewal price of $36 per agent.
- **Lapse behaviour (paid):** there's a 7-day grace period. After it, "access is restricted until an administrator applies a renewed license key or switches the installation to the free plan. During this time, administrators can still open the license settings and work with backups." See [Managing Your YouTrack Server License](https://www.jetbrains.com/help/youtrack/server/manage-youtrack-server-license.html); agreement v16 §3(b)(v) calls this "limited functionality mode".

## A4. Evaluation vs. live use

- **No product-level "evaluation mode" to convert:**
  - The Docker image "is suitable for evaluation purposes and production use" ([Installation](https://www.jetbrains.com/help/youtrack/server/youtrack-docker-installation.html); same text on [Docker Hub](https://hub.docker.com/r/jetbrains/youtrack)).
  - The only "demo" notion is a container started **without** mapped volumes. The image's entrypoint warns that config and data then live only in anonymous volumes (`run.sh` in [`jetbrains/youtrack:2026.2.19840`](https://hub.docker.com/layers/jetbrains/youtrack/2026.2.19840/images/sha256-4cfddc924ebad35864afc9fc003e5410c3c74755491689fe7e8a3ca0f4db8916)). Map volumes from the very first start.
- **Trial Subscription (avoid it):**
  - Agreement v16 §3(b)(vi) says that, "If offered by Us, You may be eligible for one (1) evaluation Subscription ... When the Trial Subscription ends, the Server will automatically be switched to limited functionality mode, in which only Your Users with admin permissions will be able to log in" ([Agreement v16.0](https://www.jetbrains.com/legal/docs/youtrack/subscription/)).
  - Search-engine snippets of the JS-rendered buy page describe a "60-day trial with up to 10,000 users and 100 support agents" that "go[es] back to the free plan" afterwards. **Unverified.** I couldn't read the page text, and the snippet conflicts with the agreement about what happens when the trial ends.
  - Either way, a trial is the only path that forces a license transition later. On the free plan from day one, live use needs no license change at all.
- **Staging copy is allowed:** one staging server may share the key ([Agreement v16.0](https://www.jetbrains.com/legal/docs/youtrack/subscription/) §3(a)(iii)). A throwaway rehearsal clone (e.g. for upgrade tests) is therefore licensed.

## Open questions / decisions for the user

1. **Seat plan:** one shared bot account for all AI agents/MCP clients, or one per agent (each costs a seat)? Should the human admin also be the `admin` account to save a seat?
2. **Guest account:** untick "Enable login as guest" in the wizard (it saves a possible seat and is safer), unless anonymous read access is wanted.
3. **Trial:** confirm we **never** start a Trial Subscription, and that the first-run *Confirm License* screen is checked and switched to Free Plan before onboarding.
4. **Egress policy for VM 112:** JetBrains AI, the daily update check, GitLab.com and Docker Hub all need outbound HTTPS. Decide whether to allow it, or to disable the AI features and the update check. Whether the free plan works fully offline is **Unverified**.
5. **JetBrains AI:** this sends issue and article text to external LLM providers via JetBrains ([JetBrains AI](https://www.jetbrains.com/help/youtrack/server/jetbrains-ai.html)). Enable it, or keep it off?
6. **Helpdesk:** needed at all? It costs nothing on the free plan, but each agent also uses one of the 10 user seats.
