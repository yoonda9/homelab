# YouTrack Server: backup, restore, and getting data off VM 112

Researched 2026-11-17. Sources:
- YouTrack Server **2026.2** docs and the YouTrack Developer Portal (each page's date is given inline)
- the Proxmox VE **9.2.14** admin guide and wiki
- restic, borg and Backblaze docs
- this repo's runbooks

Pointers to earlier notes: `install-and-upgrade.md` §B5 covers backup basics (Quartz cron, rotation, TAR.GZ/ZIP, read-only during backup) and the wizard restore. §B2 covers the ban on NFS for the database. `repo-conventions.md` §8 says no backups exist in the repo yet.

## Summary

YouTrack's in-app backup is the only backup JetBrains supports. It writes a full TAR.GZ snapshot of the database "including all the attachments" into the `backups` directory. The Hub database is kept in sync with it, though the docs never say outright that it is inside the archive. Whether `conf/` is included is not documented, so back it up separately. Admins with *Low-level Admin* permissions can trigger, list and download backups through the REST API.

Restore is documented only through the Configuration Wizard (*Upgrade > select backup*). No restore start parameter exists, so a restore drill needs one manual wizard pass. It is cheap to rehearse on the licensed staging server.

Nothing JetBrains or Xodus publishes says a file-level or hypervisor snapshot of a running database is consistent. The only raw-file restore route JetBrains documents works "only ... when your configuration and data files are not corrupted". So treat Proxmox `vzdump` as a convenience layer, never the authoritative one. Note that every vzdump of VM 112 also carries the latest in-app archive.

`/tank` is a single-vdev ZFS pool on a hardware-RAID0 USB DAS. The repo's own runbook says not to keep the only copy of anything there. So `/tank` can be the on-site copy but not the last one.

**Recommendation:**
1. Daily in-app TAR.GZ.
2. A **pull** from the PVE host over SSH into `/tank`, with archive verification and a heartbeat.
3. restic from the PVE host to Backblaze B2.
4. Optionally, a weekly `vzdump` for a fast whole-VM rebuild.

That gives **RPO 24 h**, an **RTO of about 1–2 h** (an estimate) from an archive, and an alert when the newest copy is older than 26 h.

```mermaid
flowchart LR
  subgraph VM112["VM 112 · 192.168.1.112 · root disk on local-lvm"]
    YT["YouTrack container<br/>Xodus + Hub DB + attachments<br/>/opt/youtrack/data"]
    CONF["conf/<br/>youtrack.jvmoptions, base URL"]
    BK["backups/<br/>in-app TAR.GZ, keep 7"]
    YT -- "Quartz cron 0 0 2 * * ?<br/>Hub DB read-only while it runs" --> BK
  end
  subgraph PVE["Proxmox host pve"]
    PULL["systemd timer 02:30<br/>rsync over SSH, read-only key<br/>then gzip -t / tar -tzf"]
    TANK[("/tank/Server/AppData/youtrack-backups<br/>single-vdev ZFS on RAID0 USB DAS<br/>keep 30 days")]
    RS["restic backup 03:00<br/>forget --keep-daily 7 --keep-weekly 4 --keep-monthly 6 --prune"]
    VZ[("optional vzdump VM 112<br/>snapshot mode + guest-agent fsfreeze<br/>keep-last 2")]
  end
  B2[("Backblaze B2 bucket<br/>restic repo, client-side encrypted")]
  KUMA["Uptime-Kuma push monitor on CT 111<br/>alert if no push for 26 h"]
  BK --> PULL
  CONF --> PULL
  PULL --> TANK --> RS --> B2
  PULL -- "push only on verified copy" --> KUMA
  VM112 -. "whole-VM image (includes backups/)" .-> VZ
  subgraph RESTORE["Restore path (also the quarterly drill)"]
    R1["staging VM or rebuilt VM 112<br/>same or newer image tag"] --> R2["empty data/ and conf/<br/>archive into backups/, owner 13001"]
    R2 --> R3["wizard: Upgrade, select backup"]
    R3 --> R4["re-apply configure --base-url and -J options<br/>(Ansible), then smoke-check"]
  end
  TANK -. "rsync back" .-> R2
  B2 -. "restic restore" .-> R2
  VZ -. "qmrestore: whole VM" .-> R1
```

## 1. What a YouTrack backup contains

- **Database and attachments: yes.** "Each backup file contains a snapshot of your database, including all the attachments" ([Database Backup](https://www.jetbrains.com/help/youtrack/server/back-up-the-database.html), 23 Jul 2026). Every archive is a **full** snapshot. The docs describe no incremental mode.
- **Hub database: implied, not stated (Unverified).**
  - With the built-in Hub, YouTrack "automatically switches the database to read-only mode" during a backup. That "preserves the synchronization between the YouTrack and Hub databases" ([Database Backup, 2025.3](https://www.jetbrains.com/help/youtrack/server/2025.3/back-up-the-database.html), 10 Sep 2025).
  - Hub's data lives in `data/hub` (see install-and-upgrade.md §B4).
  - A restore brings the installation back "with the data from the backup file", and that is where users and logins live. No page lists the archive's members, though. **Check on the first eval backup:** `tar -tzf <archive> | head -50`.
- **`conf/` (base URL, `youtrack.jvmoptions`): not documented either way (Unverified). Back it up separately.**
  - Neither the 2026.2 backup page nor the restore page mentions `conf`.
  - The Docker restore procedure tells you to **empty** `data` and `conf` before running the wizard ([Restore a YouTrack Installation](https://www.jetbrains.com/help/youtrack/server/restore-docker-image-installation.html), 23 Jul 2026). Whatever `configure` wrote there (base URL, `-J` heap options, `-Ddisable.configuration.wizard.on.upgrade=true`) has to be re-applied after a restore.
  - Indirect evidence the wizard *can* take `conf` inside an archive: the older "Restore Without a Database Backup" procedure has you put `conf` plus `data/hub` and `data/youtrack` in one folder, compress it, and select it as the upgrade source ([Restore a ZIP Installation, 2024.3](https://www.jetbrains.com/help/youtrack/server/2024.3/restore-zip-installation.html), 09 Oct 2024).
  - Practical answer: Ansible is the source of truth for `configure` arguments, and the pull job also copies `conf/` next to the archives (it's small).
- **Not in the archive:**
  - logs (`security.log`, `hub-login.log`). Safeguard recommends copying logs to a central log server ([Safeguard Your Installation](https://www.jetbrains.com/help/youtrack/server/secure-your-installation.html), 27 Oct 2026). Optional here.
  - the Docker/compose definition, which lives in the repo.
- **Sizing:**
  - "On average, YouTrack requires 1 GB of disk space to store approximately 5,000 issues", and attachments dominate ([Supported Environments](https://www.jetbrains.com/help/youtrack/server/youtrack-supported-environments.html), 12 Mar 2026).
  - ZIP is capped at 2 GB, so use TAR.GZ ([Database Backup](https://www.jetbrains.com/help/youtrack/server/back-up-the-database.html)).
  - The Developer Portal's sample backup is 26,696,777 bytes ([BackupFile](https://www.jetbrains.com/help/youtrack/devportal/operations-api-admin-databaseBackup-backups.html), 19 Mar 2025).
  - *Estimate for 2 users:* tens to low hundreds of MB per archive in year one. On-VM space is about `filesToKeep` × archive size, plus the live DB. Read `availableDiskSpace` from the API (below).
- **Where it writes:** the *Backup Location* setting, also exposed as the `backups-dir` start parameter, default `<youtrack_home>\backups` ([Configuration Parameters](https://www.jetbrains.com/help/youtrack/server/youtrack-java-start-parameters.html), 17 Sep 2026). In Docker this is the `/opt/youtrack/backups` mount.

## 2. REST API: trigger, list, monitor

All of this is from the YouTrack Developer Portal. It requires a permanent token on an account with *Low-level Admin* permissions.

| Purpose | Request | Permission | Source |
|---|---|---|---|
| Read settings + status | `GET /api/admin/databaseBackup/settings?fields=location,filesToKeep,cronExpression,archiveFormat,isOn,availableDiskSpace,backupStatus(backupInProgress,backupError,backupCancelled)` | Low-level Admin Read | [DatabaseBackupSettings](https://www.jetbrains.com/help/youtrack/devportal/api-entity-DatabaseBackupSettings.html) (23 May 2025) |
| Start a backup now | `POST /api/admin/databaseBackup/settings` with body `{"backupStatus":{"backupInProgress":true,"stopBackup":false}}` | Low-level Admin **Write** | [Get a Database Backup](https://www.jetbrains.com/help/youtrack/devportal/api-usecase-backup.html) (10 Nov 2026) |
| List archives | `GET /api/admin/databaseBackup/backups?fields=name,size,creationDate,link,error`, newest first | Low-level Admin Read | same page |
| Download | `<base-url>/` + `link`, e.g. `backupFile/2020-05-22-13-14-07.tar.gz` | Low-level Admin Read ("any reading operation with a backup") | same page. The exact auth on the download URL is **Unverified** |

- `creationDate` is Unix ms (UTC). `notifiedUsers` lists who gets **failure** emails ([DatabaseBackupSettings](https://www.jetbrains.com/help/youtrack/devportal/api-entity-DatabaseBackupSettings.html)).
- JetBrains: "We strongly recommend that you enable regular backup ... and set up notifications should the backup fail." Recipients must be application administrators with Low-level Admin Write ([Database Backup](https://www.jetbrains.com/help/youtrack/server/back-up-the-database.html)). **This needs outbound SMTP** (see exposure-auth-mail.md §4).
- **Design implication:** a token that can *list* backups can also *download* the whole database. A dedicated bot account also costs a license seat (licensing-free-tier.md). Two consequences:
  - **Monitor staleness from the file side** (the pull job checks the newest archive's mtime and integrity), with no YouTrack token at all.
  - Use the API only for an ad-hoc "back up now" before upgrades, from an admin's own token.

## 3. Restore, and how to make it testable

**Documented Docker restore** ([Restore a YouTrack Installation](https://www.jetbrains.com/help/youtrack/server/restore-docker-image-installation.html), 23 Jul 2026):
1. Stop the service.
2. Empty `data` and `conf`.
3. Put the archive in `backups`, readable by `13001:13001` (`chown 13001:13001`, `chmod 750`).
4. Run the container with the same four mounts.
5. Open the wizard URL from the logs and choose **Upgrade**.
6. Pick the backup on *Select Upgrade Source*.
7. Confirm the data locations, then click **Upgrade**.

The archive's version must be "the same or earlier than the version of YouTrack" you restore into.

**Without the wizard: not documented.**
- The restore page describes no alternative.
- *Configuration Parameters* (17 Sep 2026) lists no restore-at-startup parameter.
- JetBrains support recommends the wizard (see install-and-upgrade.md §B3).

So every restore is one manual wizard pass using the `wizard_token` from `docker logs`. After it, re-apply `configure --base-url=https://youtrack.yoonnation.com` and the `-J` options, because `conf` was emptied. Whether the Upgrade path re-asks for the base URL is **Unverified**.

**Making it testable:**
- **Licensing:** one staging server may share the license key (licensing-free-tier.md, Agreement v16.0 §3(a)(iii)).
- **Where:** a throwaway VM built from the same template (the `dev_vm` module with a different vmid), or a second container on VM 112 with different host dirs and port.
  - VM 112's estimated 4 GB of RAM (install-and-upgrade.md §B4) is tight for two JVMs.
  - The default heap is 1024m, plus Metaspace, and Smart Memory Management can grow the heap.
  - So use a throwaway VM.
- **Isolate the staging copy's egress.** A restored DB carries the live install's SMTP credentials, GitLab VCS integration tokens and notification subscriptions. Whether it starts mailing users or talking to GitLab as soon as it boots is **Unverified**, so assume it does.
  - Block outbound traffic on the staging VM with a PVE firewall `OUT` policy (the `gitlab_runner_firewall.tf` pattern).
  - Then turn off *Email notifications* and the VCS integrations in the staging UI before allowing anything out.
- **Drill content** (my proposal):
  1. Restore from **B2** (not `/tank`). That proves the whole chain, including the restic password.
  2. Run the wizard.
  3. Log in as both users.
  4. Compare the issue count with production.
  5. Open a recent attachment.
  6. Read `GET /api/admin/telemetry?fields=databaseSize` (install-and-upgrade.md §B7).
  7. Record how long it took, which measures RTO.
- **Once before go-live, mandatory.** The same drill also resolves this note's Unverified items: what the archive contains, whether `conf` is inside, and the base-URL prompt.

## 4. Getting archives off the VM: options and their failure modes

### (a) Pull from the PVE host via rsync/SSH into `/tank`: **recommended on-site copy**

- **How:**
  - A systemd timer on `pve` runs `rsync -a` from `user@192.168.1.112:/srv/youtrack/{backups,conf}/` to `/tank/Server/AppData/youtrack-backups/`.
  - The VM-side key is restricted with `command="rrsync -ro /srv/youtrack"` in `authorized_keys`, so it can only read.
  - Don't use `--delete`. Prune on `/tank` by age, with `find -mtime +30`.
- **Why pull:** VM 112 holds no credentials for `pve`. A compromised YouTrack VM can't delete or encrypt the history on `/tank`. `pve` already has root over every guest, so adding an SSH key from it into the VM adds no new trust.
- **Failure modes:**
  - **Copying an archive mid-write.** Whether YouTrack writes to a temporary name and renames at the end is **Unverified**. Mitigations:
    - start the pull 30+ min after the cron time
    - copy only files older than 10 min
    - run `gzip -t`/`tar -tzf` on the copy and push the heartbeat only if that passes
  - **Permissions.** The docs create `backups` with mode 750 and owner 13001:13001, so the SSH user `user` can't read it. Give `user` read access with an ACL (`setfacl -R -m u:user:rX` plus a default ACL) or membership in gid 13001. The archives' own file mode is **Unverified**; measure it on the first backup.
  - **`/tank` itself.**
    - It is a single vdev on hardware RAID0 over USB, with zero redundancy. The runbook says "treat this pool as media-cache, not as the only copy of anything irreplaceable".
    - It also notes that a USB reset can **suspend the whole pool** until `zpool clear` is run ([das-zfs-migration.md](../../../../docs/runbooks/das-zfs-migration.md) §5).
    - The pull then hangs or fails. Make that loud through the heartbeat, not silent.
  - **Same building, same PSU.** `/tank` and VM 112's `local-lvm` disk sit in one chassis. Fire, theft or a power surge takes both, which is why layer (c) exists.

### (b) NFS/SMB (or virtiofs) mount used only for `backups/`: **allowed on paper, not recommended**

- **What JetBrains forbids** is the *database* on network storage: "Access to database files over the network is prohibited ... you must not use NFS to store the YouTrack database" ([Database Backup](https://www.jetbrains.com/help/youtrack/server/back-up-the-database.html), 23 Jul 2026). Supported Environments says the same about "Your YouTrack database" (12 Mar 2026). The backup location is a free path, and no page bans or endorses a network target for it. Read it as *not prohibited, not supported* (**Unverified**).
- **Failure modes specific to this homelab:**
  - **A hung mount stalls the backup.** The NFS server would export the USB pool, which can suspend (see (a)). A hard mount then blocks YouTrack's backup thread.
    - JetBrains: during a backup the Hub DB is read-only and "most settings on administrative pages are read only", and "You can't cancel the database backup once it has started" ([Database Backup](https://www.jetbrains.com/help/youtrack/server/back-up-the-database.html)).
    - A stalled write could therefore leave the instance half-frozen until restart. That's an inference, **Unverified**.
    - A soft mount instead risks silently truncated archives.
  - **Mount missing at boot.** Archives silently land on the VM's own disk under the empty mountpoint. That needs a systemd `RequiresMountsFor=` on the YouTrack unit, or a mountpoint check.
  - **uid 13001 on the share.** NFS ownership must match. SMB needs `uid=13001` mount options.
  - **Push model.** The VM gets *write* access to the copy, so a compromised VM can delete it. This is the opposite of (a).
  - **New service on the hypervisor.** No NFS or SMB server exists on `pve` today.
- **virtiofs variant (PVE 9):** shares a host directory "without using the network stack", but:
  - "If virtiofsd crashes, its mount point will hang in the VM until the VM is completely stopped"
  - "Memory related features such as live migration, snapshots, and hibernate are not available with virtiofs devices"

  Source: [Proxmox VE admin guide, qm/Virtiofs](https://pve.proxmox.com/pve-docs/chapter-qm.html), 9.2.14. Whether that breaks `vzdump` snapshot mode is **Unverified**.
- **Verdict:** (a) gets the same bytes onto `/tank` without coupling YouTrack's backup job to the USB pool's health.

### (c) restic (or borg) to `/tank` and/or offsite: **recommended offsite layer**

- **restic → Backblaze B2:**
  - restic says "the recommended way to utilize Backblaze B2 is by using its S3-compatible API" ([restic: Preparing a new repository](https://restic.readthedocs.io/en/stable/030_preparing_a_new_repo.html)). Repos are encrypted client-side.
  - Retention: `restic forget --keep-daily 7 --keep-weekly 4 --keep-monthly 6 --prune`. `--prune` "runs prune automatically if any snapshots were actually removed" ([restic: Removing snapshots](https://restic.readthedocs.io/en/stable/060_forget.html); quoted via a search snippet of that page).
  - **Cost:** B2 is $6.95/TB/month, "First 10GB storage is always free", 3× monthly egress free, and "No minimum storage duration fees" ([B2 pricing](https://www.backblaze.com/cloud-storage/pricing), no date shown). A few GB of YouTrack archives is effectively free.
- **Run restic on `pve`, over the `/tank` copy:**
  - B2 credentials then never sit on the internet-facing VM.
  - The same job can later cover other `/tank/Server/AppData` state.
  - If restic ran on VM 112, a compromised VM could delete the offsite copy. B2 application-key scoping or Object Lock might mitigate that. **Not researched; Unverified.**
- **Dedup caveat:** each archive is a fresh gzip of the whole DB, so restic's dedup between days will be weak. That's an inference, **Unverified**, and irrelevant at this size.
- **borg:** remote repos are `ssh://user@host/path`, served by `borg serve` on the remote end. The 1.4.5 docs mention no S3/B2 backend ([borg usage](https://borgbackup.readthedocs.io/en/stable/usage/general.html)). It needs a borg-capable SSH host, one more thing to run. Prefer restic.
- **Failure modes:**
  - A lost repo password means lost backups. Keep it in the Ansible vault **and** offline.
  - B2 credentials sit on `pve`.
  - A stale lock blocks `forget`.
  - Bit rot goes unnoticed without `restic check --read-data-subset=5%` on a schedule.

### (d) Proxmox `vzdump` of VM 112: **optional second layer for fast rebuilds**

- **Snapshot mode:**
  - "This mode provides the lowest operation downtime, at the cost of a small inconsistency risk." It is a "live backup, in which data blocks are copied while the VM is running."
  - With the guest agent running, PVE "calls guest-fsfreeze-freeze and guest-fsfreeze-thaw to improve consistency".
  - Sources: [PVE Backup and Restore](https://pve.proxmox.com/wiki/Backup_and_Restore) (21 May 2026) and [Qemu-guest-agent](https://pve.proxmox.com/wiki/Qemu-guest-agent) (27 Nov 2025).
  - VM 112 qualifies: `dev_vm` sets `agent { enabled = true }`, and the ubuntu26 template installs and enables `qemu-guest-agent` (`packer/seed/ubuntu26/user-data`).
- **Is that crash-consistent for Xodus? Unverified.**
  - fsfreeze gives a *filesystem*-consistent image, equivalent to a power cut after a clean fsync. It is not an *application*-quiesced one.
  - JetBrains says nothing about VM or filesystem snapshots. "The backup archive is intended for supported backup, restore, and migration scenarios" ([Database Backup](https://www.jetbrains.com/help/youtrack/server/back-up-the-database.html)).
  - The Xodus wiki describes only its own on-the-fly API backup ("Backup can be performed on-the-fly not affecting database operations"). It says nothing about copying the files of an open environment ([Xodus wiki: Backup](https://github.com/JetBrains/xodus/wiki/Backup), last edited 2 Feb 2018).
  - The Xodus README now announces a "SUNSET stage" in favour of YouTrackDB ([Xodus README](https://github.com/JetBrains/xodus)). Engine guarantees may change across YouTrack majors.
- **Why it's still useful:** the image also contains `backups/` with the last in-app archive. Schedule vzdump *after* the 02:00 in-app backup. If Xodus won't open on a restored VM, run the wizard restore from the archive inside it.
- **Stop mode** "provides the highest consistency ... at the cost of a short downtime". It does an orderly guest shutdown ([PVE Backup and Restore](https://pve.proxmox.com/wiki/Backup_and_Restore)).
  - Clean only if Docker gives the container its 60 s at guest shutdown. JetBrains warns the 10 s default "may lead to data corruption" (install-and-upgrade.md §B2).
  - How `dockerd` applies `stop_grace_period` during a host shutdown is **Unverified**.
  - It also means a nightly restart of YouTrack.
- **Storage target:**
  - `local` sits on the same disk as the VM, so it is no help against disk loss.
  - A directory storage on `/tank` inherits (a)'s RAID0/USB caveats.
  - Neither is offsite. Image size is roughly the used disk, including the ~2.2 GB compressed image layers. That's an estimate.
  - Retention via `prune-backups` (`keep-last`, `keep-daily`, …) ([PVE Backup and Restore](https://pve.proxmox.com/wiki/Backup_and_Restore)).
- **Not in the repo:** a PVE backup job is created by hand in *Datacenter > Backup*, like the other manual runbook steps.

## 5. Recommended layering for a 2-person team

| Layer | What | When | Keep | Protects against |
|---|---|---|---|---|
| L0 | In-app TAR.GZ to `backups/`. Failure email to the admin | Daily, Quartz `0 0 2 * * ?` | 7 on VM | Bad edits, bad workflow script, failed upgrade (forward-only, so it's the rollback) |
| L1 | Pull to `/tank` + `conf/`. Verify with `tar -tzf`. Heartbeat | Daily 02:30 | 30 days | VM disk loss, VM compromise, `tofu destroy` |
| L2 | restic from `pve` to B2 | Daily 03:00; `restic check` weekly | 7 daily / 4 weekly / 6 monthly | Losing the whole host or DAS; ransomware on the LAN |
| L3 (optional) | `vzdump` VM 112, snapshot mode | Weekly, after L0 | keep-last 2 | Fast whole-VM rebuild (OS, Docker, keys) without tofu + Ansible + wizard |

- **RPO 24 h.** For 12 h, use cron `0 0 2,14 * * ?`. Each run puts the Hub DB in read-only mode for the backup's duration (seconds at this size, an estimate).
- **RTO (estimates, to be measured in the drill):**
  - L3: about 15–30 min.
  - L1: about 1–2 h (rebuild VM 112 with `just apply` + `just play-youtrack`, then the wizard restore).
  - L2: L1 plus the download time.
- **Encryption:**
  - Safeguard recommends encrypted, off-site backup copies ([Safeguard Your Installation](https://www.jetbrains.com/help/youtrack/server/secure-your-installation.html)), and says the YouTrack database itself "is not encrypted".
  - restic covers L2.
  - The `/tank` copy is plaintext. Make its directory root-only (0700).
- **Stale-backup alert:**
  - The repo's Prometheus has `rule_files` but **no Alertmanager** (`prometheus.yml.j2` has no `alerting:` block), so a Prometheus rule would fire nowhere.
  - Use the existing Uptime-Kuma on CT 111. A **Push monitor** with a ~26 h heartbeat interval is fed by the L1 job only after `tar -tzf` passes, and goes DOWN when pushes stop. The push semantics come from search summaries and [uptime-kuma PR #1428](https://github.com/louislam/uptime-kuma/pull/1428); not fetched, **Unverified**, so confirm in the Uptime-Kuma UI. Whether Uptime-Kuma currently has a notification channel configured is a UI fact this repo can't show (**Unverified**).
  - L0's own failure email covers the "backup errored" case.
  - Uptime-Kuma runs on the same host, so it can't report a whole-host outage. An external dead-man's switch (e.g. healthchecks.io) would. **Not researched.**

## Open questions / decisions for the user

1. **RPO:** daily (24 h) or twice daily (12 h)?
2. **Offsite target:** is Backblaze B2 acceptable (new account, roughly $0 at this size), or is there another offsite location?
3. **Where restic runs:** on `pve` (recommended; keeps B2 credentials off the internet-facing VM) or on VM 112?
4. **On-site copy on `/tank`:** accept the RAID0/USB pool as the on-site copy, or use `pve`'s `local` disk instead (same chassis, but not USB)?
5. **vzdump layer:** add a weekly snapshot-mode job, and to which storage? Or skip it?
6. **Restore drill:** OK to run one full drill from B2 onto a throwaway, egress-blocked staging VM before go-live, and then quarterly?
7. **Alert delivery:** which Uptime-Kuma notification channel (email via the SMTP chosen in exposure-auth-mail.md, or something else)? Should an external dead-man's switch be added for whole-host outages?
8. **`conf/` handling:** confirm that Ansible re-applies `configure` after any restore, and that `conf/` is copied alongside the archives anyway.
