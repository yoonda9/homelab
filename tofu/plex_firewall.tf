# Proxmox firewall for the Plex container, CT 110 (docs/runbooks/plex-firewall.md).
# A compromised Plex must not reach the LAN, and only what is listed reaches it.
# var.plex_firewall_stage: 0 = no firewall objects (rollback), 1 = all of them.
# The NIC flag (`firewall = true` on module.plex) stays on at both stages: it does
# nothing without these objects, and changing it restarts the container.
#
# Tailnet traffic arrives inside WireGuard, so these rules see only UDP 41641.
# What tailnet peers may do to Plex, and Plex to them, is the tailnet policy's job.
# scripts/test_plex_firewall_shape.py pins the rules, options and gating.

variable "plex_firewall_stage" {
  description = "Plex CT firewall stage: 0 = no firewall resources (rollback), 1 = ipset, rules and options."
  type        = number
  default     = 1

  validation {
    condition     = contains([0, 1], var.plex_firewall_stage)
    error_message = "plex_firewall_stage must be 0 or 1 (docs/runbooks/plex-firewall.md, Rollback)."
  }
}

variable "plex_ssh_sources" {
  description = "LAN addresses that may SSH to CT 110: the dev box and the laptop. SSH over the tailnet and `pct enter 110` on pve do not depend on this."
  type        = list(string)
  default     = ["192.168.1.60", "192.168.1.219"]

  validation {
    condition     = length(var.plex_ssh_sources) > 0 && alltrue([for a in var.plex_ssh_sources : can(regex("^192\\.168\\.1\\.[0-9]{1,3}$", a))])
    error_message = "plex_ssh_sources needs at least one address, each a single 192.168.1.x host."
  }
}

variable "plex_lan_cast_targets" {
  description = "LAN cast devices the Plex server itself may discover and control, e.g. [\"192.168.1.163\"]. Empty = none. Apps casting from a phone do not need this."
  type        = list(string)
  default     = []

  validation {
    condition     = alltrue([for a in var.plex_lan_cast_targets : can(regex("^192\\.168\\.1\\.[0-9]{1,3}$", a))])
    error_message = "plex_lan_cast_targets takes single 192.168.1.x hosts only."
  }
}

module "plex_firewall" {
  source = "./modules/ct_firewall"
  count  = var.plex_firewall_stage >= 1 ? 1 : 0

  container_id = local.service_ids.plex
  ipv4         = split("/", local.net.plex_cidr)[0]

  allow_out = concat(
    [
      { comment = "dns udp to router", proto = "udp", dest = local.net.gateway, dport = "53" },
      { comment = "dns tcp to router", proto = "tcp", dest = local.net.gateway, dport = "53" },
      { comment = "nat-pmp to router for tailscale direct paths", proto = "udp", dest = local.net.gateway, dport = "5351" },
    ],
    length(var.plex_lan_cast_targets) == 0 ? [] : [
      { comment = "ssdp search for cast devices", proto = "udp", dest = "239.255.255.250", dport = "1900" },
    ],
    [for a in var.plex_lan_cast_targets : { comment = "cast control", proto = "tcp", dest = a, dport = "8008,8009" }],
  )

  allow_in = concat(
    [
      { comment = "plex from lan", proto = "tcp", source = "192.168.1.0/24", dport = "32400" },
      { comment = "node exporter from ct 111", proto = "tcp", source = split("/", local.net.docker_host_cidr)[0], dport = "9100" },
      { comment = "tailscale wireguard", proto = "udp", source = "0.0.0.0/0", dport = "41641" },
    ],
    [for a in var.plex_ssh_sources : { comment = "ssh from operator", proto = "tcp", source = a, dport = "22" }],
    [for a in var.plex_lan_cast_targets : { comment = "ssdp replies from cast device", proto = "udp", source = a, dport = "1024:65535" }],
  )

  depends_on = [module.plex]
}
