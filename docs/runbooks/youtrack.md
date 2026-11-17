# Runbook: YouTrack (VM 112)

Operator runbook for the YouTrack server on VM 112 (`youtrack-pve`,
`192.168.1.112`). Sections are filled in as the plan's steps land; a section
whose body says "not yet written" belongs to a later step.

## Table of contents

- [Architecture and gates](#architecture-and-gates)
- [First install](#first-install)
- [Upgrade](#upgrade)
- [Restore](#restore)
- [Token rotation](#token-rotation)
- [Add a project](#add-a-project)
- [Break-glass](#break-glass)
- [Firewall rollback](#firewall-rollback)
- [Troubleshooting](#troubleshooting)
- [Go-live checklist](#go-live-checklist)

## Architecture and gates

YouTrack runs as the official Docker image on VM 112 (`192.168.1.112`), behind
the existing Traefik on CT 111 at `https://youtrack.yoonnation.com`. It is never
directly reachable from the internet. VM 112 can reach the internet but no LAN
host except the router's DNS; CT 111 polls it, so VM 112 holds no monitoring
credential.

`just play-youtrack` is ungated while the instance is under evaluation. It
becomes gated after go-live: from then on it is operator-run only.

## First install

Operator-run, in this order:

1. `just apply` (the plan must show only VM 112, its ipset, options and rules).
2. `just gen-inventory`, then commit `ansible/inventory/hosts.yml`.
3. `just play-youtrack`, then `just play-youtrack` again: the second run must
   report `changed=0`.
4. `ssh user@192.168.1.112` works by key; a password login is refused.

The CT 111 route, split DNS, wizard, identity and bootstrap steps are not yet
written (Steps 3-5).

## Upgrade

Not yet written (Step 2 and Step 9).

## Restore

Not yet written (Step 9).

## Token rotation

Not yet written (Step 9).

## Add a project

Not yet written (Step 9).

## Break-glass

Not yet written (Step 4).

## Firewall rollback

Stop YouTrack first, because stage 0 removes all filtering. Then set
`youtrack_firewall_stage` to `0` and apply. Rolling forward again is stage 1.

## Troubleshooting

Not yet written (Step 9).

## Go-live checklist

Not yet written (Step 9).
