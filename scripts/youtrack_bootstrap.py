#!/usr/bin/env python3
"""Converge YouTrack's in-app baseline from the repo (design 4.6, steps 1-9).

Reads `youtrack_bootstrap:` from ansible/group_vars/youtrack/vars.yml and, for
each object, does GET by natural key -> compare -> POST only if different. A
second run therefore issues zero writes.

Hard limits, pinned by scripts/test_youtrack_bootstrap.py:
  * only GET and POST are ever sent (no DELETE: nothing is removed, drift that
    would need a removal is reported instead);
  * human accounts are never created (a listed login that does not exist is a
    drift row, exit 2);
  * the `agent` password is random, sent once and discarded, never printed;
  * groups other than those named in a project's `team` are never added to it
    (so `agents` never gets team membership);
  * the token comes from YOUTRACK_ADMIN_TOKEN in this command's environment or
    a hidden prompt; empty / CHANGEME is refused before any request.

Exit: 0 converged (or dry-run plan), 2 drift it refuses to fix, 1 usage/abort.
A non-dry run is operator-only (a session token); --dry-run is safe anywhere.

REST shapes follow the 2026.1+ docs; the ones the docs leave open (role
permission bodies, board swimlane POST, effective permissions) are measured at
the operator gate, and degrade to a "UI checklist" / "verify in UI" row.
"""

import argparse
import getpass
import json
import os
import pathlib
import secrets
import sys
import urllib.error
import urllib.parse
import urllib.request

import yaml

REPO_ROOT = pathlib.Path(__file__).resolve().parent.parent
DEFAULT_VARS = REPO_ROOT / "ansible" / "group_vars" / "youtrack" / "vars.yml"
DEFAULT_BASE = "https://youtrack.yoonnation.com"
LOOPBACK = {"127.0.0.1", "localhost", "::1"}


class Abort(Exception):
    pass


class Client:
    def __init__(self, base, token, dry_run):
        self.base, self.token, self.dry_run = base.rstrip("/"), token, dry_run

    def _req(self, method, path, params=None, body=None):
        if method not in ("GET", "POST"):
            raise Abort(f"refusing {method}: the bootstrap only reads and creates/updates")
        url = self.base + path + ("?" + urllib.parse.urlencode(params) if params else "")
        data = json.dumps(body).encode() if body is not None else None
        req = urllib.request.Request(url, data=data, method=method, headers={
            "Authorization": f"Bearer {self.token}",
            "Accept": "application/json",
            "Content-Type": "application/json",
        })
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                raw = r.read()
        except urllib.error.HTTPError as e:
            raise ApiError(e.code, f"{method} {path} -> HTTP {e.code}") from None
        except urllib.error.URLError as e:
            raise Abort(f"cannot reach {self.base}: {e.reason}") from None
        return json.loads(raw) if raw else {}

    def get(self, path, fields, **params):
        return self._req("GET", path, {"fields": fields, "$top": "-1", **params})

    def write(self, path, body, **params):
        """POST unless --dry-run; a dry run returns {} so dependants see no id."""
        if self.dry_run:
            return {}
        return self._req("POST", path, params or None, body)


class ApiError(Exception):
    def __init__(self, status, msg):
        super().__init__(msg)
        self.status = status


class Table:
    def __init__(self, dry_run):
        self.rows, self.dry_run = [], dry_run

    def add(self, obj, expected, actual, action):
        if self.dry_run and action in ("create", "update", "add"):
            action = "would " + action
        self.rows.append((obj, str(expected), str(actual), action))

    def drift(self):
        return any(r[3].startswith("refuse") for r in self.rows)

    def render(self):
        head = ("object", "expected", "actual", "action")
        rows = [head, *self.rows]
        w = [max(len(r[i]) for r in rows) for i in range(4)]
        for n, r in enumerate(rows):
            print("  ".join(c.ljust(w[i]) for i, c in enumerate(r)).rstrip())
            if n == 0:
                print("  ".join("-" * x for x in w))


def perm_keys(role):
    # A role's permissions are Permission objects {name, key, id} with id == key
    # (measured on 2026.2.19840, 2026-11-18), not {"permission": {...}} wrappers.
    return [p["key"] for p in role.get("permissions", [])]


def perm_body(keys):
    # Referenced by id (= key) WITH $type. Measured 2026-11-18: on a role
    # update, [{"id": k}] without $type answers 200 and WIPES the permissions;
    # [{"key": k}] is a 400. Every role write is still read back in step_roles.
    return [{"id": k, "$type": "Permission"} for k in keys]


