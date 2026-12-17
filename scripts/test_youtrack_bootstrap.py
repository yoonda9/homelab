"""Fake-server tests for scripts/youtrack_bootstrap.py (youtrack-server Step 5, design 4.6).

An in-process http.server plays YouTrack, keeps state, and records every call.
The script runs as a subprocess against it (--base-url http://127.0.0.1:<port>),
so token handling, exit codes and stdout/stderr are the real ones.

Mutation proofs copy the script to a temp dir, apply one textual edit (asserting
the edit matched, so a vacuous mutant cannot score as a kill) and require a FAIL.
"""

import itertools
import json
import os
import pathlib
import subprocess
import sys
import tempfile
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import parse_qs, urlparse

REPO_ROOT = pathlib.Path(__file__).resolve().parent.parent
SCRIPT = REPO_ROOT / "scripts" / "youtrack_bootstrap.py"
VARS = REPO_ROOT / "ansible" / "group_vars" / "youtrack" / "vars.yml"
TOKEN = "perm:test-session-token-not-real"

# Display name -> key, copied from a live 2026.2.19840 GET /api/permissions
# (2026-11-18). Keys differ from names on the real server, so a script that
# confuses the two must fail here, not only in production.
CATALOGUE = {
    "Read Issue": "JetBrains.YouTrack.READ_ISSUE",
    "Create Issue": "JetBrains.YouTrack.CREATE_ISSUE",
    "Update Issue": "JetBrains.YouTrack.UPDATE_ISSUE",
    "Delete Issue": "JetBrains.YouTrack.DELETE_ISSUE",
    "Delete Attachment": "JetBrains.YouTrack.DELETE_ATTACHMENT_ISSUE",
    "Delete Issue Comment": "JetBrains.YouTrack.DELETE_COMMENT",
    "Create Issue Comment": "JetBrains.YouTrack.CREATE_COMMENT",
    "Apply Commands Silently": "JetBrains.YouTrack.APPLY_COMMANDS_SILENTLY",
    "Update Article": "JetBrains.YouTrack.UPDATE_ARTICLE",
    "Read User Basic": "jetbrains.jetpass.user-read-basic",
    "Read Project Basic": "jetbrains.jetpass.project-read-basic",
    "Read Article": "JetBrains.YouTrack.READ_ARTICLE",
}
NAME_OF = {k: n for n, k in CATALOGUE.items()}
# Live impliedPermissions (2026-11-18); the server adds these on every role write.
IMPLIES = {
    CATALOGUE["Read Issue"]: [CATALOGUE["Read Project Basic"]],
    CATALOGUE["Update Article"]: [CATALOGUE["Read Article"], CATALOGUE["Read Project Basic"]],
}
# Deliberately NOT closed under IMPLIES (no Read Article), so the Agent role's
# Update Article pulls Read Article in on write and the script must expect it.
CONTRIBUTOR_PERMS = [
    "Read Issue", "Read Project Basic", "Create Issue", "Update Issue", "Delete Issue",
    "Delete Attachment", "Delete Issue Comment", "Create Issue Comment",
]
OPERATOR = "yoonda"  # the operator's login (DEC-008); vars.yml humans: [yoonda]


def implied_closure(keys):
    out, todo = set(keys), list(keys)
    while todo:
        for k in IMPLIES.get(todo.pop(), []):
            if k not in out:
                out.add(k)
                todo.append(k)
    return out


def perm_obj(key):
    # The live shape of one entry in a role's permissions (measured 2026-11-18).
    return {"name": NAME_OF[key], "key": key, "id": key, "$type": "Permission"}


