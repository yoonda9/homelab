# Runbook: Proxmox firewall for Plex (CT 110)

pve filters CT 110's network so that a compromised Plex cannot open connections to
the LAN, and only the ports below can be reached. Root inside the container cannot
undo it. **Deployed 2026-12-25.**

| Direction | Allowed | Everything else |
|---|---|---|
| In, IPv4 | 32400 from the LAN; 9100 from CT 111; 22 from the dev box; UDP 41641 (Tailscale) from anywhere | dropped |
| Out, IPv4 | DNS and NAT-PMP (UDP 5351) to the router; the whole internet | private ranges, link-local, multicast and broadcast dropped |
| IPv6, both ways | nothing | dropped |

Replies to allowed connections always pass. The rules are in `tofu/plex_firewall.tf`
and `tofu/modules/ct_firewall`. pve's datacenter firewall is already on and is not
managed here.

IPv6 is off because LAN hosts have public IPv6 addresses, which a rule cannot tell
from the internet without naming the prefix. Tailscale keeps direct paths over IPv4,
through the router's NAT-PMP mapping.

## What this does not cover: the tailnet

Tailnet traffic is inside WireGuard, so pve sees only UDP 41641. On 2026-12-25 CT 110
could open pve's web UI and SSH port, and the dev box's SSH port, at their tailnet
addresses. The tailnet policy now stops that. **If a policy change reopens it, the LAN
block can be bypassed.**

The `plex` node has the tag `tag:plex`. In the Tailscale admin console, make sure no
grant has that tag, or `*`, as its source. `autogroup:member` does not include
tagged nodes, so this keeps your devices' access to Plex and removes Plex's to them:

```json
{"src": ["autogroup:member"], "dst": ["*"], "ip": ["*"]}
```

Keep the grants the other tagged nodes (`ct111-tailscale`) rely on. Then, from CT 110,
the tailnet line in [Checks](#checks) must say `blocked`.

SSH to CT 110 over the tailnet also skips these rules, which makes it a second way in.

## Settings

Set these in a gitignored `tofu/terraform.tfvars`, so later applies keep them.

- `plex_ssh_sources`: default `["192.168.1.60"]`, the dev box, which has a static
  address. Other machines, such as `plutonium`, use SSH over the tailnet.
- `plex_lan_cast_targets`: default `[]`. Plex was seen holding a connection to
  `192.168.1.163:8008`, a cast device. With the default, the *server* can no longer
  find or control cast devices. Casting from a phone app still works in principle: the
  phone controls the device, and the device fetches from Plex on 32400. To allow the
  server's own casting, list the devices, e.g. `["192.168.1.163"]`. That opens TCP
  8008 and 8009 to them, SSDP search, and UDP 1024-65535 from them. A compromised Plex
  could then attack those devices. This setting has not been tried with a real device.
- Local discovery (Plex's GDM, UDP 32410-32414) is dropped. Apps signed in to the Plex
  account find the server without it; an app that is not signed in needs the address.

## Before

Run the [Checks](#checks) and note the results. "Before", the blocked lines say `OPEN`.
On pve, confirm the switches this depends on, and keep that root session open:

```sh
ssh root@192.168.1.50
pve-firewall status                                   # Status: enabled/running
grep '^enable: 1' /etc/pve/firewall/cluster.fw /etc/pve/nodes/pve/host.fw   # both
ls /etc/pve/firewall/                                 # no 110.fw
```

## Deploy

Step 1 restarts CT 110, so pick a time when nobody is watching.

1. Turn on the NIC flag only. It filters nothing yet.

   ```sh
   TF_VAR_plex_firewall_stage=0 just plan    # module.plex updated in-place; 0 to add, 1 to change, 0 to destroy
   TF_VAR_plex_firewall_stage=0 just apply
   ssh root@192.168.1.50 'pct config 110 | grep ^net0'    # firewall=1, same hwaddr
   ```

   **Stop if the plan replaces or destroys CT 110.** Check playback before going on.

2. Create the rules. The firewall switches on last, when every rule exists.

   ```sh
   just plan     # 3 to add, 0 to change, 0 to destroy
   just apply
   ssh root@192.168.1.50 'pve-firewall status; cat /etc/pve/firewall/110.fw'
   ```

   Wait about 10 s, until the status has no `pending changes`.

3. Drop the IPv6 address the container picked up earlier. Otherwise programs try IPv6
   first and wait, for up to two hours. It does not come back while the rules exist.

   ```sh
   ssh root@192.168.1.110 'ip -6 route flush proto ra; ip -6 addr flush dev eth0 scope global; ip -6 route show default'   # prints nothing
   ```

4. Run the [Checks](#checks). If ssh or playback fails, go to [Rollback](#rollback).

## Checks

| Check | Before | After |
|---|---|---|
| Phone on Wi-Fi, Tailscale off: play something | plays | plays |
| Phone on mobile data, Tailscale on: play something | plays | plays |
| **New** SSH session from the dev box (LAN), and from `plutonium` (tailnet) | works | works |
| `curl -m 5 http://192.168.1.110:32400/identity` from the dev box | 200 | 200 |
| `curl -m 5 http://192.168.1.110:9100/metrics` from the dev box | answers | times out |
| `tailscale ping plex` from another tailnet device | direct | direct |

Prometheus, from the dev box. No target may go from `up` to `down`:

```sh
ssh root@192.168.1.111 'docker exec stack-prometheus-1 wget -qO- "http://localhost:9090/api/v1/targets?state=active"' \
  | python3 -c 'import json,sys; [print(t["health"], t["scrapePool"], t["labels"]["instance"]) for t in json.load(sys.stdin)["data"]["activeTargets"]]'
```

From CT 110: package updates, then connections that must be blocked. The last line
tests the tailnet policy, not this firewall.

```sh
ssh root@192.168.1.110 'bash -s' <<'EOF'
apt-get update 2>&1 | tail -2
curl -s -m 10 -o /dev/null -w 'plex.tv %{http_code}\n' https://plex.tv
tailscale netcheck | grep -E 'UDP|PortMapping'      # UDP: true, NAT-PMP
probe() { timeout 3 bash -c "</dev/tcp/$1/$2" 2>/dev/null && echo "$1:$2 OPEN" || echo "$1:$2 blocked"; }
probe 192.168.1.50 8006
probe 192.168.1.111 443
probe 192.168.1.60 22
probe 192.168.1.1 443
probe "$(tailscale ip -4 pve)" 8006
EOF
```

`https://plex.yoonnation.com` on the LAN goes through Traefik on CT 111 and must still
load. `https://` straight to `192.168.1.110` has no listener: it was refused at once,
and now it times out.

## Rollback

This works from pve, without SSH to CT 110, and does not restart the container:

```sh
ssh root@192.168.1.50 'pvesh set /nodes/pve/lxc/110/firewall/options --enable 0'
```

The rules are gone within about 10 s. The same switch is in the pve web UI
(`https://192.168.1.50:8006`): CT 110, Firewall, Options. For a shell in the container
at any time: `pct enter 110` on pve.

The next plain `just apply` would turn the firewall back on. To make the rollback last,
set `plex_firewall_stage = 0` in `tofu/terraform.tfvars` and `just apply`: 3 to destroy,
all of them firewall objects. IPv6 returns with the router's next advertisement, or
after `pct reboot 110`.

Leave the NIC flag on: it does nothing by itself. pve 9.3 ignores turning it off on a
running container, and through Tofu it costs another restart. Do not edit `cluster.fw`
or stop `pve-firewall`: both also protect pve, VM 112 and VM 120.