def closure(keys, implied):
    # The server adds implied permissions on write (READ_ISSUE brings
    # project-read-basic), so compare against the closure, not the bare list.
    out, todo = set(keys), list(keys)
    while todo:
        for k in implied.get(todo.pop(), ()):
            if k not in out:
                out.add(k)
                todo.append(k)
    return out


HUB_SCOPE = "the token needs the YouTrack Administration scope as well as YouTrack (mint a new session token)"


def step_admin(c, rows):
    me = c.get("/api/users/me", "id,login")
    try:
        c.get("/api/admin/databaseBackup/settings", "isOn")
    except ApiError as e:
        if e.status in (401, 403):
            raise Abort(f"token is not an admin token (HTTP {e.status} on admin settings)") from None
        raise
    # POST /api/users makes YouTrack forward the create to Hub with THIS token.
    # Without the YouTrack Administration scope Hub answers 401, yet YouTrack
    # still answers 200 and keeps a user with no Hub identity (ringId null) that
    # can never sign in or hold a token (measured 2026-11-19: agent 2-2). Hub
    # answers a call it cannot attribute as guest with 200, so compare logins
    # rather than trusting the status.
    try:
        hub = c.get("/hub/api/rest/users/me", "id,login")
    except ApiError as e:
        if e.status in (401, 403):
            raise Abort(f"Hub refused the token (HTTP {e.status}): {HUB_SCOPE}") from None
        raise
    if hub.get("login") != me.get("login"):
        raise Abort(f"Hub sees this token as {hub.get('login')!r}, not {me.get('login')!r}: {HUB_SCOPE}")
    rows.add("admin token", "admin, reaches Hub", me.get("login"), "ok")
    return me


def step_backup(c, cfg, rows):
    want = {"isOn": True, "cronExpression": cfg["cron"], "filesToKeep": cfg["keep"], "archiveFormat": cfg["format"]}
    cur = c.get("/api/admin/databaseBackup/settings", "isOn,cronExpression,filesToKeep,archiveFormat")
    cur = {k: cur.get(k) for k in want}
    if cur != want:
        c.write("/api/admin/databaseBackup/settings", want)
        rows.add("backup schedule", want, cur, "update")
    else:
        rows.add("backup schedule", want, cur, "ok")


def ensure_members(c, gname, logins, groups, users, rows):
    for login in logins:
        uid = users.get(login)
        if login not in users:
            rows.add(f"group {gname} member {login}", "exists", "absent", "refuse: create the account first (never created by script)")
            continue
        g = groups[gname]
        if login in g["logins"]:
            rows.add(f"group {gname} member {login}", "member", "member", "ok")
            continue
        if g["id"]:
            # Measured 2026-11-18: POST the collection /ownUsers with {"id"}. The
            # /users collection is GET-only, and /ownUsers/{userId} (the path the
            # OpenAPI lists) answers 404 for a user who is not yet a member.
            c.write(f"/api/groups/{g['id']}/ownUsers", {"id": uid})
        g["logins"].add(login)
        rows.add(f"group {gname} member {login}", "member", "not a member", "add")


def load_groups(c):
    out = {}
    for g in c.get("/api/groups", "id,name,users(id,login)"):
        out[g["name"]] = {"id": g["id"], "logins": {u["login"] for u in g.get("users", [])}}
    return out


def load_users(c):
    return {u["login"]: u["id"] for u in c.get("/api/users", "id,login")}


def step_groups(c, cfg, managed, rows):
    groups, users = load_groups(c), load_users(c)
    for name, spec in cfg["groups"].items():
        if name not in groups:
            made = c.write("/api/groups", {"name": name})
            groups[name] = {"id": made.get("id"), "logins": set()}
            rows.add(f"group {name}", "exists", "absent", "create")
        else:
            rows.add(f"group {name}", "exists", "exists", "ok")
        ensure_members(c, name, [m for m in spec["members"] if m not in managed], groups, users, rows)
    return groups, users