class Fake:
    def __init__(self, *, admin=True, humans=(OPERATOR,), agile_post_status=200, drop_role_perms=False, drop_writes=(),
                 hub="ok", ringless_create=False, orphans=(), boards=()):
        self.ids = itertools.count(1)
        self.calls = []
        self.admin = admin
        # Hub's view of the token on GET /hub/api/rest/users/me (measured 2026-11-19):
        # "ok" = the caller; "401" = Hub refuses the token; "guest" = Hub answers
        # 200 as guest, which it does for a call it cannot attribute.
        self.hub = hub
        # Live 2026-11-19: POST /api/users answered 200 while YouTrack's own
        # forward to Hub got 401, leaving a user with ringId null (agent 2-2).
        self.ringless_create = ringless_create
        self.ring = {}      # user id -> Hub id (None: the user exists only in YouTrack)
        self.agile_post_status = agile_post_status
        self.drop_role_perms = drop_role_perms  # a role POST that answers 200 but keeps no permissions
        self.drop_writes = set(drop_writes)     # "members" / "team" / "assign": answer 200, keep nothing
        self.backup = {"isOn": False, "cronExpression": "", "filesToKeep": 0, "archiveFormat": "ZIP"}
        self.users = {}
        self.groups = {}
        self.roles = {}
        self.projects = {}
        self.team = {}      # project id -> set of user ids
        self.assigned = []  # {id, role, subject, project}
        self.agiles = []
        self.created_users = []
        self.add_user("root")
        for h in humans:
            self.add_user(h)
        for o in orphans:
            self.add_user(o, ring=False)
        self.add_role("Contributor", [CATALOGUE[n] for n in CONTRIBUTOR_PERMS])
        for b in boards:  # pre-existing boards: (name, project shortName, swimlane values on Type)
            pid = self.projects.setdefault(b[1], {"id": self.nid("p"), "name": b[1]})["id"]
            self.agiles.append({"id": self.nid("ag"), "name": b[0], "projects": [{"id": pid}],
                                "swimlaneSettings": {"enabled": True, "field": {"name": "Type"},
                                                     "values": [{"name": v} for v in b[2]]}})

    def nid(self, prefix):
        return f"{prefix}-{next(self.ids)}"

    def add_user(self, login, ring=True):
        uid = self.nid("u")
        self.users[uid] = login
        self.ring[uid] = f"hub-{uid}" if ring else None
        return uid

    def add_role(self, name, perms):
        rid = self.nid("r")
        self.roles[rid] = {"id": rid, "name": name, "perms": list(perms)}
        return rid

    def uid(self, login):
        return next((i for i, lg in self.users.items() if lg == login), None)

    def posts(self):
        return [c for c in self.calls if c[0] == "POST"]

    # -- request handling ---------------------------------------------------
    def handle(self, method, path, query, body):
        self.calls.append((method, path, body))
        if method == "GET":
            return self.get(path, query)
        return self.post(path, query, body)

    def get(self, path, query):
        if path == "/api/users/me":
            return 200, {"id": self.uid("root"), "login": "root", "ringId": self.ring[self.uid("root")]}
        if path == "/hub/api/rest/users/me":
            if self.hub == "401":
                return 401, {"error": "invalid_token"}
            if self.hub == "guest":
                return 200, {"id": "hub-guest", "login": "guest"}
            return 200, {"id": self.ring[self.uid("root")], "login": "root"}
        if path == "/api/admin/databaseBackup/settings":
            return (200, dict(self.backup)) if self.admin else (403, {"error": "forbidden"})
        if path == "/api/users":
            return 200, [{"id": i, "login": lg, "ringId": self.ring[i]} for i, lg in self.users.items()]
        if path.startswith("/api/users/") and path.count("/") == 3:
            uid = path.split("/")[3]
            return (200, {"id": uid, "login": self.users[uid], "ringId": self.ring[uid]}) if uid in self.users else (404, {"error": path})
        if path == "/api/groups":
            return 200, [{"id": g["id"], "name": n, "users": [{"id": u, "login": self.users[u]} for u in g["users"]]}
                         for n, g in self.groups.items()]
        if path == "/api/permissions":
            return 200, [{**perm_obj(k), "impliedPermissions": [{"key": i} for i in IMPLIES.get(k, [])]} for k in CATALOGUE.values()]
        if path == "/api/roles":
            return 200, [{"id": r["id"], "name": r["name"], "permissions": [perm_obj(k) for k in r["perms"]]}
                         for r in self.roles.values()]
        if path.startswith("/api/roles/"):
            r = self.roles.get(path.split("/")[3])
            return (200, {"id": r["id"], "name": r["name"], "permissions": [perm_obj(k) for k in r["perms"]]}) if r else (404, {"error": path})
        if path == "/api/admin/projects":
            return 200, [{"id": p["id"], "shortName": s, "name": p["name"]} for s, p in self.projects.items()]
        if path.startswith("/api/admin/projects/") and path.endswith("/team/users"):
            pid = path.split("/")[4]
            return 200, [{"id": u, "login": self.users[u]} for u in self.team.get(pid, set())]
        if path == "/api/assignedRoles":
            # Live shape (2026-11-18): holder + scope{$type, project}; no subject/project.
            gname = {g["id"]: n for n, g in self.groups.items()}
            rname = {r["id"]: r["name"] for r in self.roles.values()}
            pshort = {p["id"]: s for s, p in self.projects.items()}
            return 200, [{
                "id": a["id"],
                "role": {"id": a["role"], "name": rname[a["role"]]},
                "holder": {"id": a["holder"], "name": gname[a["holder"]], "$type": "UserGroup"},
                "scope": ({"$type": "ProjectScope", "project": {"id": a["project"], "shortName": pshort[a["project"]]}}
                          if a["project"] else {"$type": "GlobalScope"}),
            } for a in self.assigned]
        if path == "/api/admin/customFieldSettings/customFields":
            return 200, [{"id": "cf-1", "name": "Priority"}, {"id": "cf-2", "name": "Type"}]
        if path == "/api/agiles":
            pshort = {p["id"]: s for s, p in self.projects.items()}
            return 200, [{**a, "projects": [{"id": p["id"], "shortName": pshort[p["id"]]} for p in a["projects"]]}
                         for a in self.agiles]
        return 404, {"error": path}

    def post(self, path, query, body):
        if path == "/api/admin/databaseBackup/settings":
            self.backup = {k: body[k] for k in ("isOn", "cronExpression", "filesToKeep", "archiveFormat")}
            return 200, dict(self.backup)
        if path == "/api/groups":
            gid = self.nid("g")
            self.groups[body["name"]] = {"id": gid, "users": set()}
            return 200, {"id": gid, "$type": "NestedGroup"}
        if path.startswith("/api/groups/") and "/ownUsers/" in path:
            return 404, {"error": "not a member yet"}  # live: the item path 404s for a new member
        if path.startswith("/api/groups/") and path.endswith("/ownUsers"):
            # Live (2026-11-18): add a member by POSTing {"id"} to the collection.
            gid = path.split("/")[3]
            for g in self.groups.values():
                if g["id"] == gid and "members" not in self.drop_writes:
                    g["users"].add(body["id"])
            return 200, {"id": body["id"]}
        if path == "/api/users":
            self.created_users.append(body["login"])
            return 200, {"id": self.add_user(body["login"], ring=not self.ringless_create)}
        if path == "/api/roles" or path.startswith("/api/roles/"):
            # Permissions are referenced by id (= key). The live write shape is
            # unverified; the script's read-back is what catches a wrong one.
            if any("id" not in p for p in body["permissions"]):
                return 400, {"error": "unable to locate an Entity-type entity unless its ID is also provided"}
            keys = [p["id"] for p in body["permissions"]]
            if any(k not in NAME_OF for k in keys):
                return 400, {"error": f"unknown permission {keys}"}
            if path != "/api/roles" and any(p.get("$type") != "Permission" for p in body["permissions"]):
                keys = []  # live: an update without $type answers 200 and wipes the role
            keys = [] if self.drop_role_perms else sorted(implied_closure(keys))
            if path == "/api/roles":
                return 200, {"id": self.add_role(body["name"], keys)}
            self.roles[path.split("/")[3]]["perms"] = keys
            return 200, {}
        if path == "/api/admin/projects":
            pid = self.nid("p")
            self.projects[body["shortName"]] = {"id": pid, "name": body["name"]}
            return 200, {"id": pid}
        if path.startswith("/api/admin/projects/") and path.endswith("/team/ownUsers"):
            # team/users is GET-only live; members are added through ownUsers.
            if "team" not in self.drop_writes:
                self.team.setdefault(path.split("/")[4], set()).add(body["id"])
            return 200, {}
        if path == "/api/assignedRoles":
            scope = body.get("scope") or {}
            if "holder" not in body or scope.get("$type") not in ("GlobalScope", "ProjectScope"):
                return 400, {"error": "assignment needs holder and scope"}
            a = {"id": self.nid("a"), "role": body["role"]["id"], "holder": body["holder"]["id"],
                 "project": (scope.get("project") or {}).get("id") if scope["$type"] == "ProjectScope" else None}
            if "assign" not in self.drop_writes:
                self.assigned.append(a)
            return 200, {"id": a["id"]}
        if path == "/api/agiles":
            if self.agile_post_status != 200:
                return self.agile_post_status, {"error": "refused"}
            sw = body.get("swimlaneSettings") or {}
            if (sw.get("field") or {}).get("id") != "cf-2":
                # live: a field given by name (no id) -> 400 Property Entity.id is required
                return 400, {"error": "Entity.id-is-required"}
            self.agiles.append({"id": self.nid("ag"), "name": body["name"], "projects": body["projects"],
                                "swimlaneSettings": {"enabled": sw.get("enabled"), "field": {"name": "Type"},
                                                     "values": [{"name": v["name"]} for v in sw.get("values", [])]}})
            return 200, {"id": self.agiles[-1]["id"]}
        return 404, {"error": path}


