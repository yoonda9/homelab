locals {
  # template_ids — authoritative VM-ID map for the three Packer-built
  # templates. Each key is the short-name passed to the dev_vm module's
  # `os` variable and to scripts/build_template.sh. The values are the
  # stable PVE VM-IDs reserved for this pipeline (clause #1 boundary
  # via the 9100–9102 range and the pkr- name prefix).
  template_ids = {
    ubuntu26 = 9100
    fedora   = 9101
    win11    = 9102
  }

  # service_ids — stable PVE VM-IDs for the service LXCs provisioned via the
  # lxc_service module. Plex (110) lands in Step 7; docker-host (111) in Step 3.
  service_ids = {
    plex        = 110
    docker_host = 111
  }

  # net — homelab L3 facts shared by every service CT: the gateway/bridge plus
  # the per-service static CIDRs (.110 plex, .111 docker-host).
  #
  # dns_servers is LAN-router-first with a public fallback, and must be set
  # explicitly: with no per-CT DNS the containers inherit the PVE host's
  # resolv.conf, which Tailscale owns (MagicDNS 100.100.100.100 — unroutable
  # from a non-tailnet CT). Both resolvers verified answering from CT 110 on
  # 2026-07-23. See the initialization.dns comment in
  # modules/lxc_service/main.tf.
  net = {
    gateway          = "192.168.1.1"
    bridge           = "vmbr0"
    plex_cidr        = "192.168.1.110/24"
    docker_host_cidr = "192.168.1.111/24"
    dns_servers      = ["192.168.1.1", "8.8.8.8"]
    dns_domain       = "home.arpa"
  }

  # host_gids — render/video group GIDs as they exist on `pve` (verified via
  # `getent group render video` on 2026-06-19, design §5.1). Step 7 consumes
  # these to punch GPU device GIDs 1:1 through the unprivileged Plex CT's idmap.
  host_gids = {
    render = 993
    video  = 44
  }
}

locals {
  # --- Unprivileged idmap tiling for the Plex CT (design §5.1/§5.3) ----------
  # Default unprivileged map is container 0..65535 -> host 100000..165535. To
  # let the CT open the GPU render nodes and read the DAS, each host GID in
  # local.host_gids (993 render, 44 video) is punched through 1:1. That means
  # splitting the gid map into contiguous tiles: offset tiles keep the +100000
  # shift, size-1 punch tiles map gid g -> host gid g. The tiling is GENERATED
  # by folding over the sorted GIDs, so the literals live only in host_gids —
  # add a GID there and the tiling regenerates (no hand-enumerated tiles).
  idmap_uid_offset = 100000
  idmap_id_space   = 65536

  # Host GIDs to punch, sorted ascending. Zero-pad before sort() (lexicographic)
  # so the ordering is numeric, then back to numbers.
  idmap_punch_gids = [
    for s in sort([for g in values(local.host_gids) : format("%06d", g)]) : tonumber(s)
  ]

  # For each punch GID emit the offset tile leading up to it (from the previous
  # punch's end, or 0) plus the 1:1 punch tile.
  idmap_gid_pairs = flatten([
    for i, g in local.idmap_punch_gids : [
      {
        container_id = i == 0 ? 0 : local.idmap_punch_gids[i - 1] + 1
        host_id      = local.idmap_uid_offset + (i == 0 ? 0 : local.idmap_punch_gids[i - 1] + 1)
        size         = g - (i == 0 ? 0 : local.idmap_punch_gids[i - 1] + 1)
      },
      {
        container_id = g
        host_id      = g
        size         = 1
      },
    ]
  ])

  # Trailing offset tile from the last punch's end to the top of the id space.
  idmap_gid_tail = [{
    container_id = local.idmap_punch_gids[length(local.idmap_punch_gids) - 1] + 1
    host_id      = local.idmap_uid_offset + local.idmap_punch_gids[length(local.idmap_punch_gids) - 1] + 1
    size         = local.idmap_id_space - (local.idmap_punch_gids[length(local.idmap_punch_gids) - 1] + 1)
  }]

  # Gap-free gid tiling: offset+punch pairs then the trailing offset, dropping
  # any zero-size offset tile (adjacent GIDs). Adjacency still holds when a
  # zero-size tile is dropped, so the map stays contiguous over 0..65536.
  plex_gid_maps = [
    for t in concat(local.idmap_gid_pairs, local.idmap_gid_tail) : t if t.size > 0
  ]

  # The uid map needs no punches: one full-offset tile covering the id space.
  plex_uid_maps = [{
    container_id = 0
    host_id      = local.idmap_uid_offset
    size         = local.idmap_id_space
  }]
}

locals {
  # Operator SSH keys injected into EVERY service CT's root user_account
  # (DEBUG fix 2026-06-22). Without a key — and with no root password — the CTs
  # have no root credential and Ansible's `root@<ct>` SSH login is denied. Merge
  # the explicit list var with the optional single .pub file source; both
  # default empty so a bare checkout still plans clean (file() is only called
  # when a path is actually provided).
  operator_ssh_keys = concat(
    var.operator_ssh_public_keys,
    var.operator_ssh_public_key_file != "" ? [trimspace(file(var.operator_ssh_public_key_file))] : []
  )
}

locals {
  # gitlab_runners — CI runner VMs cloned from the Packer template through
  # modules/dev_vm (gitlab-runner design §4.1). Keyed by VM name; each entry's
  # `node` is the Proxmox node it lands on (a second node also needs its own
  # template and provider — see the design's second-node caveat). Address .120
  # is static and outside the router's DHCP pool.
  gitlab_runners = {
    "gitlab-runner-pve" = {
      node      = "pve"
      vm_id     = 120
      ip_cidr   = "192.168.1.120/24"
      cores     = 8
      memory_mb = 16384
      disk_gb   = 150
    }
  }
}

locals {
  # youtrack — the YouTrack server VM, cloned from the same Packer template
  # through modules/dev_vm. Exactly one key, youtrack-pve. Address .112 is
  # static and outside the router's DHCP pool.
  youtrack = {
    "youtrack-pve" = {
      node      = "pve"
      vm_id     = 112
      ip_cidr   = "192.168.1.112/24"
      cores     = 2
      memory_mb = 4096
      disk_gb   = 40
    }
  }
}