def step_roles(c, cfg, rows):
    # The config names permissions by display name ("Delete Issue"); the API
    # speaks keys (JetBrains.YouTrack.DELETE_ISSUE). Comparing the two never
    # matches, which would silently keep every `remove` entry, so translate
    # through /api/permissions and refuse a name this server does not list.
    perms = c.get("/api/permissions", "key,name,impliedPermissions(key)")
    cat = {p["name"]: p["key"] for p in perms}
    implied = {p["key"]: [i["key"] for i in p.get("impliedPermissions", [])] for p in perms}
    roles = {r["name"]: r for r in c.get("/api/roles", "id,name,permissions(key)")}
    out = {}
    for name, spec in cfg["roles"].items():
        listed = [n for f in ("remove", "add", "assert_absent", "permissions") for n in spec.get(f, [])]
        unknown = [n for n in listed if n not in cat]
        if unknown:
            rows.add(f"role {name}", "known permission names", f"unknown {unknown}", "refuse: no such permission on this server")
            continue
        if "base" in spec:
            base = roles.get(spec["base"])
            if base is None:
                rows.add(f"role {name}", f"base {spec['base']}", "absent", "refuse: base role missing")
                continue
            remove = {cat[n] for n in spec.get("remove", [])}
            want = [k for k in perm_keys(base) if k not in remove]
            want += [cat[n] for n in spec.get("add", []) if cat[n] not in want]
        else:
            want = [cat[n] for n in spec["permissions"]]
        expect = closure(want, implied)
        bad = [n for n in spec.get("assert_absent", []) if cat[n] in expect]
        if bad:
            rows.add(f"role {name}", f"without {bad}", "present via base or implied", "refuse: role would grant an asserted-absent permission")
            continue
        back = [n for n in spec.get("remove", []) if cat[n] in expect]
        if back:
            rows.add(f"role {name}", f"without {back}", "re-added by an implied permission", "refuse: a kept permission implies a removed one")
            continue
        cur = roles.get(name)
        if cur is None:
            made = c.write("/api/roles", {"name": name, "permissions": perm_body(want)})
            roles[name] = {"id": made.get("id")}
            rows.add(f"role {name}", f"{len(expect)} permissions", "absent", "create")
        elif set(perm_keys(cur)) != expect:
            c.write(f"/api/roles/{cur['id']}", {"name": name, "permissions": perm_body(want)})
            rows.add(f"role {name}", f"{len(expect)} permissions", f"{len(perm_keys(cur))} permissions", "update")
        else:
            rows.add(f"role {name}", f"{len(expect)} permissions", "same", "ok")
            out[name] = roles[name]
            continue
        rid = roles[name].get("id")
        if rid and not c.dry_run:
            got = set(perm_keys(c.get(f"/api/roles/{rid}", "id,name,permissions(key)")))
            if got != expect:
                rows.add(f"role {name}", f"{len(expect)} permissions", f"{len(got)} after the write", "refuse: permissions did not persist; check the role in the UI")
        out[name] = roles[name]
    return out


NO_HUB = "refuse: no Hub identity, so it cannot sign in or hold a token; delete it in Administration > Users (the script never deletes) and re-run"


def step_users(c, cfg, groups, users, rows):
    # ringId is the user's Hub id; null means the user exists only in YouTrack.
    ring = {u["login"]: u.get("ringId") for u in c.get("/api/users", "id,login,ringId")}
    for login, spec in cfg.get("users", {}).items():
        if login not in users:
            # Random, sent once, never printed or stored: the account is used through tokens only.
            made = c.write("/api/users", {"login": login, "fullName": spec["full_name"], "password": secrets.token_urlsafe(24)})
            users[login] = made.get("id")
            if users[login] and not c.get(f"/api/users/{users[login]}", "id,login,ringId").get("ringId"):
                rows.add(f"user {login}", "created with a Hub identity", "created, ringId null", NO_HUB)
                continue
            rows.add(f"user {login}", "exists", "absent", "create")
        elif not ring.get(login):
            rows.add(f"user {login}", "exists with a Hub identity", "exists, ringId null", NO_HUB)
        else:
            rows.add(f"user {login}", "exists", "exists", "ok")
    for gname, spec in cfg["groups"].items():
        ensure_members(c, gname, [m for m in spec["members"] if m in cfg.get("users", {})], groups, users, rows)


