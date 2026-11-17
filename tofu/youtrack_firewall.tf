# Proxmox firewall for the YouTrack VM (youtrack-server design §4.1, plan Step 1).
# Mirrors gitlab_runner_firewall.tf but with DISTINCT resource names (youtrack_ipfilter,
# youtrack, youtrack): the runner's ipfilter/vm addresses and VM 120's state must not move.
# Every resource is gated on var.youtrack_firewall_stage by for_each:
#   0 = nothing (rollback)   1 = the VM's ipset, options and rules (the default)
# pve's datacenter and node firewalls are NOT managed here (see gitlab_runner_firewall.tf).
# No egress ACCEPT to the docker host (.111), link-local is dropped, and there is no
# 9100 ingress until the backup phase lands.
# scripts/test_youtrack_tofu_shape.py pins the names, options, rule cells and gating.

variable "youtrack_firewall_stage" {
  description = "YouTrack VM firewall stage: 0 = no firewall resources (rollback), 1 = ipset, options and rules."
  type        = number
  default     = 1

  validation {
    condition     = contains([0, 1], var.youtrack_firewall_stage)
    error_message = "youtrack_firewall_stage must be 0 or 1 (runbook: Firewall rollback)."
  }
}

resource "proxmox_virtual_environment_firewall_ipset" "youtrack_ipfilter" {
  for_each  = var.youtrack_firewall_stage >= 1 ? local.youtrack : {}
  node_name = each.value.node
  vm_id     = each.value.vm_id
  name      = "ipfilter-net0"

  cidr {
    name = split("/", each.value.ip_cidr)[0]
  }

  depends_on = [module.youtrack]
}

resource "proxmox_virtual_environment_firewall_options" "youtrack" {
  for_each      = var.youtrack_firewall_stage >= 1 ? local.youtrack : {}
  node_name     = each.value.node
  vm_id         = each.value.vm_id
  enabled       = true
  input_policy  = "DROP"
  output_policy = "ACCEPT"
  macfilter     = true
  ipfilter      = true
  radv          = false
  dhcp          = false
  ndp           = false

  depends_on = [proxmox_virtual_environment_firewall_ipset.youtrack_ipfilter]
}

resource "proxmox_virtual_environment_firewall_rules" "youtrack" {
  for_each  = var.youtrack_firewall_stage >= 1 ? local.youtrack : {}
  node_name = each.value.node
  vm_id     = each.value.vm_id

  # Egress: DNS to the router first, then drop the LAN, link-local, tailnet, multicast, broadcast, IPv6.
  rule {
    type    = "out"
    action  = "ACCEPT"
    proto   = "udp"
    dest    = local.net.gateway
    dport   = "53"
    comment = "dns udp to router"
  }
  rule {
    type    = "out"
    action  = "ACCEPT"
    proto   = "tcp"
    dest    = local.net.gateway
    dport   = "53"
    comment = "dns tcp to router"
  }
  rule {
    type    = "out"
    action  = "DROP"
    dest    = "10.0.0.0/8"
    comment = "rfc1918"
  }
  rule {
    type    = "out"
    action  = "DROP"
    dest    = "172.16.0.0/12"
    comment = "rfc1918"
  }
  rule {
    type    = "out"
    action  = "DROP"
    dest    = "192.168.0.0/16"
    comment = "rfc1918"
  }
  rule {
    type    = "out"
    action  = "DROP"
    dest    = "169.254.0.0/16"
    comment = "link-local"
  }
  rule {
    type    = "out"
    action  = "DROP"
    dest    = "100.64.0.0/10"
    comment = "tailnet cgnat"
  }
  rule {
    type    = "out"
    action  = "DROP"
    dest    = "224.0.0.0/4"
    comment = "multicast"
  }
  rule {
    type    = "out"
    action  = "DROP"
    dest    = "255.255.255.255"
    comment = "broadcast"
  }
  rule {
    type    = "out"
    action  = "DROP"
    dest    = "::/0"
    comment = "all ipv6"
  }

  # Ingress: SSH from the LAN; YouTrack's port from Traefik on CT 111 only.
  rule {
    type    = "in"
    action  = "ACCEPT"
    proto   = "tcp"
    source  = "192.168.1.0/24"
    dport   = "22"
    comment = "ssh from lan"
  }
  rule {
    type    = "in"
    action  = "ACCEPT"
    proto   = "tcp"
    source  = split("/", local.net.docker_host_cidr)[0]
    dport   = "8080"
    comment = "youtrack from traefik on ct 111"
  }

  depends_on = [proxmox_virtual_environment_firewall_options.youtrack]
}
