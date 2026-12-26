# Runbook: Plex over Tailscale, with no public port

CT 110 joins the tailnet as `plex`. Three ways in, none of them public:

| From | Address | Served by |
|---|---|---|
| Tailnet | `https://plex.comet-wrasse.ts.net` | `tailscale serve` on CT 110, proxying to `:32400` |
| LAN | `https://plex.yoonnation.com` | Traefik on CT 111; the router's DNS answers `192.168.1.111` |
| LAN, by IP | `http://192.168.1.110:32400` | Plex itself |

Deployed 2026-12-25 (steps 1-3). `plex.yoonnation.com` has no public DNS record.

Do the steps in order: the public path is closed last, after the new one is proven.

The firewall that limits what CT 110 can reach is separate: `plex-firewall.md`.

## 1. Pass the TUN device to CT 110

```sh
just plan     # expect: module.plex updated in-place, 0 to add, 0 to destroy
just apply
ssh root@192.168.1.110 'ls -l /dev/net/tun'
```

**Stop if the plan replaces or destroys CT 110.** If the device is missing after the
apply, restart the container (`pct reboot 110` on pve); this interrupts playback.

## 2. Deploy

```sh
just gen-inventory
cd ansible
ansible-playbook site.yml --limit plex          # CT 110 only
ansible-playbook site.yml --limit docker_host   # CT 111 only
```

`--check` on the plex play always fails at the iHD assert: check mode skips the
`vainfo` probe that the assert reads. The real run is the test.

This installs `tailscaled` on CT 110 and, on CT 111, recreates Traefik (IPv4-only
publish, new image) and blackbox-exporter. Every Traefik route, YouTrack included,
drops for a few seconds.

Traefik's `plex.yoonnation.com` route now admits only LAN and tailnet sources. The
blackbox probe reaches it through `host-gateway`, so it does not depend on DNS.

## 3. Join the tailnet (once)

```sh
ssh root@192.168.1.110
tailscale up --hostname=plex --accept-dns=false    # open the URL it prints
tailscale set --auto-update
tailscale serve --bg --https=443 http://127.0.0.1:32400
tailscale serve status                             # must say "tailnet only"
```

`--accept-dns=false` keeps the container on the LAN resolver. In the Tailscale admin
console, disable key expiry for `plex`, or it drops off the tailnet when the key
expires. Node state and the serve config are on the container's root disk, not in
Ansible: a rebuild of CT 110 repeats this step (delete the old `plex` node first, or
the new one is named `plex-1`).

Serve makes requests reach Plex from localhost. Confirm it still demands a login:

```sh
curl -s -o /dev/null -w '%{http_code}\n' https://plex.comet-wrasse.ts.net/library/sections   # 401
```

If the tailnet policy is not allow-all, grant the ports:

```json
{"src": ["autogroup:member"], "dst": ["<plex tailnet IP>"], "ip": ["tcp:443", "tcp:32400"]}
```

## 4. Point Plex at it, then prove it

In Plex, **Settings → Server → Network**:

- **Custom server access URLs:**
  `https://plex.comet-wrasse.ts.net:443,http://192.168.1.110:32400`
- **LAN Networks:** `192.168.1.0/24,100.64.0.0/10`, so tailnet clients are not
  treated as remote
- **List of IP addresses and networks that are allowed without auth:** empty
- **Enable Relay:** off

Then **Settings → Server → Remote Access → Disable**. Relay and Remote Access must be
off before testing, or the app can connect the old way and the test proves nothing.

| Phone | Expected |
|---|---|
| Home Wi-Fi, Tailscale off | plays (LAN address) |
| Mobile data, Tailscale on | plays (tailnet address) |
| Mobile data, Tailscale off | cannot connect |

### After signing out all devices

This also signs the server out: it is **unclaimed and serves the LAN without a login**
until it is claimed again (`plex-claim.md` §2), so do that at once. It also revokes
`vault_plex_token`, and `PlexUnreachable` fires. Put the server's new `PlexOnlineToken`
(in `Preferences.xml` on CT 110) in the vault, then, from `ansible/`:

```sh
ansible-playbook site.yml --limit docker_host
```

## 5. Close the public path

1. On the router, delete the forwards for TCP 32400, 80 and 443. Certificates renew
   over DNS-01 and the tunnel is outbound, so neither needs an open port.
2. Check the router's UPnP table for a mapping to `192.168.1.110:32400`. Disabling
   Remote Access does not delete it; it goes when its lease runs out (observed
   2026-12-25: TCP 21056 expired and was not renewed). The UDP mapping to
   `192.168.1.110:41641` is Tailscale's and stays.
3. In Cloudflare DNS, delete the `plex` record. In the router's DNS, point
   `plex.yoonnation.com` at `192.168.1.111` (Traefik), not at Plex: nothing on
   `192.168.1.110` serves HTTPS to the LAN. Port 32400 does not answer on that name,
   so apps use Plex's IP address. Devices that use a public resolver (the dev box asks
   8.8.8.8) cannot resolve the name at all: use the tailnet address there.
4. Check that the router's IPv6 firewall drops unsolicited inbound traffic.
5. From mobile data with Tailscale off, confirm the WAN IP answers on none of
   32400, 21056, 80 or 443.

## Rollback

Re-enable Remote Access in Plex and restore the 32400 forward: the apps work as
before, with no deploy. On CT 110, `tailscale serve --https=443 off` removes the
HTTPS address and `tailscale down` takes the node off the tailnet.