def serve(fake):
    class H(BaseHTTPRequestHandler):
        def _do(self, method):
            u = urlparse(self.path)
            n = int(self.headers.get("Content-Length") or 0)
            body = json.loads(self.rfile.read(n)) if n else None
            if self.headers.get("Authorization") != f"Bearer {TOKEN}":
                code, out = 401, {"error": "auth"}
            else:
                code, out = fake.handle(method, u.path, parse_qs(u.query), body)
            data = json.dumps(out).encode()
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self):
            self._do("GET")

        def do_POST(self):
            self._do("POST")

        def do_DELETE(self):
            self._do("DELETE")

        do_PUT = do_PATCH = do_DELETE

        def log_message(self, *a):
            pass

    srv = HTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv


def run(fake, *args, token=TOKEN, script=SCRIPT, vars_path=VARS):
    srv = serve(fake)
    try:
        env = {k: v for k, v in os.environ.items() if k != "YOUTRACK_ADMIN_TOKEN"}
        if token is not None:
            env["YOUTRACK_ADMIN_TOKEN"] = token
        p = subprocess.run(
            [sys.executable, "-I", str(script), "--base-url", f"http://127.0.0.1:{srv.server_port}", "--vars", str(vars_path), *args],
            capture_output=True, text=True, env=env, stdin=subprocess.DEVNULL, timeout=60, check=False,
        )
    finally:
        srv.shutdown()
    return p


