variable "container_id" {
  type        = number
  description = "PVE VM-ID of the container. Its NIC also needs firewall=1 (lxc_service `firewall = true`)."
}

variable "node" {
  type    = string
  default = "pve"
}

variable "ipv4" {
  type        = string
  description = "The container's own IPv4 address, no mask. The only source address (and ARP sender) it may use."

  validation {
    condition     = can(cidrhost("${var.ipv4}/32", 0))
    error_message = "ipv4 must be a bare IPv4 address, e.g. 192.168.1.110."
  }
}

# Every field is required on purpose: PVE reads an empty source/dest as "anywhere".
variable "allow_in" {
  type = list(object({
    comment = string
    proto   = string
    dport   = string
    source  = string
  }))
  description = "Inbound ACCEPT rules. Everything else inbound is dropped."

  validation {
    condition     = alltrue([for r in var.allow_in : can(cidrhost(strcontains(r.source, "/") ? r.source : "${r.source}/32", 0)) && r.proto != "" && r.dport != ""])
    error_message = "Every allow_in rule needs a proto, a dport and an IPv4 source (address or CIDR; 0.0.0.0/0 for anywhere)."
  }
}

variable "allow_out" {
  type = list(object({
    comment = string
    proto   = string
    dport   = string
    dest    = string
  }))
  default     = []
  description = "Outbound ACCEPT rules, placed before the LAN drops. The IPv4 internet needs none: output_policy is ACCEPT."

  validation {
    condition     = alltrue([for r in var.allow_out : can(cidrhost(strcontains(r.dest, "/") ? r.dest : "${r.dest}/32", 0)) && r.proto != "" && r.dport != ""])
    error_message = "Every allow_out rule needs a proto, a dport and an IPv4 dest (address or CIDR)."
  }
}