def step_projects(c, cfg, me, groups, users, rows):
    projs = {p["shortName"]: p["id"] for p in c.get("/api/admin/projects", "id,shortName,name")}
    for short, spec in cfg["projects"].items():
        if short not in projs:
            made = c.write("/api/admin/projects", {"shortName": short, "name": spec["name"], "leader": {"id": me.get("id")}})
            projs[short] = made.get("id")
            rows.add(f"project {short}", "exists", "absent", "create")
        else:
            rows.add(f"project {short}", "exists", "exists", "ok")
        pid = projs[short]
        team = set()
        if pid:
            team = {u["login"] for u in c.get(f"/api/admin/projects/{pid}/team/users", "id,login")}
        team_groups = list(spec["team"])
        wanted = [m for g in team_groups for m in cfg["groups"][g]["members"]]
        for login in wanted:
            if login not in users:
                continue  # already a refuse row from the group step
            if login in team:
                rows.add(f"team {short} {login}", "member", "member", "ok")
                continue
            if pid:
                # team/users is GET-only on 2026.2 (live OpenAPI); writes go to ownUsers.
                c.write(f"/api/admin/projects/{pid}/team/ownUsers", {"id": users[login]})
            rows.add(f"team {short} {login}", "member", "not a member", "add")
        outsiders = [m for g, s in cfg["groups"].items() if g not in spec["team"] for m in s["members"] if m in team]
        for login in outsiders:
            rows.add(f"team {short} {login}", "not in team", "in team", "refuse: remove in the UI (the script never deletes)")
    return projs


def load_assignments(c):
    # Live shape (2026.2, measured 2026-11-18): {role, holder, scope}, where
    # scope is GlobalScope or ProjectScope{project}. There is no subject/project.
    have = set()
    for a in c.get("/api/assignedRoles", "id,role(id,name),holder(id,name,login),scope($type,project(id,shortName))"):
        scope = a.get("scope") or {}
        short = (scope.get("project") or {}).get("shortName") if scope.get("$type") == "ProjectScope" else None
        have.add((a["role"]["name"], (a.get("holder") or {}).get("name"), short))
    return have


def step_assignments(c, cfg, roles, groups, projs, rows):
    have = load_assignments(c)
    for a in cfg["assignments"]:
        scopes = [None] if a.get("global") else list(a["projects"])
        for scope in scopes:
            key = (a["role"], a["group"], scope)
            label = f"assign {a['role']} -> {a['group']} @ {scope or 'global'}"
            if key in have:
                rows.add(label, "assigned", "assigned", "ok")
                continue
            if a["role"] not in roles:
                rows.add(label, "assigned", "role not converged", "refuse: role has a refuse row above")
                continue
            # POST /api/assignedRoles works although the OpenAPI lists it GET-only
            # (measured 2026-11-18 with a GlobalScope probe, then deleted).
            body = {
                "role": {"id": roles[a["role"]].get("id")},
                "holder": {"id": groups[a["group"]]["id"], "$type": "UserGroup"},
                "scope": {"$type": "ProjectScope", "project": {"id": projs[scope]}} if scope else {"$type": "GlobalScope"},
            }
            c.write("/api/assignedRoles", body)
            rows.add(label, "assigned", "absent", "add")


def step_verify(c, cfg, rows):
    """Read back every membership, team and assignment the config asks for.

    Several write shapes (group ownUsers, team ownUsers, a ProjectScope
    assignment) were not exercised live before the first run, so a write that
    answers 200 but does not persist must surface as a refuse row, not as ok.
    """
    if c.dry_run:
        return
    groups, users = load_groups(c), load_users(c)
    missing = []
    for gname, spec in cfg["groups"].items():
        missing += [f"group {gname} member {m}" for m in spec["members"] if m in users and m not in groups.get(gname, {}).get("logins", set())]
    projs = {p["shortName"]: p["id"] for p in c.get("/api/admin/projects", "id,shortName")}
    for short, spec in cfg["projects"].items():
        if short not in projs:
            missing.append(f"project {short}")
            continue
        team = {u["login"] for u in c.get(f"/api/admin/projects/{projs[short]}/team/users", "id,login")}
        missing += [f"team {short} {m}" for g in spec["team"] for m in cfg["groups"][g]["members"] if m in users and m not in team]
    have = load_assignments(c)
    for a in cfg["assignments"]:
        for scope in ([None] if a.get("global") else list(a["projects"])):
            if (a["role"], a["group"], scope) not in have:
                missing.append(f"assign {a['role']} -> {a['group']} @ {scope or 'global'}")
    for m in missing:
        rows.add(f"verify {m}", "present after the run", "absent", "refuse: write did not persist; check in the UI")
    if not missing:
        rows.add("verify read-back", "all memberships, teams, assignments", "present", "ok")