def _report(ok, msg):
    print(f"{'OK' if ok else 'FAIL'}: {msg}")
    return ok


def test_first_run_posts_expected() -> bool:
    f = Fake()
    p = run(f)
    paths = [c[1] for c in f.posts()]
    ok = (
        p.returncode == 0
        and f.backup == {"isOn": True, "cronExpression": "0 0 2 * * ?", "filesToKeep": 7, "archiveFormat": "TAR_GZ"}
        and set(f.groups) == {"humans", "agents"}
        and f.created_users == ["agent"]
        and {r["name"] for r in f.roles.values()} == {"Contributor", "Agent", "Agent Directory"}
        and set(f.projects) == {"LUMO"}
        and len(f.agiles) == 1
        and len(f.assigned) == 2
        and paths.count("/api/admin/projects") == 1
    )
    agent = next((r for r in f.roles.values() if r["name"] == "Agent"), {"perms": []})
    k = CATALOGUE
    ok = (ok and k["Delete Issue"] not in agent["perms"] and k["Delete Attachment"] not in agent["perms"]
          and k["Delete Issue Comment"] not in agent["perms"] and k["Update Article"] in agent["perms"]
          and k["Create Issue"] in agent["perms"] and k["Read Article"] in agent["perms"]
          and "verify read-back" in p.stdout)
    return _report(ok, f"first run converges with the expected writes (rc={p.returncode}, {len(f.posts())} POSTs) {p.stderr[-200:]}")


