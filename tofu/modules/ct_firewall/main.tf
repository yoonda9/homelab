# Proxmox firewall for one service container: ipset, rules, options.
# Same policy as the VMs' (gitlab_runner_firewall.tf, youtrack_firewall.tf):
# inbound DROP, outbound ACCEPT with the private ranges dropped first.
#
# The options resource holds `enabled`, so it depends on the rules: the firewall
# switches on only once every rule exists, and off before any is removed. (The VM
# files have it the other way round, which drops all inbound for a moment.)

locals {
  # No new connection from the container to any of these. ::/0 is every IPv6
  # address: LAN hosts have public IPv6 addresses, and the prefix is not in this
  # public repo, so LAN and internet IPv6 cannot be told apart here.
  drop_out = [
    { dest = "10.0.0.0/8", comment = "rfc1918" },
    { dest = "172.16.0.0/12", comment = "rfc1918" },
    { dest = "192.168.0.0/16", comment = "rfc1918" },
    { dest = "169.254.0.0/16", comment = "link-local" },
    { dest = "100.64.0.0/10", comment = "tailnet cgnat" },
    { dest = "224.0.0.0/4", comment = "multicast" },
    { dest = "255.255.255.255", comment = "broadcast" },
    { dest = "::/0", comment = "all ipv6" },
  ]
}

resource "proxmox_virtual_environment_firewall_ipset" "ipfilter" {
  node_name    = var.node
  container_id = var.container_id
  name         = "ipfilter-net0"

  cidr {
    name = var.ipv4
  }
}

resource "proxmox_virtual_environment_firewall_rules" "this" {
  node_name    = var.node
  container_id = var.container_id

  # First match wins, so the order is: allow_out, drop_out, allow_in.
  dynamic "rule" {
    for_each = var.allow_out
    content {
      type    = "out"
      action  = "ACCEPT"
      proto   = rule.value.proto
      dest    = rule.value.dest
      dport   = rule.value.dport
      comment = rule.value.comment
    }
  }

  dynamic "rule" {
    for_each = local.drop_out
    content {
      type    = "out"
      action  = "DROP"
      dest    = rule.value.dest
      comment = rule.value.comment
    }
  }

  dynamic "rule" {
    for_each = var.allow_in
    content {
      type    = "in"
      action  = "ACCEPT"
      proto   = rule.value.proto
      source  = rule.value.source
      dport   = rule.value.dport
      comment = rule.value.comment
    }
  }

  depends_on = [proxmox_virtual_environment_firewall_ipset.ipfilter]
}

resource "proxmox_virtual_environment_firewall_options" "this" {
  node_name     = var.node
  container_id  = var.container_id
  enabled       = true
  input_policy  = "DROP"
  output_policy = "ACCEPT"
  macfilter     = true
  ipfilter      = true
  radv          = false
  dhcp          = false
  ndp           = false # no router advertisements in, so the container gets no public IPv6 address

  depends_on = [proxmox_virtual_environment_firewall_rules.this]
}
