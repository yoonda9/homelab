# Runbook: Plex over Tailscale, with no public port

CT 110 joins the tailnet as `plex`. Away from home, clients reach Plex on
`:32400` over Tailscale; at home they use the LAN address. Traefik's
`plex.yoonnation.com` route is internal-only and serves browsers at home.

Do the steps in order: the public path is closed last, after the new one is proven.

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
just play
```

This installs `tailscaled` on CT 110 and, on CT 111, recreates Traefik (IPv4-only
publish, new image) and blackbox-exporter. Every Traefik route, YouTrack included,
drops for a few seconds.

From here `https://plex.yoonnation.com` answers 403 from the internet, and also
from home while its public DNS record still points at the WAN IP (step 5). Plex apps
are unaffected: they use `:32400`.

## 3. Join the tailnet (once)

```sh
ssh root@192.168.1.110
tailscale up --hostname=plex --accept-dns=false    # open the URL it prints
tailscale set --auto-update
tailscale ip -4
```

`--accept-dns=false` keeps the container on the LAN resolver. In the Tailscale admin
console, disable key expiry for `plex`, or it drops off the tailnet when the key
expires. Node state is on the container's root disk: a rebuild of CT 110 repeats this
step (delete the old `plex` node first, or the new one is named `plex-1`).

If the tailnet policy is not allow-all, grant the port:

```json
{"src": ["autogroup:member"], "dst": ["<plex tailnet IP>"], "ip": ["tcp:32400"]}
```

## 4. Point Plex at it, then prove it

In Plex, **Settings → Server → Network**:

- **Custom server access URLs:** `http://plex.comet-wrasse.ts.net:32400`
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

If the Android app refuses the plain-HTTP address, allow insecure connections in its
settings, or run `tailscale serve --bg --https=443 http://127.0.0.1:32400` on CT 110
and use `https://plex.comet-wrasse.ts.net:443` as the custom URL.

## 5. Close the public path

1. On the router, delete the forwards for TCP 32400, 80 and 443, and any UPnP mapping
   to `192.168.1.110`. Certificates renew over DNS-01 and the tunnel is outbound, so
   neither needs an open port.
2. In Cloudflare DNS, change the grey `plex` A record from the WAN IP to
   `192.168.1.111`. It must stay **DNS-only**. Browsers at home then reach Traefik
   directly; some routers refuse private answers for public names (DNS rebinding
   protection), which needs an exception for `yoonnation.com`.
3. From mobile data with Tailscale off, confirm the WAN IP answers on none of
   32400, 21056, 80 or 443.

## Rollback

Re-enable Remote Access in Plex and restore the 32400 forward: the apps work as
before, with no deploy. `tailscale down` on CT 110 takes it off the tailnet.