def test_second_run_zero_posts() -> bool:
    f = Fake()
    run(f)
    n = len(f.calls)
    p = run(f)
    second = f.calls[n:]
    return _report(p.returncode == 0 and not [c for c in second if c[0] != "GET"] and any(second),
                   f"second run issues 0 writes (rc={p.returncode}, writes={[c[:2] for c in second if c[0] != 'GET']})")


def test_no_delete_anywhere() -> bool:
    f = Fake()
    run(f)
    run(f)
    run(Fake(humans=()))
    src = SCRIPT.read_text() if SCRIPT.is_file() else ""
    methods = {c[0] for c in f.calls}
    return _report(methods <= {"GET", "POST"} and '"DELETE"' not in src and "'DELETE'" not in src, f"only GET/POST sent, no quoted DELETE method in source (saw {methods})")


def test_missing_human_exit2_no_create() -> bool:
    f = Fake(humans=())
    p = run(f)
    ok = p.returncode == 2 and OPERATOR in p.stdout and f.created_users == ["agent"]
    return _report(ok, f"missing human -> exit 2, named in table, never created (rc={p.returncode}, created={f.created_users})")


def test_agents_never_in_team() -> bool:
    f = Fake()
    run(f)
    agent_uid = f.uid("agent")
    in_team = [pid for pid, us in f.team.items() if agent_uid in us]
    team_posts = [c for c in f.posts() if c[1].endswith("/team/ownUsers")]
    ok = agent_uid and not in_team and team_posts and all(c[2]["id"] == f.uid(OPERATOR) for c in team_posts)
    return _report(bool(ok), f"agent in no project team; team POSTs only add humans (teams={f.team})")


def test_agent_membership_and_assignments() -> bool:
    f = Fake()
    run(f)
    agents = f.groups["agents"]["users"]
    humans = f.groups["humans"]["users"]
    ok = agents == {f.uid("agent")} and humans == {f.uid(OPERATOR)}
    return _report(ok, "agents holds agent, humans holds the operator")


def test_password_never_printed() -> bool:
    f = Fake()
    captured = {}
    orig = f.post

    def spy(path, query, body):
        if path == "/api/users":
            captured["pw"] = body.get("password")
        return orig(path, query, body)

    f.post = spy
    p = run(f)
    pw = captured.get("pw")
    ok = bool(pw) and len(pw) >= 16 and pw not in p.stdout and pw not in p.stderr and TOKEN not in p.stdout + p.stderr
    return _report(ok, "a random password was sent and appears on neither stdout nor stderr; token not echoed")


def test_bad_token_refused_before_request() -> bool:
    ok = True
    for tok in ("", "   ", "CHANGEME", None):
        f = Fake()
        p = run(f, token=tok)
        ok = ok and p.returncode == 1 and not f.calls and "token" in (p.stderr + p.stdout).lower()
    return _report(ok, "empty/blank/CHANGEME/absent token -> clean error, zero requests")


