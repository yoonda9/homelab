# Runbook: self-hosted GitLab Runner (VM 120)

Operator runbook for the GitLab Runner VM `gitlab-runner-pve` (VM 120,
`192.168.1.120`). Sections are filled in as the plan's steps land; a section
whose body says "not yet written" belongs to a later step.

## Table of contents

- [Create the VM](#create-the-vm)
- [Register a runner](#register-a-runner)
- [Add a project](#add-a-project)
- [Rotate a token](#rotate-a-token)
- [Upgrade](#upgrade)
- [Clean disk](#clean-disk)
- [Troubleshooting](#troubleshooting)
- [Security model](#security-model)
- [GitLab-side hygiene](#gitlab-side-hygiene)
- [Compromise playbook](#compromise-playbook)
- [Routine re-image](#routine-re-image)
- [Firewall](#firewall)
- [Hairpin](#hairpin)
- [Known limits](#known-limits)

## Create the VM

The VM is declared in `tofu/locals.tf` (`gitlab_runners` map) and created by the
`gitlab_runner` module call in `tofu/main.tf`. `tofu apply` is operator-run.

### Pre-checks

1. Storage: on the Proxmox host, `pvesm status` must show at least 150 GB free
   on `local-lvm`.
2. Address: `192.168.1.120` must be free and outside the router's DHCP pool.
   `ping -c2 192.168.1.120` must fail and `arp -n | grep 192.168.1.120` must be
   empty.
3. Keys: `local.operator_ssh_keys` is non-empty (the plan fails otherwise).

### Plan and apply

```sh
just plan     # expect exactly one VM to add, plus one terraform_data keys guard
just apply    # operator-run; interactive confirmation
```

Then `just gen-inventory` should list `gitlab-runner-pve`, and
`ssh user@192.168.1.120` should log in with the operator key.

### Recovery via the guest agent

If SSH does not come up, use the QEMU guest agent from the Proxmox host:

```sh
qm guest exec 120 -- /bin/sh -c 'ip -4 addr; systemctl status ssh'
```

Fix the address or keys in place, or destroy and recreate the VM
(`tofu destroy -target=module.gitlab_runner`, then `just apply`).

## Register a runner

The runner is created on the GitLab side and the repo only holds its token and
a declaration. The VM never runs `gitlab-runner register`. The token never goes
into chat, a ticket or any transcript: never paste it anywhere but the vault
editor.

1. Create a project runner in the GitLab UI: the project's Settings > CI/CD >
   Runners > New project runner. Set the attributes. None of them can be set from `config.toml`.
   - Run untagged jobs: on.
   - Locked to the current project: on.
   - Protected: off (on is optional for a project with outside contributors).
   - Maximum job timeout: **set** it to 5400-5700 s and never leave it unset.
     The invariant is: drain timeout > max job timeout + after_script + upload.
   - Description: the runner name, for example `lumologic-pve`.
2. Create the runner. GitLab shows the `glrt-` token once. Note the runner id
   from the page or from the URL.
3. On your workstation run `ansible-vault edit ansible/group_vars/all/vault.yml`
   and add the key under `vault_gitlab_runner_tokens`:

   ```yaml
   vault_gitlab_runner_tokens:
     lumologic-pve: glrt-...
   ```

   The vault stays in `group_vars/all`; do not move it.
4. In `ansible/group_vars/gitlab_runner/vars.yml` append one entry to
   `gitlab_runner_runners`, with the runner name, the host, the project, the
   runner id from step 2 and an optional `limit`:

   ```yaml
   gitlab_runner_runners:
     - name: lumologic-pve
       host: gitlab-runner-pve
       project: lumologic/lumologic
       id: 1234567
   ```

   Commit this and the vault edit in the same commit. An entry without its vault
   key fails the role's pre-render assert and renders nothing.
5. Run `just play-runner`, then a second time: the second run must report
   `changed=0`.
6. On the VM `gitlab-runner verify` must exit 0, and the runner must show online
   under the project's Settings > CI/CD > Runners.

## Add a project

There are two paths. Pick by whether the project should get its own runner or
share an existing one.

- **A new project runner.** Follow [Register a runner](#register-a-runner) for
  the new project: create the runner in the GitLab UI with the same attributes,
  add one vault key under `vault_gitlab_runner_tokens`, append one entry to `gitlab_runner_runners` in
  `ansible/group_vars/gitlab_runner/vars.yml`, and run `just play-runner`.
- **Enable an existing project runner for another project.** In the GitLab UI,
  open the other project's Settings > CI/CD > Runners and enable the existing
  runner there. There is no repo change and no play. The runner stays locked to
  its first project, so unlock it for the move first and re-lock it after.
  Attached projects share one trust boundary (see
  [Security model](#security-model)), so enable only trusted projects.

## Rotate a token

Rotate when a token leaked or the compromise playbook calls for it, and when
`gitlab-runner verify` fails with a 401 (the play fails at its verify task). A
401 means rotate: the token is dead or revoked, and the runner will not rotate
it by itself because the token has no expiry.

1. Reset the token by the runner's id. In the GitLab UI use Reset token on the
   runner, or call `POST /runners/:id/reset_authentication_token` with a personal
   access token. Never use the token-based reset endpoint: it needs the old
   token, which is the one you cannot trust. The old token stops working at
   once, so jobs on the runner fail until step 3 finishes.
2. Put the new token into the vault with
   `ansible-vault edit ansible/group_vars/all/vault.yml`, replacing the value
   under `vault_gitlab_runner_tokens`. Do not paste it into chat.
3. Run `just play-runner`. The template changes and the runner hot-reloads
   within seconds. The runner id is unchanged, so `gitlab_runner_runners` needs
   no edit. Then `gitlab-runner verify` must exit 0.

A rotated token orphans the old `runner-*-cache-*` Docker volumes, because the
token is part of their name. The scheduled `ci-docker-prune` reclaims them; run
it by hand to reclaim them sooner.

## Upgrade

`just play-runner` upgrades `gitlab-runner` and `gitlab-runner-helper-images`
behind a drain. A read-only `apt-get -s` probe looks for pending `Inst` lines;
with none, the play changes nothing (`changed=0`). With one, it stops the
service (SIGQUIT: no new jobs, running ones finish), upgrades with
`NO_DOCKER_PRUNE=1`, then starts it. The stop is `async`, so a long drain does
not time out SSH.

The invariant: the drain timeout (`gitlab_runner_drain_timeout_sec`, which sets
`TimeoutStopSec` in the drop-in) must exceed the max job timeout plus
`after_script` plus artifact upload. Raise it before raising a job timeout.

A slow play is usually the drain waiting on a job. Wait it out; do not
`kill -9` the runner.

## Clean disk

Two things keep the disk bounded: **Docuum** evicts images least-recently-used
first once image storage passes `gitlab_runner_docuum_threshold`, and
`ci-docker-prune.timer` clears containers, build cache, networks and volumes
daily. There is deliberately no `image prune -a`.

1. See where the space is: `docker system df` (add `-v` for per-image and
   per-volume sizes), and `df -h /` for the filesystem itself.
2. Prune by hand: `sudo systemctl start ci-docker-prune` (same commands as the
   timer; running jobs' images and volumes are never removed). Watch it with
   `journalctl -u ci-docker-prune -n 50`.
3. Check Docuum is recording image use: `journalctl -u docuum -n 50` and
   `systemctl is-active docuum`. An empty journal after a job means Docuum is
   not seeing Docker events; take the disk-gated fallback in the design's
   alternatives section.
4. Still full: grow the disk before touching `disk_gb`:
   `qm resize 120 scsi0 +20G` on the Proxmox host, then grow the partition and
   filesystem in the VM.

## Troubleshooting

Start on the VM with `systemctl status gitlab-runner` and
`journalctl -u gitlab-runner -n 100`, then `gitlab-runner verify`.

- **Runner shows offline in GitLab.** The service is down or cannot reach
  gitlab.com. Check `systemctl is-active gitlab-runner`, then outbound 443 from
  the VM. After a firewall change, suspect the [Firewall](#firewall) section
  before the runner.
- **`verify` exits non-zero with a 401.** The token is dead or revoked. Follow
  [Rotate a token](#rotate-a-token); it will not fix itself.
- **Jobs stay pending.** The runner is online but not picking up work. Check
  that the project still has the runner enabled, that the runner is not paused,
  and that turning off instance runners has not hidden an untagged-job mismatch.
  A locked runner will not serve a second project.
- **Jobs stuck running or the service will not stop.** A stop drains: the runner
  sends SIGQUIT and waits for jobs up to the drain timeout. A stop that seems
  hung is usually that wait. Do not `kill -9` or reboot mid-drain; wait it out,
  or cancel the job in GitLab.
- **Job fails with `no space left on device`.** See [Clean disk](#clean-disk).
- **Play fails before rendering `config.toml`.** The pre-render assert names the
  runner entry that has no key in `vault_gitlab_runner_tokens`. Add the key with
  `ansible-vault edit`; never paste the token into chat.
- **The play fails over SSH.** Use the guest-agent recovery in
  [Create the VM](#create-the-vm).

## Security model

Developer or above on any attached project = root on the runner VM and all its
tokens. A job runs arbitrary code on the VM's Docker daemon, so anyone who can
push a pipeline can read every runner secret on the host. Attach only trusted
projects, and treat membership of an attached project as access to the VM.

## GitLab-side hygiene

Set these for each attached project; none are enforced by the VM. All but the
fork setting are in the GitLab UI.

- The runner is locked to its project (Settings > CI/CD > Runners), so it cannot
  be enabled on other projects.
- Fork pipelines in the parent project are off, so a fork cannot run jobs on the
  runner. GitLab has no UI switch for this one: set the project field
  `ci_allow_fork_pipelines_to_run_in_parent_project` to false through the API,
  then read it back. Pipelines created before the change keep running.

  ```sh
  glab api --method PUT projects/PROJECT_ID \
    -F ci_allow_fork_pipelines_to_run_in_parent_project=false
  glab api projects/PROJECT_ID | grep -o '"ci_allow_fork_pipelines_to_run_in_parent_project": *[a-z]*'
  ```

  `-F` (not `-f`) sends `false` as a boolean. PROJECT_ID is the numeric id or
  the URL-encoded path, for example `lumologic%2Flumologic`.
- The runner's maximum job timeout is set to 5400-5700 s (see Register a
  runner), so a stuck job cannot hold the VM indefinitely. This is a runner
  setting, not a project one. The project's own job timeout (Settings > CI/CD >
  General pipelines > Timeout, default 1 h) applies to jobs without a
  `timeout:` keyword; the runner's maximum caps any job that sets a longer one.
- The job-token allowlist stays at its default; do not widen it to other
  projects.

## Compromise playbook

Use this when a job, an attached project member, or the VM itself is suspected
of being compromised. Do the steps in order.

1. Pause the runner in GitLab (Settings > CI/CD > Runners > Pause), so no new
   job lands on the VM while you work.
2. Re-image the VM with `just runner-reimage NAME`. It replaces the VM and
   that runner's firewall ipset, options and rules in one apply, so the new VM
   is never left without its firewall. Before unpausing, confirm the firewall
   as described under Firewall > Re-image (`pve-firewall status`, and the
   `.111` probe from VM 120 must fail).
3. Delete and recreate the runner in GitLab, or use the ID-based token reset,
   so the old authentication token is dead. A re-imaged VM must not reuse the
   token the compromised one held.
4. Rotate any CI variables the runner could have seen: every variable of every
   attached project, plus any deploy key or registry credential a job used.

## Routine re-image

Re-image the VM monthly and on upgrades, using the same procedure as steps 2-3
of the compromise playbook, with the runner drained first instead of paused
for cause. The SSH host key changes on every re-image, so remove the old entry
from `~/.ssh/known_hosts` (`ssh-keygen -R 192.168.1.120`) before the next
login.

## Firewall

The Proxmox VM firewall drops VM 120's egress to RFC1918, the tailnet range
(`100.64.0.0/10`), multicast and IPv6 at the hypervisor, and blocks spoofing.
Inbound, it admits only SSH from `192.168.1.0/24` and `:9100`/`:9252` from
CT 111. Root in the guest cannot undo it. It needs three switches: the
datacenter `enable`, the NIC's `firewall=1` (set at VM creation), and the VM's
own options `enable`.

Tofu owns only the VM's objects (ipset, options, rules), all behind the root
variable `gitlab_runner_firewall_stage`: `0` creates none (rollback), `1` (the
default) creates them. pve's datacenter and node firewalls are not managed by
Tofu. They were already on when gate 2506 ran (2026-11-10): `cluster.fw` had
`enable: 1` and `policy_in: DROP`, `host.fw` had `enable: 1`, and pve's own input
admitted only the management ports from `192.168.1.0/24`. So the VM's objects take
effect as soon as they exist. The original stage 2 would have set the datacenter
input policy to ACCEPT and turned the node firewall off, which only loosens pve's
own firewall. Stage 2 is retired: `2` fails validation, and no resource under
`tofu/` may be a datacenter or node firewall.

### Enable sequence

Use this when the VM's firewall objects do not exist: a fresh state, or after a
rollback to stage 0. Applies are operator-run. Do not run them from the loop.

1. Pre-flight, read-only on `pve`:
   - `pve-firewall status` reports `enabled/running`;
   - `grep -l '^enable: 1' /etc/pve/firewall/cluster.fw /etc/pve/nodes/pve/host.fw`
     lists both files. If the datacenter firewall is off, stop: the VM's objects
     would be inert, and turning the datacenter switch on is a pve-wide change
     (bridge netfilter and conntrack for all `vmbr0` traffic) outside this runbook;
   - record `ls /etc/pve/firewall/` and
     `grep -l firewall=1 /etc/pve/{qemu-server,lxc}/*.conf` for the re-check in
     step 4.
2. Keep a root SSH session to `pve` open for the rollback. Check that the runner
   is idle (no job containers) and that your SSH vantage to the VM is in
   `192.168.1.0/24`: the VM admits SSH only from the LAN.
3. Apply at stage 1, the default. The plan must show only the VM's ipset, options
   and rules, and **0 to change/destroy**. Stop otherwise. pve-firewall compiles
   the rules within about 10 s: wait until `pve-firewall status` no longer says
   `pending changes`.
4. Verify immediately (the verification list):
   - a new SSH session from the LAN reaches the VM;
   - the PVE UI, CT 110 and CT 111 still answer from the LAN;
   - from VM 120 and from a container on it, `gitlab.com` is reachable while
     `.111:443`, `.50:8006` and `.110:32400` time out;
   - `curl` of `:9252/metrics` from CT 111 works, and from another LAN host it
     times out;
   - `/etc/pve/firewall/` gained only `120.fw`, so the guests recorded in step 1
     are still unfiltered.
5. Root-proof negative control, all from one SSH session opened before the
   flush. A session opened while the ruleset is empty is not tracked by
   conntrack, and it hangs once `ci-egress` reloads its LAN drop. Drain the
   runner first (`systemctl stop gitlab-runner`), because the flush wipes
   Docker's NAT and the restore restarts dockerd. In VM 120 run
   `nft flush ruleset` and repeat the `.111` probe: it must still fail. A
   listener on an unused port must not answer from another LAN host or from
   CT 111. Restore with `systemctl restart ci-egress docker gitlab-runner`.

### Rollback

For VM 120 only, from the open root session on `pve`: set `enable: 0` in
`/etc/pve/firewall/120.fw`, and pve-firewall drops the VM's rules within about
10 s. To make it stick, apply with `gitlab_runner_firewall_stage = 0` (for
example in a gitignored `terraform.tfvars` next to the root module), which
removes the objects. Do not edit `cluster.fw`: the datacenter firewall also
guards pve itself. `pve-firewall stop` works from the console too, but it drops
every rule on pve, its own host firewall included. Use it only when locked out,
and run `pve-firewall start` afterwards.

### Re-image

`qm destroy` likely deletes `/etc/pve/firewall/120.fw`, so a re-image must
replace the firewall objects with the VM. Use `just runner-reimage <name>`,
which passes `-replace` for the VM and that runner's ipset, options and rules
in one apply. Before you unpause the runner, re-run `pve-firewall status` and
the `.111` probe from VM 120 (it must fail); unpause only when both pass.

## Hairpin

Measured 2026-11-19 and re-checked 2026-12-12 (plan Step 11): **blocked**. A
job on VM 120 cannot reach Traefik's internal-only routers, or the router's own
admin ports, by connecting to the router's public (WAN) IP. No code change was
needed; the evidence is below. The block depends on the router, so re-check it
after any router replacement, firmware update or NAT-setting change.

The question was whether the WAN IP is a way around both firewalls. The PVE
RFC1918 drop and `ci_egress` stop a job reaching `192.168.1.0/24`, but not a
connection to the public address. The router port-forwards 80/443 to `.111`,
and Traefik's `internal-allowlist` admits `192.168.1.0/24`, so a hairpin that
kept the VM's source `.120`, or presented the router's `.1`, would be let in.

**Why it is blocked.** The router does hairpin a LAN connection to its WAN IP
back to `.111`, but it rewrites the source to the WAN IP itself. The allowlist
(`192.168.1.0/24`, `100.64.0.0/10`, `fd7a:115c:a1e0::/48`, `172.16.0.0/12`)
does not contain the WAN IP, so every internal router answers 403.

Evidence, identical from the dev box (`.60`, the LAN control), from VM 120
itself and from an `alpine` container on VM 120 (a job's vantage):

| Probe, pinned to the WAN IP | Result |
|---|---|
| `whoami`, `grafana`, `prometheus`, `traefik`, `home`, `uptime`, `youtrack` on `:443`; `whoami` on `:80` | 403 (the allowlist) |
| `plex` `/identity`, the public router (positive control) | 200: the hairpin path itself works |
| router admin ports: TCP 22, 23, 8080, 8443 | closed or filtered |
| TCP 80 and 443 | open: the port-forward to Traefik (404 without a Host) |
| TCP 53 | open: the router's own resolver, which VM 120 already uses via `.1` |

The source address comes from a packet capture, not from whoami: the allowlist
answers 403 before whoami can echo `RemoteAddr` / `X-Real-Ip`. On `pve`, while
VM 120 ran the whoami probe, every SYN reaching `192.168.1.111:443` carried the
WAN IP as its source:

```sh
tcpdump -ni veth111i0 'tcp[tcpflags] & tcp-syn != 0 and tcp[tcpflags] & tcp-ack == 0 and dst port 443 and not src host 192.168.1.111'
```

**Re-check**, from VM 120. The WAN IP is the `plex` record, the only DNS-only
record; every other host resolves to Cloudflare.

```sh
W=$(dig +short plex.<domain>)
for h in whoami grafana prometheus traefik track; do
  printf '%s ' $h
  curl -sk -m 6 -o /dev/null -w '%{http_code}\n' --resolve $h.<domain>:443:$W https://$h.<domain>/
done
curl -sk -m 6 -o /dev/null -w '%{http_code}\n' --resolve plex.<domain>:443:$W https://plex.<domain>/identity
```

Expect 403 for every internal host and 200 for plex. If plex fails too, the
hairpin path is down and the result proves nothing. A 200 from an internal host
means the hairpin is open: run the capture above to read the source. Source
`.120` means narrow `internal-allowlist` to exclude the runner IPs (a
`docker_host` change). Source `.1`, or a router admin port answering, means add
a PVE egress DROP to the WAN IP, which is dynamic and needs this re-check when
it changes. Otherwise record the operator's explicit acceptance of the risk
here, in the operator's words.

**The tunnel path.** The same hostnames are also served through the Cloudflare
tunnel, and a job reaches it like any internet client. Tunnel traffic arrives at
Traefik from cloudflared's Docker address, inside `172.16.0.0/12`, so the
allowlist admits it and Cloudflare Access is the only gate. On 2026-11-19 four
hosts had no Access application in front of them: `whoami`, `grafana` and
`uptime` (the apps themselves answered) and `prometheus` (no auth at all; the
read-only API answered 200). The operator has since added their Access
applications in the Zero Trust dashboard (`docs/runbooks/cloudflare-access.md`).
On 2026-12-12 all seven hosts redirect to the Access login from VM 120 and from
a container on it. `home` and `uptime` were removed
from the stack on 2026-12-21, and YouTrack's old `youtrack` hostname left
Cloudflare on 2026-12-22, so the loops here probe `track` and neither of the
other two. Re-check:

```sh
for h in whoami grafana prometheus traefik track; do
  printf '%s ' $h
  curl -s -m 6 -o /dev/null -w '%{http_code} %{redirect_url}\n' https://$h.<domain>/ | sed -E 's#(https://[^/]+)/.*#\1/...#'
done
```

Every host must answer 302 to `<team>.cloudflareaccess.com`. A 200, or a
redirect to the host itself (an app's own `/login`), means that host's Access
application is missing.

## Known limits

- No Alertmanager: alerts are evaluated by Prometheus but nothing pages anyone.
- The split manager (a separate runner-manager host from the job executor) is a
  follow-up, not built.
- Sysbox (rootless-style container isolation for job containers) is a follow-up,
  not built.
