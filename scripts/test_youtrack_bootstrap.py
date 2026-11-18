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

CONTRIBUTOR_PERMS = [
    "Read Issue", "Create Issue", "Update Issue", "Delete Issue",
    "Delete Attachment", "Delete Issue Comment", "Create Comment",
]


class Fake:
    def __init__(self, *, admin=True, humans=("david",), agile_post_status=200):
        self.ids = itertools.count(1)
        self.calls = []
        self.admin = admin
        self.agile_post_status = agile_post_status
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
        self.add_role("Contributor", CONTRIBUTOR_PERMS)

    def nid(self, prefix):
        return f"{prefix}-{next(self.ids)}"

    def add_user(self, login):
        uid = self.nid("u")
        self.users[uid] = login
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
            return 200, {"id": self.uid("root"), "login": "root"}
        if path == "/api/admin/databaseBackup/settings":
            return (200, dict(self.backup)) if self.admin else (403, {"error": "forbidden"})
        if path == "/api/users":
            return 200, [{"id": i, "login": lg} for i, lg in self.users.items()]
        if path == "/api/groups":
            return 200, [{"id": g["id"], "name": n, "users": [{"id": u, "login": self.users[u]} for u in g["users"]]}
                         for n, g in self.groups.items()]
        if path == "/api/roles":
            return 200, [{"id": r["id"], "name": r["name"], "permissions": [{"permission": {"key": k}} for k in r["perms"]]}
                         for r in self.roles.values()]
        if path == "/api/admin/projects":
            return 200, [{"id": p["id"], "shortName": s, "name": p["name"]} for s, p in self.projects.items()]
        if path.startswith("/api/admin/projects/") and path.endswith("/team/users"):
            pid = path.split("/")[4]
            return 200, [{"id": u, "login": self.users[u]} for u in self.team.get(pid, set())]
        if path == "/api/assignedRoles":
            gname = {g["id"]: n for n, g in self.groups.items()}
            rname = {r["id"]: r["name"] for r in self.roles.values()}
            pshort = {p["id"]: s for s, p in self.projects.items()}
            return 200, [{
                "id": a["id"],
                "role": {"id": a["role"]["id"], "name": rname[a["role"]["id"]]},
                "subject": {"id": a["subject"]["id"], "name": gname[a["subject"]["id"]]},
                "project": {"id": a["project"]["id"], "shortName": pshort[a["project"]["id"]]} if a["project"] else None,
            } for a in self.assigned]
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
            return 200, {"id": gid}
        if path.startswith("/api/groups/") and path.endswith("/users"):
            gid = path.split("/")[3]
            for g in self.groups.values():
                if g["id"] == gid:
                    g["users"].add(body["id"])
            return 200, {}
        if path == "/api/users":
            self.created_users.append(body["login"])
            return 200, {"id": self.add_user(body["login"])}
        if path == "/api/roles":
            return 200, {"id": self.add_role(body["name"], [p["permission"]["key"] for p in body["permissions"]])}
        if path.startswith("/api/roles/"):
            rid = path.split("/")[3]
            self.roles[rid]["perms"] = [p["permission"]["key"] for p in body["permissions"]]
            return 200, {}
        if path == "/api/admin/projects":
            pid = self.nid("p")
            self.projects[body["shortName"]] = {"id": pid, "name": body["name"]}
            return 200, {"id": pid}
        if path.startswith("/api/admin/projects/") and path.endswith("/team/users"):
            self.team.setdefault(path.split("/")[4], set()).add(body["id"])
            return 200, {}
        if path == "/api/assignedRoles":
            a = {"id": self.nid("a"), "role": body["role"], "subject": body["subject"], "project": body.get("project")}
            self.assigned.append(a)
            return 200, {"id": a["id"]}
        if path == "/api/agiles":
            if self.agile_post_status != 200:
                return self.agile_post_status, {"error": "refused"}
            self.agiles.append({"id": self.nid("ag"), **body})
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


def run(fake, *args, token=TOKEN, script=SCRIPT):
    srv = serve(fake)
    try:
        env = {k: v for k, v in os.environ.items() if k != "YOUTRACK_ADMIN_TOKEN"}
        if token is not None:
            env["YOUTRACK_ADMIN_TOKEN"] = token
        p = subprocess.run(
            [sys.executable, "-I", str(script), "--base-url", f"http://127.0.0.1:{srv.server_port}", "--vars", str(VARS), *args],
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
        and set(f.projects) == {"HOMELAB", "LUMO"}
        and len(f.agiles) == 2
        and len(f.assigned) == 3
        and paths.count("/api/admin/projects") == 2
    )
    agent = next(r for r in f.roles.values() if r["name"] == "Agent")
    ok = ok and "Delete Issue" not in agent["perms"] and "Update Article" in agent["perms"] and "Create Issue" in agent["perms"]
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
    ok = p.returncode == 2 and "david" in p.stdout and f.created_users == ["agent"]
    return _report(ok, f"missing human -> exit 2, named in table, never created (rc={p.returncode}, created={f.created_users})")


def test_agents_never_in_team() -> bool:
    f = Fake()
    run(f)
    agent_uid = f.uid("agent")
    in_team = [pid for pid, us in f.team.items() if agent_uid in us]
    team_posts = [c for c in f.posts() if c[1].endswith("/team/users")]
    ok = agent_uid and not in_team and team_posts and all(c[2]["id"] == f.uid("david") for c in team_posts)
    return _report(bool(ok), f"agent in no project team; team POSTs only add humans (teams={f.team})")


def test_agent_membership_and_assignments() -> bool:
    f = Fake()
    run(f)
    agents = f.groups["agents"]["users"]
    humans = f.groups["humans"]["users"]
    ok = agents == {f.uid("agent")} and humans == {f.uid("david")}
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
    ok = p.returncode == 0 and f.calls and all(c[0] == "GET" for c in f.calls) and "HOMELAB" in p.stdout and "create" in p.stdout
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
    f.roles[next(iter(f.roles))]["perms"].append("Apply Commands Silently")
    p = run(f)
    agent = [r for r in f.roles.values() if r["name"] == "Agent"]
    ok = p.returncode == 2 and "Apply Commands Silently" in p.stdout and not any("Apply Commands Silently" in r["perms"] for r in agent)
    return _report(ok, f"base role carrying an asserted-absent permission -> exit 2, not granted (rc={p.returncode})")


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


def main() -> int:
    tests = [v for k, v in sorted(globals().items()) if k.startswith("test_") and callable(v)]
    results = [t() for t in tests]
    return 0 if all(results) else 1


if __name__ == "__main__":
    sys.exit(main())
