# Progress: YouTrack Server on VM 112

## Current Step
Step 1 — VM 112 infrastructure: code complete; ⛔ gate-apply-vm112 (`task-1794955204-fcc7`) is open for the operator. Not yet in Completed Steps.
Step 2 — `youtrack` role core: code wave cut 2026-11-17 (deploy-independent; its live demo waits on the Step 1 gate).

## Active Wave
- Step 1 gate row: `task-1794955204-fcc7` (operator-run).
- Step 2 code wave (materialized 2026-11-17 by the queue master from `.ralph/specs/youtrack-server/plan.md`): `role-defaults-meta` (`task-1794957743-0b6c`, ready) → `role-dirs-compose` (`task-1794957746-5b46`) and `site-play-adds-youtrack-role` (`task-1794957746-81c5`) and `role-upgrade-guard` (`task-1794957746-6f79`) → `role-configure` (`task-1794957751-5002`) → `role-run` (`task-1794957751-65e2`) → `cross-file-equalities` (`task-1794957751-73f3`). Gate row `gate-live-wizard-state` (`task-1794957751-824d`) is blocked by `role-run` and the Step 1 gate.
- Step 1 wave details: see `plan.md` Step 1 table and `ralph tools task list`.

## Verification Notes
(Builders append: task key → guard file, mutants tried and the FAIL line each produced, `just test` summary line, commit SHA.)

- code-assist:youtrack-server:step-01:vm-harden-role — guard scripts/test_vm_harden_shape.py (11 rows). Mutants:
  - drop `PasswordAuthentication no` -> `FAIL: tasks write 00-homelab-hardening.conf with the comment and all three directives`
  - remove the needrestart `when:` -> `FAIL: needrestart template (dest 50-vm-harden.conf) only when the list is non-empty and needrestart is installed`
  - dest renamed 50-gitlab-runner.conf -> same needrestart FAIL line
  - restored: PASS 11/11. `just test`: 59/60 steps OK incl. ansible-lint production; the one FAIL is scripts/test_plex_latency_runbook_shape.py (plex-latency.jsonl absent in this worktree, unrelated to this change).

## Completed Steps
(none)

## Step 1 wave — row status
- DONE: vm-harden-role (task-1794955091-74a3) — commit 7f1b16b, review.passed (guard 11/11, ansible-lint OK, runner role diff empty).
- DONE: tofu-vm-and-moved (task-1794955204-34d8) — commit 7444364, review.passed (youtrack tofu shape 5/5, runner guard 6/6, moved-block and vm_id mutants red, tofu validate ok). Nits: commit subject differs from spec; firewall marker is docstring-only.
- DONE: site-play-youtrack (task-1794955130-f0f5) — commit 3a95591, review.passed (guard 22/22; drop-vm_harden and hosts youtrack->all mutants red, tree restored). syntax-check/lint not runnable here (vault env unset).
- DONE: youtrack-firewall (task-1794955204-80c0) — commit bbc5534, review.passed (youtrack tofu guard 13/13, runner firewall 11/11, runner tofu 6/6, tofu validate ok; mutants red).
- DONE: gen-inventory (task-1794955204-9423) — commit-diff review.passed (9/9; fallback->.113 and user->vm mutants red; hosts.yml untouched).
- Remaining: justfile-play-youtrack, runbook-skeleton; ⛔ gate-apply-vm112 (last).

## Step 1 — tofu firewall + guard narrowing (task-1794955204-80c0)

Added tofu/youtrack_firewall.tf (youtrack_ipfilter / youtrack / youtrack; stage var). Extended test_youtrack_tofu_shape.py (13 claims). Runner guards scoped to gitlab_runner_firewall.tf, plus a claim that runner-gated resources live only there.
`just test`: 60/61 green; only red is the env-only test_plex_latency_runbook_shape (untracked jsonl absent in worktree). tofu validate OK.

Mutation proof (snapshots restored with /bin/cp -f), FAIL lines:
- out ACCEPT tcp 443 dest 192.168.1.111 -> youtrack: "FAIL: egress: both DNS ACCEPTs precede the DROPs, drops == the eight, no ACCEPT to .111 (... leaks=[{... 'dest': '192.168.1.111', 'dport': '443'}])"
- rename rules youtrack -> vm -> youtrack: "FAIL: firewall resources: ... names exactly [...]" (+ egress, ingress FAIL; 3/13)
- drop 169.254 rule -> youtrack: "FAIL: egress: ... drops == the eight" (1/13)
- 8080 source -> 192.168.1.0/24 -> youtrack: "FAIL: ingress exactly 22 from the LAN and 8080 from the docker host" (1/13)
- runner ipset loses for_each -> runner firewall guard: "FAIL: every firewall resource is stage-gated and per-VM", "FAIL: stage 0 (rollback) ...", "FAIL: every firewall resource is per-VM" (3/11)
- runner rules drop ::/0 -> "FAIL: drops cover RFC1918, tailnet, multicast, broadcast, IPv6 (missing=['::/0'])" (1/11)
- runner-gated resource placed in youtrack_firewall.tf -> "FAIL: runner-gated firewall resources live only in gitlab_runner_firewall.tf" (runner firewall guard 1/11) and "FAIL: runner firewall resources live only in gitlab_runner_firewall.tf, which holds rules.vm" (runner tofu guard 1/6)