def epic_lanes(board):
    sw = board.get("swimlaneSettings") or {}
    return bool(sw.get("enabled")) and (sw.get("field") or {}).get("name") == "Type" and "Epic" in [v["name"] for v in sw.get("values", [])]


def step_boards(c, cfg, projs, rows):
    boards = c.get("/api/agiles", "id,name,projects(id,shortName),swimlaneSettings(enabled,field(name),values(name))")
    # The swimlane field is a CustomFilterField referenced by id, and its id is
    # the custom field's id (measured 2026-11-18: {"name": "Type"} -> 400
    # "Property Entity.id is required"; {"id": <Type field id>} -> 200).
    type_id = next((f["id"] for f in c.get("/api/admin/customFieldSettings/customFields", "id,name") if f.get("name") == "Type"), None)
    for short, spec in cfg["projects"].items():
        if not spec.get("epics_board"):
            continue
        name = f"{short} Epics"
        label = f"board {name}"
        # Any board on the project with Type: Epic swimlanes counts (LUMO's kanban
        # template board has them, measured 2026-11-19), so none is duplicated.
        other = next((b for b in boards if b.get("name") != name and epic_lanes(b)
                      and short in [p.get("shortName") for p in b.get("projects") or []]), None)
        if other is not None:
            rows.add(label, "Epic swimlanes", f"on {other.get('name')}", "ok")
            continue
        have = next((b for b in boards if b.get("name") == name), None)
        if have is not None:
            good = epic_lanes(have)
            rows.add(label, "Epic swimlanes", "ok" if good else "swimlanes not on Type: Epic", "ok" if good else "UI checklist")
            continue
        if type_id is None:
            rows.add(label, "Epic swimlanes", "no Type custom field", "UI checklist")
            continue
        body = {
            "name": name,
            "projects": [{"id": projs[short]}],
            "swimlaneSettings": {"$type": "AttributeBasedSwimlaneSettings", "enabled": True,
                                 "field": {"id": type_id, "$type": "CustomFilterField"}, "values": [{"name": "Epic"}]},
        }
        try:
            c.write("/api/agiles", body, template="kanban")
            rows.add(label, "Epic swimlanes", "absent", "create")
        except ApiError as e:
            rows.add(label, "Epic swimlanes", f"POST refused (HTTP {e.status})", "UI checklist")


def get_token():
    tok = os.environ.get("YOUTRACK_ADMIN_TOKEN")
    if tok is None:
        if not sys.stdin.isatty():
            raise Abort("no token: set YOUTRACK_ADMIN_TOKEN for this one command, or run on a terminal for a hidden prompt")
        tok = getpass.getpass("YouTrack admin token: ")
    tok = tok.strip()
    if not tok or tok == "CHANGEME":
        raise Abort("token is empty or CHANGEME; mint a session token and pass it for this one command")
    return tok


def run(args):
    tok = get_token()
    host = urllib.parse.urlparse(args.base_url).hostname
    if not args.base_url.startswith("https://") and host not in LOOPBACK:
        raise Abort("refusing to send the token over plain http to a non-loopback host")
    data = yaml.safe_load(pathlib.Path(args.vars).read_text()) or {}
    cfg = data.get("youtrack_bootstrap")
    if not isinstance(cfg, dict):
        raise Abort(f"no youtrack_bootstrap block in {args.vars}")
    c, rows = Client(args.base_url, tok, args.dry_run), Table(args.dry_run)
    managed = set(cfg.get("users", {}))
    me = step_admin(c, rows)
    step_backup(c, cfg["backup"], rows)
    groups, users = step_groups(c, cfg, managed, rows)
    roles = step_roles(c, cfg, rows)
    step_users(c, cfg, groups, users, rows)
    projs = step_projects(c, cfg, me, groups, users, rows)
    step_assignments(c, cfg, roles, groups, projs, rows)
    step_boards(c, cfg, projs, rows)
    step_verify(c, cfg, rows)
    rows.add("effective permissions (agent, per project)", "Agent allow-list", "REST cannot show them", "UI checklist: verify in UI")
    rows.render()
    return 2 if rows.drift() else 0


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--base-url", default=DEFAULT_BASE)
    ap.add_argument("--vars", default=str(DEFAULT_VARS))
    ap.add_argument("--dry-run", action="store_true", help="GET only; print the plan")
    try:
        return run(ap.parse_args(argv))
    except Abort as e:
        print(f"error: {e}", file=sys.stderr)
        return 1
    except ApiError as e:
        print(f"error: {e}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
