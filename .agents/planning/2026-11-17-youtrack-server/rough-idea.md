# YouTrack Server on the Proxmox homelab

## Rough idea (as given, 2026-11-17)

> Deploy the self-hosted free tier (<=10 users) of JetBrains YouTrack Server on
> VM 112 (192.168.1.112) behind Traefik for evaluation as a homelab project
> manager (with Epics, Knowledge Base, GitLab linking, and API/MCP agent
> access). It is being evaluated but should be ready to seamlessly transition
> to being used live for a small team of 2

## Parameters

- **project_name:** `2026-11-17-youtrack-server` (generated; not supplied)
- **project_dir:** `.agents/planning/2026-11-17-youtrack-server` (default)
- **branch:** `youtrack-eval`

## Facts read from the repo at acquisition time

- vmid 112 / `192.168.1.112` appears nowhere in `tofu/`, `ansible/`,
  `packer/` or `docs/` yet. Existing convention is vmid = last IP octet
  (`tofu/locals.tf`: plex 110, docker_host 111, gitlab runner 120).
