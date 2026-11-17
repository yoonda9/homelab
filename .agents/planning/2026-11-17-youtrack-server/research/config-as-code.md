# YouTrack Server 2026.2 configuration as code: REST coverage, Epics model, tooling

Researched 2026-11-17. Sources:
- YouTrack Server **2026.2** docs and the YouTrack Developer Portal REST reference (page dates inline).
- The live OpenAPI document at `youtrack.jetbrains.com/api/openapi.json` (reports version 2026.4, 157 paths).
- The npm registry, the OpenTofu and Terraform registries, Ansible Galaxy and GitHub.

The "eval install becomes the live install" premise comes from `install-and-upgrade.md` and `licensing-free-tier.md`. The REST and token basics are in `api-and-mcp.md`.

## Summary

Since 2026.1 the documented YouTrack REST API can create and update most **content-shaped configuration**:
- projects (Scrum/Kanban templates), custom fields and value bundles, issue link types, agile boards (from templates) and sprints
- Knowledge Base articles, users, groups, roles and role assignments
- the backup schedule and global settings (SMTP host/port/login, system, CORS, locale, licence)

It does **not** document endpoints for:
- **VCS integrations** (no public API, [JT-52211](https://youtrack.jetbrains.com/issue/JT-52211), open)
- **apps and workflows** (the official `youtrack-app` CLI uploads them through an undocumented `/api/admin/apps/import`)
- OAuth clients and the CIMD toggle
- the SMTP password

**Epics are not a first-class object.** An Epic is a value of the project's `Type` enum, joined to children by the predefined **Subtask** link (`parent for`/`subtask of`) and shown on a board whose swimlanes are `Type: Epic`. The **Scrum project template** creates all of that in one step.

Tooling:
- No JetBrains Terraform provider or Ansible collection was found (a negative result, so **Unverified** as absolute).
- The community OpenTofu provider `elcait/youtrack` (v1.5.0, first release June 2026, 1 star, one main author) and the Ansible collection `jpe_ansible.youtrack` (0.6.0, created 2026-11-13) are too young to bet on.
- JetBrains' own `youtrack-cli` (v0.8.2, pre-1.0) and `youtrack-app` (1.0.3) are official but young.

**Recommendation:** because the eval instance itself goes live, nothing has to be *migrated*; the in-app backup carries every setting. Automate only a small, idempotent REST bootstrap (backup schedule, groups, roles, bot user, projects from the Scrum template, link types/bundle values) as a `just` recipe. Keep the wizard, licence, auth/2FA, SMTP secret, OAuth/CIMD, the GitLab VCS integration and tokens as a UI runbook checklist.

```mermaid
flowchart TD
    A["just yt-bootstrap<br/>(operator workstation, after wizard + Free Plan)"] --> B["Load admin token from ansible vault<br/>(scope: YouTrack, plus YouTrack Administration only if /hub/api is used)"]
    B --> C{"GET /api/users/me<br/>200 and admin?"}
    C -- no --> X["Stop: fix token / run UI checklist first"]
    C -- yes --> D["Declared config (YAML in repo)"]
    D --> E1["backup: POST /api/admin/databaseBackup/settings<br/>cronExpression, filesToKeep, isOn"]
    D --> E2["groups, roles, assignedRoles<br/>/api/groups, /api/roles, /api/assignedRoles (2026.1+)"]
    D --> E3["bot user: POST /api/users<br/>+ /api/admin/projects/ID/team/ownUsers"]
    D --> E4["projects: GET by shortName, else<br/>POST /api/admin/projects?template=scrum"]
    D --> E5["bundle values, custom fields, link types<br/>/api/admin/customFieldSettings/..., /api/issueLinkTypes"]
    D -. optional .-> E6["apps/workflows: youtrack-app upload + attach<br/>(undocumented /api/admin/apps/import)"]
    E1 & E2 & E3 & E4 & E5 & E6 --> F["Each step: GET by natural key, diff, POST only on change<br/>(idempotent, never DELETE)"]
    F --> G["Print drift report, exit non-zero on unexpected drift"]
    H["UI runbook checklist (manual, once)"] -.-> A
    H --> H1["wizard: base URL, admin, guest off"]
    H --> H2["Free Plan, SMTP password, 2FA / auth modules"]
    H --> H3["CIMD toggle / OAuth clients, bot permanent tokens"]
    H --> H4["GitLab VCS integration + PAT, board column tweaks"]
```

## 8.1 What the REST API can create or update

All of these are in the Developer Portal REST reference. Paths are under `<base-url>/api`.

| Area | Endpoint (create/update) | Permission | Notes |
|---|---|---|---|
| Projects | `POST /api/admin/projects?template=scrum\|kanban`; `POST /api/admin/projects/{id}` | Create Project | "Possible values: `scrum`, `kanban`" for `template` ([Projects](https://www.jetbrains.com/help/youtrack/devportal/resource-api-admin-projects.html)). The `Project.template` boolean marks a project *as* a custom template. Creating *from* a custom template via REST is **Unverified**. |
| Custom fields | `POST /api/admin/customFieldSettings/customFields`; attach with `POST /api/admin/projects/{id}/customFields` | Update Project or Low-level Admin Write | ([Custom Fields](https://www.jetbrains.com/help/youtrack/devportal/resource-api-admin-customFieldSettings-customFields.html), [Project Custom Fields](https://www.jetbrains.com/help/youtrack/devportal/resource-api-admin-projects-projectID-customFields.html)) |
| Value bundles (enum, state, owned, version, build, user) | `POST /api/admin/customFieldSettings/bundles/{type}` and `…/{bundleID}/values` | Update Project or Low-level Admin Write | e.g. [Enum Bundles](https://www.jetbrains.com/help/youtrack/devportal/resource-api-admin-customFieldSettings-bundles-enum.html). **Issue types incl. Epic** are values in the `Type` enum bundle; add one with the "Add a Value to a Set" use case ([use case](https://www.jetbrains.com/help/youtrack/devportal/api-usecase-add-value-to-bundle.html)). |
| Issue link types | `POST /api/issueLinkTypes`, `POST /api/issueLinkTypes/{id}` | Low-level Admin Write | Fields: `name`, `sourceToTarget`, `targetToSource`, `directed`, `aggregation`. The predefined **Subtask** type is `"sourceToTarget": "parent for"`, `"targetToSource": "subtask of"`, aggregation ([Issue Link Types](https://www.jetbrains.com/help/youtrack/devportal/resource-api-issueLinkTypes.html)). Subtask and Duplicate are "Read-only" ([Link Types](https://www.jetbrains.com/help/youtrack/server/link-types.html)). |
| Agile boards | `POST /api/agiles?template=kanban\|scrum\|version\|custom\|personal`; `POST /api/agiles/{id}`; `/api/agiles/{id}/sprints` | board owner / project rights | ([Agiles](https://www.jetbrains.com/help/youtrack/devportal/resource-api-agiles.html)). `columnSettings`, `sprintsSettings` and the sharing settings are marked **Read-only** on the [Agile entity](https://www.jetbrains.com/help/youtrack/devportal/api-entity-Agile.html), so fine column layout is effectively UI-only. Partial. |
| Knowledge Base | `POST /api/articles` (`project`, `parentArticle`, `summary`, `content`) | Create Article | ([Articles](https://www.jetbrains.com/help/youtrack/devportal/resource-api-articles.html)) |
| Users | `POST /api/users` (required: `login`, `password`) | Create User | ([Users](https://www.jetbrains.com/help/youtrack/devportal/resource-api-users.html)). `userType` is read-only (2026.2). Notification prefs: `/api/users/{id}/profiles/notifications`. |
| Groups, team | `POST /api/groups`; `/api/admin/projects/{id}/team/ownUsers` and `…/team/groups` | admin | Hub project/team endpoints "are no longer available for YouTrack data" from 2026.1 ([deprecations](https://www.jetbrains.com/help/youtrack/devportal/hub-rest-api-deprecated-endpoints-2026-1.html)) |
| Roles, permissions | `POST /api/roles`, `POST /api/assignedRoles`, `GET /api/permissions` | admin | "Available since YouTrack 2026.1" ([Roles](https://www.jetbrains.com/help/youtrack/devportal/resource-api-roles.html), [Assigned Roles](https://www.jetbrains.com/help/youtrack/devportal/resource-api-assignedRoles.html)) |
| Backup schedule | `POST /api/admin/databaseBackup/settings` (`cronExpression`, `filesToKeep`, `isOn`, `archiveFormat` TAR_GZ/ZIP, `notifiedUsers`) | admin | ([Database Backup Settings](https://www.jetbrains.com/help/youtrack/devportal/operations-api-admin-databaseBackup-settings.html)) |
| SMTP | `POST /api/admin/globalSettings/notificationSettings` → `emailSettings` (`isEnabled`, `host`, `port`, `mailProtocol` SMTP/SMTPS/SMTP_TLS, `anonymous`, `login`, `from`, `replyTo`, `sslKey`) | admin | **No password attribute is documented** ([EmailSettings](https://www.jetbrains.com/help/youtrack/devportal/api-entity-EmailSettings.html)). Setting the SMTP secret via REST is **Unverified**. |
| System, CORS, appearance, locale, licence | `POST /api/admin/globalSettings/{systemSettings,restSettings,appearanceSettings,localeSettings,license}` | admin | `SystemSettings`: `baseUrl`, `maxUploadFileSize`, `administratorEmail`, `allowStatisticsCollection` ([SystemSettings](https://www.jetbrains.com/help/youtrack/devportal/api-entity-SystemSettings.html)). `License`: `username`, `license` key ([License](https://www.jetbrains.com/help/youtrack/devportal/api-entity-License.html)). |
| Auth modules | Hub REST API "Auth Modules" (`/hub/api/rest/authmodules`) | token with **YouTrack Administration** scope | ([Hub REST API Reference](https://www.jetbrains.com/help/youtrack/devportal/hub-rest-api-reference.html), 18 Sep 2026) |
| Workflows / apps | **Not in the REST reference**, and not among the 157 paths of the live OpenAPI document | Update App Content (2026.2) to import | JetBrains' `youtrack-app` CLI uploads with `POST /api/admin/apps/import` (multipart ZIP), and attaches/configures via `/api/admin/projects/{id}/appConfigurations` and `/api/admin/apps/{id}/globalConfig`. Read from the published `@jetbrains/youtrack-apps-tools@1.0.3` source; **undocumented**. UI path: *Administration > Workflows > New workflow > Upload ZIP file* ([Upload and Download Workflows](https://www.jetbrains.com/help/youtrack/server/import-export-workflows.html), 9 Nov 2026). |
| VCS integrations (GitLab) | **No public API.** Entities like [GitLabChangesProcessor](https://www.jetbrains.com/help/youtrack/devportal/api-entity-GitLabChangesProcessor.html) are documented, but there is no create resource. | n/a | JetBrains staff (2022) on [JT-52211](https://youtrack.jetbrains.com/issue/JT-52211): "we are not going to expose this api nearest time". They offered only an internal `POST /api/admin/integrations/vcsHostingServers/{id}/changesProcessors/{id}` workaround with ids from dev tools. Treat it as UI-only. |
| OAuth clients, CIMD toggle | none documented | Low-level Admin Write | UI: *Administration > Access Management > OAuth Clients* ([OAuth Clients](https://www.jetbrains.com/help/youtrack/server/oauth-clients.html)). REST is **Unverified**. |
| Permanent tokens | UI (*Users > Account Security > New token*); Hub API possible | Update User | ([Manage Authentication Tokens](https://www.jetbrains.com/help/youtrack/server/manage-authentication-tokens.html)) |

**Idempotency is on us.** There is no upsert. IDs are database IDs (`80-3`). By default responses carry only `id`/`$type` unless `fields=` is given ([Fields Syntax](https://www.jetbrains.com/help/youtrack/devportal/api-fields-syntax.html)). A bootstrap must look objects up by natural key (`shortName`, `name`, `login`) and then POST.

## 8.2 How Epics are modelled in 2026.2

- **Model.** "In YouTrack, each epic, user story, and task is simply a different type of issue. The relationship between them is defined by issue links. Tasks are linked as subtasks to their parent user stories. User stories are linked as subtasks to their parent epics" ([Agile Boards for Epics](https://www.jetbrains.com/help/youtrack/server/manage-epics-on-agile-board.html), 17 Sep 2026).
  - Board shape: "Swimlanes represent epics. Cards represent user stories. Subtasks on cards represent tasks." The tutorial recommends **two boards**, one for leadership and one for the dev team.
  - **There is no first-class Epic entity.** The pieces are:
    - `Type` = Epic, an enum value
    - the predefined **Subtask** link (aggregation, read-only)
    - board swimlanes "identified by Issues from field Type", values "Epic"
- **For existing projects,** the tutorial says: "Verify the sets of values that are used in the Type field … If they don't exist, add the values Epic, User Story, and Task", then build a Scrum board whose swimlanes come from Type = Epic (same page).
- **What the predefined templates give you** ([Project Templates](https://www.jetbrains.com/help/youtrack/server/project-templates.html), 17 Sep 2026; per-template pages, all 17 Sep 2026):

  | Template | `Type` values | Boards created | Epic-ready? |
  |---|---|---|---|
  | [Scrum](https://www.jetbrains.com/help/youtrack/server/scrum-project-template.html) | Epic, User Story, Task, Bug | **Two:**<br>- "[Project] Project Management": query `Type: Epic, {User Story}`, swimlanes = Type `Epic`, Story points<br>- "[Project] Development": swimlanes = User Story, Ideal days<br>Plus the Scrum workflow. | **Yes, out of the box** |
  | [Default](https://www.jetbrains.com/help/youtrack/server/default-project-template.html) | Bug, Cosmetics, Exception, Feature, Task, Usability Problem, Performance Problem, **Epic** | none listed; workflows include Subtasks and Subtask Inherit Fix Versions | Type only; build the board |
  | [Kanban](https://www.jetbrains.com/help/youtrack/server/kanban-project-template.html) | *no Type field* (Stage, Assignee, Priority) | one Kanban board, WIP 5 | No |
  | [Project Management](https://www.jetbrains.com/help/youtrack/server/project-management-project-template.html) | Milestone, Task, Subtask | one board by State | No (Milestones instead) |
  | [Task Management](https://www.jetbrains.com/help/youtrack/server/task-management-project-template.html) | *no Type field* | one board | No |

- **Template settings are fixed.** "The configurations for predefined templates are read-only", and a later change to a template never touches existing projects ([Project Templates](https://www.jetbrains.com/help/youtrack/server/project-templates.html)). The Scrum template is reachable from REST as `template=scrum` (8.1). So the Epic setup is a single API call.

## 8.3 Tooling: providers, collections, CLIs, export/import

| Tool | Owner | Status (2026-11-17) | What it covers | Verdict |
|---|---|---|---|---|
| [JetBrains/youtrack-cli](https://github.com/JetBrains/youtrack-cli) (`youtrack`) | JetBrains (official), Go, Apache-2.0 | created 2026-02-27; **v0.8.2** 2026-11-12; 15 stars | project, field (+bundle), role, group, board, workflow, settings, app, user, article, `raw` REST | Good for interactive and agent use. Pre-1.0, so pin a version if scripted. |
| [`@jetbrains/youtrack-apps-tools`](https://www.npmjs.com/package/@jetbrains/youtrack-apps-tools) (`youtrack-app`) | JetBrains, Apache-2.0 | 1.0.3, 2026-08-20 | app/workflow `upload`, `download`, `validate`, `attach`/`detach`, `settings-set`, `enable` | The only official path to script app/workflow upload. Uses undocumented endpoints. ([external editor docs](https://www.jetbrains.com/help/youtrack/devportal/js-workflow-external-editor.html)) |
| `@jetbrains/youtrack-scripting-api` | JetBrains | last publish 2022-05-27 | workflow API typings | Stale; typings only |
| OpenTofu provider [`elcait/youtrack`](https://github.com/ELCAIT/terraform-provider-youtrack) | ELCAIT (community), MPL-2.0 | repo created 2026-05-12; **v1.5.0** 2026-11-12; 1 star, 0 forks; one contributor with 182 commits | 28 resources: `project`, `custom_field`, `enum_bundle`, `state_bundle`, `owned_bundle`, `issue_link_type`, `role`, `role_assignment`, `user`, `nested_group`, `database_backup_settings`, `notification_settings`, `global_settings`, `system_settings`, `rest_settings`, `project_app`, `app_global_config`, `auth_module_oauth2`, … | Fits the repo's `tofu/` stack, but bus factor 1 and 6 months old. Listed on the [OpenTofu registry](https://search.opentofu.org/provider/elcait/youtrack/latest); not found on the Terraform registry. **Watch, don't adopt yet.** |
| Ansible [`jpe_ansible.youtrack`](https://github.com/jpe-ansible/ansible-youtrack) | community, Apache-2.0 | created 2026-11-13; 0.6.0; 0 stars; not on Galaxy search | roles that converge enum/state bundles, global custom fields and issue link types | Too new. Galaxy search for "youtrack" found no other config collection. Older GitHub roles only *install* YouTrack. |
| Official Terraform provider / Ansible collection | JetBrains | **none found** | n/a | Negative search; **Unverified** as absolute |

Built-in ways to carry configuration:
- **Same instance, eval → live:** nothing to carry. Backups are full snapshots, and the restore path is the wizard (`install-and-upgrade.md` B3/B5).
- **Custom project templates.** Any project can be converted into a template; new projects copy its fields, roles, team, workflows and notification settings. VCS integrations "are copied … [and] disabled". This is in-instance only ([Custom Project Templates](https://www.jetbrains.com/help/youtrack/server/custom-project-templates.html), 17 Sep 2026).
- **Import from YouTrack** (instance to instance):
  - Migrates "projects, issues, articles, comments, attachments, tags, issue links, work items, issue history, custom fields, users, and groups".
  - It does **not** import reports, dashboards, **agile boards** or work item types.
  - Both instances must be able to reach each other, and you need an admin token with the YouTrack + YouTrack Administration scopes ([Import from YouTrack](https://www.jetbrains.com/help/youtrack/server/import-from-youtrack.html), 17 Sep 2026).
- **Workflow ZIP** download/upload between instances ([Upload and Download Workflows](https://www.jetbrains.com/help/youtrack/server/import-export-workflows.html)).
- **Rehearsal clones.** For a restored staging or rehearsal clone, set `-Djetbrains.youtrack.dumbMode=true`. With it, YouTrack "doesn't generate notifications, update webhooks, retrieve email messages … or send HTTP requests for workflows", so a clone can't fight the live instance over GitLab hooks ([Configuration Parameters](https://www.jetbrains.com/help/youtrack/server/youtrack-java-start-parameters.html), 17 Sep 2026).

## 8.4 Recommendation: automate vs runbook (2 people, eval → live)

**Premise.** The evaluation install *is* the live install (Free Plan from day one, fixed base URL). So configuration never has to move between instances, and the in-app backup is the authoritative carrier. Config-as-code here buys three things:
1. a documented, reviewable baseline
2. a drift check
3. a fast rebuild of the *baseline* if the instance is ever recreated from scratch rather than restored

That justifies a **small** bootstrap, not a full IaC model.

**Automate** (one idempotent script: declared YAML in the repo → GET by natural key → POST on difference → never DELETE; `just yt-bootstrap`, optionally called by the `youtrack` Ansible role once the container answers):
1. Backup schedule (`cronExpression`, `filesToKeep`, `isOn`). This is the most important setting to keep from drifting.
2. Groups (`humans`, `agents`), the custom **Agent** role (no delete, no admin; see `api-and-mcp.md` 7.4) and a **Read-only Agent** role, plus role assignments (2026.1+ endpoints).
3. The bot user and its project-team membership. Token minting stays manual.
4. Projects created with `template=scrum`, which brings Epic types and the Epic swimlane board, plus any extra `Type` values, custom fields and link types.
5. Optional, only once custom apps or MCP tools exist: `youtrack-app upload`/`attach` with a pinned CLI version.

Implementation language: plain HTTP against the *documented* endpoints, in Python like the repo's other `scripts/` with a `scripts/test_*.py` guard. This avoids depending on pre-1.0 CLIs or a bus-factor-1 provider. The token comes from `ansible/group_vars/all/vault.yml` (pattern in `repo-conventions.md`).

**Leave as UI, with a runbook checklist** (each done once, or yearly):
- first-run wizard (base URL, admin, guest off); Free Plan activation
- SMTP password (REST support **Unverified**)
- 2FA / auth modules
- CIMD toggle and OAuth clients
- bot permanent tokens
- the **GitLab VCS integration** and its PAT (no public API; yearly PAT rotation per integration; see `gitlab-integration.md`)
- board column/WIP tweaks (read-only in the REST entity)
- notification templates, dashboards, saved searches

**Revisit later:** `elcait/youtrack` for OpenTofu, if it gains users and a second maintainer. It already covers roles, bundles, projects and backup settings, and would replace the script.

## Open questions / decisions for the user

1. **Scope of the bootstrap:** only the five items above, or also KB skeleton articles (a root "Runbooks" tree) and saved searches? Fewer objects mean less drift-checking code.
2. **Where it runs:** a standalone `just yt-bootstrap` from the operator box, or a task at the end of the `youtrack` Ansible play? The latter couples a live-app API call to every `just play-youtrack`.
3. **Template choice:** is the **Scrum** template (Epic/User Story/Task/Bug, two boards, sprints) right for a 2-person team, or would the Default template (Epic in Type, no boards) plus one hand-built Epics board be lighter?
4. **Provider watch:** accept `elcait/youtrack` as a future candidate, or rule out third-party providers for this repo?
5. **Rehearsal clone:** do we want a documented restore-rehearsal path (a clone with `dumbMode=true`, licensed as the one staging server)? It would also exercise the bootstrap's drift check against a restored backup.
6. **Verify on the eval install** (the **Unverified** items):
   - whether `template=<custom template>` works via REST
   - whether the SMTP password is settable via REST
   - whether the CIMD toggle has a REST equivalent