## Finalizer note (review.passed, step 8 gitlab-runner prune, 30bfaac)
- Reviewed task id task-1794261973-8a9c is not in this loop's store (event predates it); nothing to close. Prune shape test 5/5 reproduced; sqlite runbook follow-up already done.
- DONE: justfile-play-youtrack — commit 5542232.
- Next ready: runbook-skeleton (task-1794955204-a5b5), then ⛔ gate-apply-vm112 (operator-gated, last).

## Finalizer note (review.passed, runbook-skeleton a5b5)
- DONE: runbook-skeleton (task-1794955204-a5b5) — review.passed (10 headings in order + TOC, 7/7 green, diff scoped to 2 new files). Task closed.
- Step 1 code rows all DONE. Only ready row is the ⛔ gate-apply-vm112 (operator: `just apply`, commit hosts.yml via gen-inventory, play-youtrack x2, live demo). Filed; not run by the loop. Resume: operator runs the gate and closes task-1794955204-fcc7.
- Step 2 (`youtrack` role core) code is deploy-independent (plan: tofu/role code may land early; its live Demo waits on the gate), so advancing to cut the Step 2 wave. Step 3+ stays held until Step 2's live check passes.

## Finalizer note (review.passed, role-defaults-meta ca7dec3)
- DONE: role-defaults-meta (task-1794957743-0b6c) — commit ca7dec3, review.passed (defaults match design 5.2, meta equals gitlab_runner's four params, role-shape test 6/6, ansible-lint green, 3 files). yamllint line-length is not a gate.
- Next: site.yml play-join (task-1794957746-81c5) and role-dirs-compose / upgrade-guard now unblocked; ⛔ gate-apply-vm112 remains operator-gated.

## Queue master note (queue.advance after role-defaults-meta ca7dec3)
- Step 2 wave: role-defaults-meta closed. Ready set: role-dirs-compose (task-1794957746-5b46, P1), role-upgrade-guard (task-1794957746-6f79, P2), site-play-adds-youtrack-role (task-1794957746-81c5, P2).
- Published tasks.ready for role-dirs-compose first (P1; shared role shape). upgrade-guard and site-play remain ready for the next iterations; configure/run/cross-file rows stay blocked.

## Finalizer note (review.passed, role-dirs-compose ff3748c)
- DONE: role-dirs-compose (task-1794957746-5b46) — commit ff3748c, review.passed (design 5.3: grace 60s, 8080, 4 mounts, json-file 10m/3; dirs 13001/0750 no ACL; 9/9 guard rows; ansible-lint clean). Task closed.
- Next ready: role-upgrade-guard (task-1794957746-6f79), site-play-adds-youtrack-role (task-1794957746-81c5); role-configure now unblocked. ⛔ gate-apply-vm112 stays operator-gated.

## Queue master note (queue.advance after role-dirs-compose ff3748c)
- Step 2 wave: role-dirs-compose closed. Ready set (`ralph tools task ready`): role-upgrade-guard (task-1794957746-6f79, P2), site-play-adds-youtrack-role (task-1794957746-81c5, P2), role-configure (task-1794957751-5002, P2). Gate `task-1794955204-fcc7` stays operator-gated.
- Published tasks.ready for role-upgrade-guard first: role-run (task-1794957751-65e2) is blocked by both it and role-configure, and the guard is the first task in the plan's Step 2 order. site-play and configure remain ready for the next iterations.

## Finalizer note (review.passed, role-upgrade-guard 6073c7d)
- DONE: role-upgrade-guard (task-1794957746-6f79) — commit 6073c7d, review.passed (guard 17/17, role shape 10/10; helper covers missing/equal/older/newer x allow x archive none/stale/corrupt/partial; numeric compare, fail-closed on unparseable; wired after dirs, check_mode false). ansible-lint not re-runnable here (vault-pass env); builder reported clean. Task closed.
- Next ready: site-play-adds-youtrack-role (task-1794957746-81c5), role-configure (task-1794957751-5002); role-run unblocks after configure. ⛔ gate-apply-vm112 stays operator-gated.
