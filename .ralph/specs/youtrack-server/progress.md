# Progress: YouTrack Server on VM 112

## Current Step
Step 1 — VM 112 infrastructure.

## Active Wave
Step 1 wave (7 code rows + 1 ⛔ gate row), materialized 2026-11-17 by the strategist. See `plan.md` Step 1 table and `ralph tools task list`.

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
- Remaining: justfile-play-youtrack, runbook-skeleton, gen-inventory; ⛔ gate-apply-vm112 (last).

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