def test_dry_run_no_writes() -> bool:
    f = Fake()
    p = run(f, "--dry-run")
    ok = p.returncode == 0 and f.calls and all(c[0] == "GET" for c in f.calls) and "LUMO" in p.stdout and "create" in p.stdout
    return _report(bool(ok), f"--dry-run lists the plan and sends only GETs (rc={p.returncode})")


def test_non_admin_aborts() -> bool:
    f = Fake(admin=False)
    p = run(f)
    return _report(p.returncode == 1 and not f.posts(), f"non-admin token aborts with no writes (rc={p.returncode})")


def test_agile_refusal_is_a_checklist_item() -> bool:
    f = Fake(agile_post_status=400)
    p = run(f)
    return _report(p.returncode == 0 and "UI checklist" in p.stdout, f"refused board POST -> UI checklist row, not a failure (rc={p.returncode})")


def test_assert_absent_drift() -> bool:
    f = Fake()
    silent = CATALOGUE["Apply Commands Silently"]
    f.roles[next(iter(f.roles))]["perms"].append(silent)
    p = run(f)
    agent = [r for r in f.roles.values() if r["name"] == "Agent"]
    ok = p.returncode == 2 and "Apply Commands Silently" in p.stdout and not any(silent in r["perms"] for r in agent)
    return _report(ok, f"base role carrying an asserted-absent permission -> exit 2, not granted (rc={p.returncode})")


def _vars_with(old: str, new: str):
    src = VARS.read_text()
    if old not in src:
        return None
    d = pathlib.Path(tempfile.mkdtemp(prefix="ytboot-vars-"))
    v = d / "vars.yml"
    v.write_text(src.replace(old, new, 1))
    return v


def test_unknown_permission_name_refused() -> bool:
    v = _vars_with("add: [Update Article]", "add: [Update Article, No Such Permission]")
    if v is None:
        return _report(False, "vars anchor `add: [Update Article]` not found")
    f = Fake()
    p = run(f, vars_path=v)
    agent = [r for r in f.roles.values() if r["name"] == "Agent"]
    ok = p.returncode == 2 and "No Such Permission" in p.stdout and not agent
    return _report(ok, f"a permission name the server does not list -> exit 2, role not written (rc={p.returncode})")


def test_role_readback_mismatch_refused() -> bool:
    f = Fake(drop_role_perms=True)
    p = run(f)
    ok = p.returncode == 2 and "did not persist" in p.stdout
    return _report(ok, f"a role write that keeps no permissions is read back and refused (rc={p.returncode})")


def _mutant(old: str, new: str):
    src = SCRIPT.read_text() if SCRIPT.is_file() else ""
    if src.count(old) < 1:
        return None
    d = pathlib.Path(tempfile.mkdtemp(prefix="ytboot-mut-"))
    m = d / "youtrack_bootstrap.py"
    m.write_text(src.replace(old, new))
    return m


def test_mutant_unconditional_post_reds_second_run() -> bool:
    m = _mutant("if cur != want:", "if True:")
    if m is None:
        return _report(False, "mutant anchor `if cur != want:` not found in script")
    f = Fake()
    run(f, script=m)
    n = len(f.calls)
    run(f, script=m)
    writes = [c for c in f.calls[n:] if c[0] == "POST"]
    return _report(bool(writes), f"unconditional-POST mutant is caught: second run wrote {len(writes)}")


def test_mutant_agents_in_team_reds() -> bool:
    m = _mutant('team_groups = list(spec["team"])', 'team_groups = list(spec["team"]) + ["agents"]')
    if m is None:
        return _report(False, "mutant anchor for team_groups not found in script")
    f = Fake()
    run(f, script=m)
    a = f.uid("agent")
    return _report(any(a in us for us in f.team.values()), "agents-in-team mutant puts the agent in a team (guard test would red)")


