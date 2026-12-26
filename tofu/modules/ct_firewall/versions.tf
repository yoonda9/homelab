terraform {
  required_version = ">= 1.6.0"
  required_providers {
    proxmox = {
      source = "bpg/proxmox"
      # Same floor as the root module and lxc_service.
      version = ">= 0.108.0"
    }
  }
}
