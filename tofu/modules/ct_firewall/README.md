# tofu/modules/ct_firewall

Proxmox firewall for one LXC container: inbound dropped except `allow_in`, new
outbound connections to private ranges and all IPv6 dropped except `allow_out`,
the IPv4 internet open. Replies are always allowed (PVE's rules are stateful).

It needs three switches on: the datacenter firewall (already on, not managed in
Tofu), the container NIC's flag (`firewall = true` on `lxc_service`), and this
module's options. Used by `plex_firewall.tf`.

## Example

    module "example_firewall" {
      source       = "./modules/ct_firewall"
      container_id = 111
      ipv4         = "192.168.1.111"
      allow_out    = [{ comment = "dns", proto = "udp", dest = "192.168.1.1", dport = "53" }]
      allow_in     = [{ comment = "ssh", proto = "tcp", source = "192.168.1.60", dport = "22" }]
    }

## Notes

- With `ndp = false` the container no longer accepts router advertisements, so it
  has no IPv6 route and applications use IPv4 at once instead of waiting on a drop.
- Traffic inside a tunnel (Tailscale) is invisible here: only the outer UDP flow is.