def _agent_expected():
    want = [CATALOGUE[n] for n in CONTRIBUTOR_PERMS if n not in ("Delete Issue", "Delete Attachment", "Delete Issue Comment")]
    return implied_closure(want + [CATALOGUE["Update Article"]])


def _drifted_fake():
    f = Fake()
    f.add_role("Agent", sorted(_agent_expected() | {CATALOGUE["Delete Issue"]}))
    return f


def test_role_update_repairs_drift() -> bool:
    f = _drifted_fake()
    p = run(f)
    agent = next(r for r in f.roles.values() if r["name"] == "Agent")
    ok = p.returncode == 0 and set(agent["perms"]) == _agent_expected() and "update" in p.stdout
    return _report(ok, f"an existing Agent role carrying Delete Issue is updated back to the expected set (rc={p.returncode})")


def test_unpersisted_writes_refused() -> bool:
    ok, seen = True, {}
    for kind in ("members", "team", "assign"):
        p = run(Fake(drop_writes={kind}))
        seen[kind] = p.returncode
        ok = ok and p.returncode == 2 and "did not persist" in p.stdout
    return _report(ok, f"a membership/team/assignment write that answers 200 but does not persist -> exit 2 (rc={seen})")


def test_mutant_no_type_on_update_reds() -> bool:
    m = _mutant('[{"id": k, "$type": "Permission"} for k in keys]', '[{"id": k} for k in keys]')
    if m is None:
        return _report(False, "mutant anchor for perm_body $type not found in script")
    f = _drifted_fake()
    p = run(f, script=m)
    agent = next(r for r in f.roles.values() if r["name"] == "Agent")
    return _report(p.returncode == 2 and not agent["perms"], f"no-$type mutant wipes the role on update and the read-back refuses it (rc={p.returncode})")


def test_mutant_no_closure_reds() -> bool:
    m = _mutant("expect = closure(want, implied)", "expect = set(want)")
    if m is None:
        return _report(False, "mutant anchor for the implied-permission closure not found in script")
    p = run(Fake(), script=m)
    return _report(p.returncode == 2, f"comparing against the bare list instead of the closure reds on read-back (rc={p.returncode})")


def test_mutant_remove_by_name_reds() -> bool:
    # The live bug class: comparing config display names with API keys never
    # matches, so `remove` silently keeps Delete Issue on the Agent role.
    m = _mutant('remove = {cat[n] for n in spec.get("remove", [])}', 'remove = set(spec.get("remove", []))')
    if m is None:
        return _report(False, "mutant anchor for the remove-list translation not found in script")
    f = Fake()
    p = run(f, script=m)
    agent = next((r for r in f.roles.values() if r["name"] == "Agent"), {"perms": []})
    # Killed twice over: the remove-still-present check refuses (exit 2), and had
    # it not, test_first_run_posts_expected's no-Delete assertions would red.
    ok = p.returncode == 2 and CATALOGUE["Delete Issue"] not in agent["perms"] and "Delete Issue" in p.stdout
    return _report(ok, f"names-as-keys mutant never ships Delete Issue on Agent: the run refuses (rc={p.returncode})")


def test_token_without_hub_scope_aborts() -> bool:
    # Hub refuses the token outright (401), or answers as guest (200): either way
    # YouTrack's forward of a user create would fail, so stop before any write.
    ok, seen = True, {}
    for mode in ("401", "guest"):
        f = Fake(hub=mode)
        p = run(f)
        seen[mode] = (p.returncode, len(f.posts()))
        ok = ok and p.returncode == 1 and not f.posts() and "YouTrack Administration" in p.stderr
    return _report(ok, f"a token Hub does not attribute to the caller aborts before any write, naming the scope (rc, posts={seen})")


def test_existing_user_without_hub_identity_refused() -> bool:
    ok, seen = True, {}
    for args in ((), ("--dry-run",)):
        f = Fake(orphans=("agent",))
        p = run(f, *args)
        seen[args] = p.returncode
        ok = ok and p.returncode == 2 and "Hub identity" in p.stdout and not f.created_users
    return _report(ok, f"a managed user with ringId null is a refuse row, in a dry run too, and is not re-created (rc={seen})")


def test_created_user_without_hub_identity_refused() -> bool:
    f = Fake(ringless_create=True)
    p = run(f)
    reads = [c for c in f.calls if c[0] == "GET" and c[1] == f"/api/users/{f.uid('agent')}"]
    ok = p.returncode == 2 and f.created_users == ["agent"] and "Hub identity" in p.stdout and reads
    return _report(bool(ok), f"a create that answers 200 but leaves ringId null is read back and refused (rc={p.returncode})")


def test_existing_epic_board_on_project_reused() -> bool:
    f = Fake(boards=(("Lumologic Kanban Board", "LUMO", ("Epic",)),))
    p = run(f)
    board_posts = [c for c in f.posts() if c[1] == "/api/agiles"]
    ok = p.returncode == 0 and not board_posts and len(f.agiles) == 1
    return _report(ok, f"a differently named board on the project with Type: Epic swimlanes satisfies epics_board (rc={p.returncode}, board POSTs={len(board_posts)})")


def test_existing_non_epic_board_not_reused() -> bool:
    f = Fake(boards=(("Lumologic Kanban Board", "LUMO", ("Bug",)),))
    p = run(f)
    ok = p.returncode == 0 and [c for c in f.posts() if c[1] == "/api/agiles"] and len(f.agiles) == 2
    return _report(bool(ok), f"a board on the project without Epic swimlanes does not count; the Epics board is created (rc={p.returncode})")


def test_mutant_no_hub_check_reds() -> bool:
    m = _mutant('hub = c.get("/hub/api/rest/users/me", "id,login")', 'hub = dict(me)')
    if m is None:
        return _report(False, "mutant anchor for the Hub identity check not found in script")
    f = Fake(hub="401")
    p = run(f, script=m)
    return _report(p.returncode != 1 or bool(f.posts()), f"skipping the Hub check lets a Hub-less token write (rc={p.returncode}, posts={len(f.posts())})")


def test_mutant_no_ring_check_reds() -> bool:
    m = _mutant('ring = {u["login"]: u.get("ringId") for u in c.get("/api/users", "id,login,ringId")}',
                'ring = {u["login"]: "x" for u in c.get("/api/users", "id,login,ringId")}')
    if m is None:
        return _report(False, "mutant anchor for the ringId map not found in script")
    p = run(Fake(orphans=("agent",)), script=m)
    return _report(p.returncode == 0, f"without the ringId check an orphan user passes as ok (rc={p.returncode})")


def test_default_base_equals_role_base_url() -> bool:
    """The script's DEFAULT_BASE is the role's youtrack_base_url (DEC-019 moved both
    to track.yoonnation.com); a bare run must not talk to the old, redirect-only name."""
    import re
    script = re.search(r'(?m)^DEFAULT_BASE = "([^"]+)"\s*$', SCRIPT.read_text())
    role = re.search(
        r"(?m)^youtrack_base_url:\s*(\S+)\s*$",
        (REPO_ROOT / "ansible" / "roles" / "youtrack" / "defaults" / "main.yml").read_text(),
    )
    got, want = script and script.group(1), role and role.group(1)
    return _report(bool(got) and got == want, f"DEFAULT_BASE equals youtrack_base_url (script={got}, role={want})")

def main() -> int:
    tests = [v for k, v in sorted(globals().items()) if k.startswith("test_") and callable(v)]
    results = [t() for t in tests]
    return 0 if all(results) else 1


if __name__ == "__main__":
    sys.exit(main())
