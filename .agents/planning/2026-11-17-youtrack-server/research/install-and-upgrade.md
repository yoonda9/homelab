# YouTrack Server: install, first-run configuration and upgrade

Researched 2026-11-17. Sources: the YouTrack Server **2026.2** docs (per-page "last modified" dates are given inline), the Docker Hub tag API, the JetBrains release API, and the published image config and entrypoint script of `jetbrains/youtrack:2026.2.19840`, read from the registry.

## Summary

YouTrack Server is now **distributed only as a Docker image**. The last ZIP build was 2025.1, and 2025.2 onward ships only `jetbrains/youtrack` (Linux) and `jetbrains/youtrack-windows` images. The real choice for VM 112 is therefore "Docker (supported)" vs "an unsupported bare-JVM extraction", not Docker vs ZIP.

Key facts:
- **Current build:** `2026.2.19840`, pushed to Docker Hub 2026-11-16.
- **Tags:** the format is `YYYY.N.BUILD`. **There is no `latest` tag** and no floating `2026.2` tag, so pin the full build tag, ideally with its digest.
- **Image:** runs as **13001:13001** and listens on **8080**. It needs four host directories (`data`, `conf`, `logs`, `backups`) mapped to `/opt/youtrack/*`, owned by 13001 with mode 750.
- **Runtime:** bundles Amazon Corretto 21 on Amazon Linux 2023. The database is the embedded Xodus store, with **no external DB**.
- **First start:** runs a browser wizard guarded by a one-time `wizard_token` printed in the container log. The non-interactive `configure` command can set `--base-url` (and JVM `-J` options) beforehand.
- **Base URL is the setting to fix at evaluation time.** It *can* be changed later with `configure`, but it is baked into Hub's registered base URLs, GitLab webhooks, OAuth/MCP client registrations and every link already sent.
- **Upgrades:** in place, by recreating the container on a new tag with the same volumes. Upgrades are **forward-only** (no downgrade; restore = reinstall the old version + backup through the wizard). Take an in-app backup first.
- **Monitoring:** the image has **no HEALTHCHECK** and the docs define no health endpoint. Monitoring is documented via `jmx_exporter` on :9404 or the authenticated `/api/admin/telemetry`.

```mermaid
flowchart TD
    subgraph FirstRun["First run (once, during evaluation; becomes the live install)"]
        A["Ansible: mkdir data, conf, logs, backups<br/>mode 750, owner 13001:13001"] --> B["docker run --rm ... configure<br/>--base-url=https://youtrack.DOMAIN"]
        B --> C["Start container from pinned tag<br/>-p 8080:8080, 4 bind mounts"]
        C --> D["docker logs: wizard URL<br/>...//?wizard_token=XXXX"]
        D --> E["Browser via Traefik hostname:<br/>Set up > Confirm Settings (Base URL, port 8080)"]
        E --> F["Configure Access: admin password,<br/>untick guest login"]
        F --> G["Confirm License: switch to Free Plan"]
        G --> H["Admin: enable scheduled backups<br/>Server Settings > Database Backup"]
    end
    subgraph Upgrade["Upgrade (each new build)"]
        U1["In-app backup while running;<br/>copy archive off-host"] --> U2["docker exec CONTAINER stop<br/>(or docker stop -t 60)"]
        U2 --> U3["Remove container"]
        U3 --> U4["conf/youtrack.jvmoptions contains<br/>-Ddisable.configuration.wizard.on.upgrade=true (once)"]
        U4 --> U5["Run new pinned tag, same volumes and ports"]
        U5 --> U6{"Healthy?"}
        U6 -->|yes| U7["Done; bump pin in Ansible"]
        U6 -->|no| R1["Rollback: stop, clean data and conf,<br/>run OLD tag, wizard Upgrade > select backup"]
    end
    H -.-> U1
```

## B1. Current version, tag format, pinning

- **Current stable:** `2026.2.19840`.
  - Docker Hub `last_updated` is 2026-11-16T18:43Z ([tags API](https://hub.docker.com/v2/repositories/jetbrains/youtrack/tags/?page_size=40&ordering=last_updated), [tags page](https://hub.docker.com/r/jetbrains/youtrack/tags)).
  - The JetBrains release API lists it as release `2026.2` build `19840` dated **2026-11-17**, with `imagelinux` link `jetbrains/youtrack:2026.2.19840` and digest `sha256:3415da5636d31531cb6878306aabb2ecd11a922d5c2f3c3188ac77095a22498a` ([release API, code YTD](https://data.services.jetbrains.com/products/releases?code=YTD&type=release&max=6)).
  - The previous build is `2026.2.19766` (2026-11-09).
- **Tag format:** `<year>.<major>.<build>`, e.g. `2026.2.19840`, `2026.1.14165`, `2025.3.172487`. The docs say to "replace the `<version>` variable with the full version number of a YouTrack build" ([Installation](https://www.jetbrains.com/help/youtrack/server/youtrack-docker-installation.html), 17 Sep 2026).
- **No `latest` tag.** The Docker Hub API returns `404 tag 'latest' not found`, and the same for `2026.2`, `2026` and `stable` (queried 2026-11-17). The docs' own recovery example uses `jetbrains/youtrack:latest`, which will not pull.
- **Architectures:** a multi-arch index for `amd64` and `arm64`. The docs warn that ARM "is not fully guaranteed to function properly" ([Supported Environments](https://www.jetbrains.com/help/youtrack/server/youtrack-supported-environments.html), 12 Mar 2026). Use amd64.
- **Recommendation:** pin `jetbrains/youtrack:2026.2.19840@sha256:3415da5636d31531cb6878306aabb2ecd11a922d5c2f3c3188ac77095a22498a` in an Ansible var. Bump it deliberately; never float.

## B2. Official Docker run: paths, uid, port, ownership

From [Installation](https://www.jetbrains.com/help/youtrack/server/youtrack-docker-installation.html) (2026.2, 17 Sep 2026):

| Host dir | Container path | Purpose |
|---|---|---|
| data | `/opt/youtrack/data` | Database; "For a new installation, this directory must be empty." |
| conf | `/opt/youtrack/conf` | Environment settings, JVM options (`youtrack.jvmoptions`), integration settings |
| logs | `/opt/youtrack/logs` | Logs |
| backups | `/opt/youtrack/backups` | In-app database backups |

- **uid:gid:** "YouTrack uses the non-root account `13001:13001`." The docs' commands are `mkdir -p -m 750 ...` then `chown -R 13001:13001 ...`. The image itself does `groupadd -r -g 13001 jetbrains && useradd -r -g jetbrains -u 13001 jetbrains` and `USER jetbrains` ([image layers, 2026.2.19840](https://hub.docker.com/layers/jetbrains/youtrack/2026.2.19840/images/sha256-4cfddc924ebad35864afc9fc003e5410c3c74755491689fe7e8a3ca0f4db8916)). The uid needn't exist on the host.
- **Port:** "The YouTrack service starts on `{0.0.0.0:8080}` inside the Docker container". Use 8080 behind a reverse proxy; 8443 is only for built-in TLS. The image `EXPOSE`s only `8080/tcp`.
- **Run command (docs):** `docker run -it --name <name> -v <data>:/opt/youtrack/data -v <conf>:/opt/youtrack/conf -v <logs>:/opt/youtrack/logs -v <backups>:/opt/youtrack/backups -p <host port>:8080 jetbrains/youtrack:<version>`.
- **Image facts** (read from the registry config of `2026.2.19840`, amd64, image created 2026-11-16):
  - `Entrypoint ["/bin/bash","/run.sh"]` and `VOLUME` for the four paths.
  - **`Healthcheck: none`** and no `StopSignal` override.
  - `/opt/youtrack/temp` exists but is **not** a volume; it is ephemeral.
  - OCR data is baked in (`JETBRAINS_YOUTRACK_OCR_ENABLED=true`).
- **Entrypoint commands** (`run.sh` help text): `run` (the default), `configure <args>`, `configure-next-start --J<opt>`, `help`, `bash`, `java`. There is also `--allow.configure.and.run<...> <args>`, which applies `configure` and then runs in one container. `configure` refuses `--data-dir/--logs-dir/--backups-dir/--temp-dir`: "Data directory inside container is /opt/youtrack/data, it could not be changed".
- **Stopping safely:** "We do not recommend using the standard command `docker stop`", because its default 10 s before SIGKILL "may lead to data corruption". Use `docker exec <id> stop`, `docker kill --signal=SIGTERM`, or `docker stop -t 60` ([Stop and Restart YouTrack](https://www.jetbrains.com/help/youtrack/server/stop-and-start-youtrack.html), 7 Nov 2025).
  - The Compose equivalent is `stop_grace_period: 60s`, as in JetBrains' Traefik KB example ([SUPPORT-A-4619](https://youtrack.jetbrains.com/articles/SUPPORT-A-4619), updated 2026-08-20).
  - The documented systemd unit uses `--stop-timeout 60` and `ExecStop=/usr/bin/docker exec %n stop`.
- **As a service:** the docs prefer Docker's `--restart unless-stopped`, and also give a `docker.youtrack.service` systemd unit ([Run Docker Container as a Service](https://www.jetbrains.com/help/youtrack/server/run-docker-container-as-service.html), 24 Apr 2026). Either works with Ansible. Note that the unit's `ExecStartPre=docker pull jetbrains/youtrack:<version>` is harmless with a pinned tag.
- **Storage:** "Your YouTrack database must use a storage solution that is directly attached to a single server ... Distributed file system protocols like NFS are not supported" ([Supported Environments](https://www.jetbrains.com/help/youtrack/server/youtrack-supported-environments.html); [Database Backup](https://www.jetbrains.com/help/youtrack/server/back-up-the-database.html), 23 Jul 2026). VM 112's local virtual disk is fine; NFS or bind mounts of NAS shares are not.

Illustrative Compose service for VM 112. `<root>` is a placeholder and the host path is a decision.

```yaml
services:
  youtrack:
    image: jetbrains/youtrack:2026.2.19840@sha256:3415da5636d31531cb6878306aabb2ecd11a922d5c2f3c3188ac77095a22498a
    container_name: youtrack
    restart: unless-stopped
    stop_grace_period: 60s
    ports:
      - "8080:8080"           # Traefik on 192.168.1.111 connects here; firewall to .111 only (see reverse-proxy.md)
    volumes:
      - <root>/data:/opt/youtrack/data
      - <root>/conf:/opt/youtrack/conf
      - <root>/logs:/opt/youtrack/logs
      - <root>/backups:/opt/youtrack/backups
```

## B3. First-run configuration

### Wizard and token

- On first run "the YouTrack service starts with a web-based Configuration Wizard ... secured with a one-time access token, which you need to copy from the log output from Docker", e.g. `http://<host>:<port>//?wizard_token=FOT8QIzHuktzvxtiT1Ax` ([Installation](https://www.jetbrains.com/help/youtrack/server/youtrack-docker-installation.html)). With `-d`, read it from `docker logs youtrack`.
- The docs don't say where the token is stored on disk. A third-party guide names `/opt/youtrack/conf/internal/services/configurationWizard/wizard_token.txt` ([websoft9](https://support.websoft9.com/en/docs/youtrack)). **Unverified.**
- Wizard steps:
  - **Set up**
  - **Confirm Settings:** HTTP/HTTPS, **Base URL** ("the port in this URL must match the host-side port"; behind Traefik there's no port), **Application Listen Port** (container side, 8080), Language, Advanced (data/backup/logs/temp locations), and "Send usage statistics anonymously" (on by default)
  - **Configure Access:** `admin` password, optional "Create Admin Username", "Enable login as guest"
  - **Confirm License**
  - **Finish**

### Non-interactive `configure`

- `docker run --rm -it -v <conf>:/opt/youtrack/conf jetbrains/youtrack:<version> configure --base-url <url> [--listen-port <port>]` ([Change the Base URL or Listen Port](https://www.jetbrains.com/help/youtrack/server/change-base-url-listen-port.html), 27 Oct 2026). The conf mount path must be the same as the main container's.
- **JVM options** take the `-J` prefix and persist to `conf/youtrack.jvmoptions`. Examples: `configure -J-Xmx1024m -J-XX:+HeapDumpOnOutOfMemoryError`; remove with `-J+<opt>`. One-shot options use `configure-next-start --J<opt>` ([Configure JVM Options](https://www.jetbrains.com/help/youtrack/server/configure-jvm-options.html), 7 Nov 2025).
- JetBrains' Traefik KB runs `configure --base-url=https://youtrack.example.com` **before** the first `up` ([SUPPORT-A-4619](https://youtrack.jetbrains.com/articles/SUPPORT-A-4619)). That is the order to copy: the wizard then shows the right base URL.

### Skipping the wizard

- **Clean install:** the image's own help text says "Run 'configure' command with argument '-J-Ddisable.configuration.wizard.on.clean.install=true' in order to disable Configuration Wizard. In that case (no Wizard), please set parameter base-url" (`run.sh` in the 2026.2.19840 image). It isn't in the docs' parameter reference, and **how the admin password/license are set without the wizard is Unverified**. The docs' `jetbrains.youtrack.admin.restore` "Restores the password ... to the default value `admin`" ([Configuration Parameters](https://www.jetbrains.com/help/youtrack/server/youtrack-java-start-parameters.html)), which hints at the default but doesn't confirm it.
- **Upgrades:** `-Ddisable.configuration.wizard.on.upgrade=true` is documented ([Upgrade](https://www.jetbrains.com/help/youtrack/server/upgrade-with-docker-image.html), 23 Jul 2026).
- **Restoring from a backup archive needs the wizard UI.** JetBrains support (2025-08-21): "If you have an archive to restore data from, the recommended approach is using the web UI and selecting the backup archive via the Upgrade option." See the [forum thread](https://youtrack-support.jetbrains.com/hc/en-us/community/posts/28764656526098). So one manual wizard pass at first install costs nothing extra in automation terms.

### Settings to fix at first configure

| Setting | Changeable later? | Why it matters for eval → live |
|---|---|---|
| **Base URL** (scheme + hostname, no port, no context path) | Technically yes: stop, then `configure --base-url`, then start ([Change the Base URL](https://www.jetbrains.com/help/youtrack/server/change-base-url-listen-port.html)) | It is used "for constructing links in notifications, reports, and RSS feeds" ([Server Configuration](https://www.jetbrains.com/help/youtrack/server/server-configuration-settings.html)). After a change you must clean Hub's registered "Base URLs" list ([Safeguard Your Installation](https://www.jetbrains.com/help/youtrack/server/secure-your-installation.html), 27 Oct 2026). GitLab webhooks are created against it ([GitLab Integration](https://www.jetbrains.com/help/youtrack/server/integration-with-gitlab.html)), and MCP clients address `<base-url>/mcp` ([MCP Server](https://www.jetbrains.com/help/youtrack/server/model-context-protocol-server.html)). OAuth redirect registrations and already-sent links are breakage I'd expect but haven't confirmed. **Treat it as fixed.** |
| Host data paths | Yes (stop, move, re-map; [Change Database Location](https://www.jetbrains.com/help/youtrack/server/changing-database-location.html)) | Choose the final disk/path now; no NFS |
| Image version | Forward only | No downgrade (see B5) |
| License plan | Yes | Use the Free Plan, not a trial (see licensing-free-tier.md) |
| Admin username, guest login, usage stats | Yes, via UI | Low risk |
| JVM heap, listen port | Yes, via `configure` | Low risk |
| HTTP vs built-in TLS | Yes ([Switch Between Third-party Proxy and Built-in TLS](https://www.jetbrains.com/help/youtrack/server/switch-between-third-party-proxy-and-built-in-tls.html)) | Stay on HTTP:8080 behind Traefik |

## B4. System requirements and sizing (≤10 users)

- **CPU:** "at least two available processors" ([Supported Environments](https://www.jetbrains.com/help/youtrack/server/youtrack-supported-environments.html)).
- **RAM:** "YouTrack requires 1.5 GB minimum RAM". Max heap must be at least 1024m and max Metaspace at least 250m. The defaults are `-Xmx1024m` and `-XX:MaxMetaspaceSize=350m` ([Configure JVM Options](https://www.jetbrains.com/help/youtrack/server/configure-jvm-options.html)).
  - *Smart Memory Management:* on restart, if the database (excluding BLOBs) exceeds the heap, the heap grows by 250 MB, up to 80% of the memory available to the application.
  - *My sizing for VM 112:* 2 vCPU and **4 GB RAM** (default heap + metaspace + OS + Docker, with headroom for the auto-grow). This is an estimate, not a JetBrains figure.
- **Disk:**
  - The docs say "1 GB of disk space to store approximately 5,000 issues", and attachments dominate.
  - The image is ~2.23 GB *compressed* for amd64 (2,226,190,797 bytes per the [release API](https://data.services.jetbrains.com/products/releases?code=YTD&type=release&max=6)). The uncompressed size is **Unverified**, and an upgrade briefly holds two images.
  - Backups are full snapshots including attachments, multiplied by the rotation count ([Database Backup](https://www.jetbrains.com/help/youtrack/server/back-up-the-database.html)).
  - *Estimate:* a 32–40 GB virtual disk is ample for a 2-person team.
- **Bundled JDK:** "A compatible version of the JRE is bundled". The 2026.2.19840 image installs **Amazon Corretto 21.0.13.0.11** on an **Amazon Linux 2023** base (image history, [layers](https://hub.docker.com/layers/jetbrains/youtrack/2026.2.19840/images/sha256-4cfddc924ebad35864afc9fc003e5410c3c74755491689fe7e8a3ca0f4db8916)). Nothing Java-related is needed on Ubuntu 26.04 beyond Docker.
- **Database:** "YouTrack uses its own in-process database, no dedicated database server is required" ([Database Backup](https://www.jetbrains.com/help/youtrack/server/back-up-the-database.html)). The monitoring docs name it the **Xodus** environment ([Monitor YouTrack Performance](https://www.jetbrains.com/help/youtrack/server/monitor-youtrack-performance.html), 17 Sep 2026). Hub (auth/user management) is built in and has its own DB under `data/hub` ([Change Database Location](https://www.jetbrains.com/help/youtrack/server/changing-database-location.html)).
- **Docker resources:** "By default, new Docker containers are allocated minimal resources" ([Installation](https://www.jetbrains.com/help/youtrack/server/youtrack-docker-installation.html)). That applies to Docker Desktop VMs; on a dedicated VM the container sees the whole VM unless limits are set.

## B5. Upgrade procedure, backups, downgrades, cadence

### Procedure

From [Upgrade](https://www.jetbrains.com/help/youtrack/server/upgrade-with-docker-image.html), 23 Jul 2026:

1. Create a backup "while your existing YouTrack installation is running", and copy it off-host.
2. Run `docker exec <id> stop`.
3. Run `docker rm <id>`.
4. Make sure `-Ddisable.configuration.wizard.on.upgrade=true` is in `youtrack.jvmoptions`. You only add it once.
5. `docker run` the new tag "with the same ... volumes and port mappings". For Ansible/Compose, that means changing the pinned tag and recreating.

The docs also say to "Verify that your YouTrack license supports the upgrade". The free plan includes "all generally available updates and upgrades" ([Agreement v16.0](https://www.jetbrains.com/legal/docs/youtrack/subscription/) §3(a)(ii)).

### Downgrades: not possible

- "YouTrack Server does not provide forward database compatibility ... you cannot revert to a previous version and continue to use the database that was processed during the upgrade" ([Upgrade](https://www.jetbrains.com/help/youtrack/server/upgrade-with-docker-image.html)).
- To roll back: stop, clean `data` and `conf`, put the pre-upgrade backup in `backups` (readable by 13001), run the **old** tag, and choose wizard **Upgrade > select backup**. "The version of the backup file should be the same or earlier than the version of YouTrack to which you restore" ([Restore a YouTrack Installation](https://www.jetbrains.com/help/youtrack/server/restore-docker-image-installation.html), 23 Jul 2026).

### Backups (in-app)

- *Administration > Server Settings > Database Backup*: on demand or on a cron schedule. The scheduler is **Quartz, 6 fields, Sunday = 1**.
- Rotation count is configurable, and archives are TAR.GZ or ZIP (ZIP is capped at 2 GB).
- During a backup the built-in Hub DB goes read-only and most admin settings are read-only. A backup can't be cancelled.
- Source: [Database Backup](https://www.jetbrains.com/help/youtrack/server/back-up-the-database.html).
- Backups land in `/opt/youtrack/backups`. Shipping them off-host is our job.
- Whether a cold copy of `data/` taken with the container stopped is a valid backup is **Unverified**. JetBrains documents only the archive path.

### Major-version path

| From | To |
|---|---|
| 2024.x | 2025.1 or 2025.2, then 2025.3 |
| 2025.3 | 2026.x |

Dashboard migration code was removed in 2025.3 ([Upgrade](https://www.jetbrains.com/help/youtrack/server/upgrade-with-docker-image.html)). A fresh 2026.2 install has no legacy constraints. Re-read the table at each major.

### Cadence

From the [JetBrains release API](https://data.services.jetbrains.com/products/releases?code=YTD&type=release):

| Major | First build | Builds so far |
|---|---|---|
| 2025.1 | 2025-02-18 | 15 |
| 2025.2 | 2025-07-08 | 13 |
| 2025.3 | 2025-10-28 | 29 |
| 2026.1 | 2026-03-31 | 19 |
| 2026.2 | 2026-06-23 | 19 (to 2026-11-17) |

So there is a new major roughly every 3–5 months, and bug-fix builds every 1–3 weeks. Older majors keep getting builds (2025.3.172487 and 2026.1.14165 both shipped 2026-10-28). YouTrack also checks for updates daily and shows them in *Server Configuration > Update Info* ([Server Configuration](https://www.jetbrains.com/help/youtrack/server/server-configuration-settings.html)).

## B6. ZIP / bare-JVM install as an alternative

- **ZIP is discontinued.**
  - JetBrains docs (2025.3, 7 Nov 2025): "Starting from the 2025.1 release, YouTrack is no longer distributed as a ZIP installation package. Server installations and upgrades are now supported only through Docker." Existing ZIP users are told to back up and upgrade via the Docker image ([ZIP Distribution, 2025.3](https://www.jetbrains.com/help/youtrack/server/2025.3/youtrack-zip.html)).
  - The release API shows the precise boundary. **Every 2025.1 build still had a `zip` download** (last: `youtrack-2025.1.148120.zip`, 2026-06-04). **From 2025.2 onward only `imagelinux`/`imagewin`** exist ([release API, 2025.1](https://data.services.jetbrains.com/products/releases?code=YTD&type=release&majorVersion=2025.1)).
  - JetBrains support said the same in Feb 2025 ([forum](https://youtrack-support.jetbrains.com/hc/en-us/community/posts/24777712206098)).
- **Historic systemd for ZIP:** JetBrains never documented a unit. Support "recommend[ed] using JAR or Docker versions in case you want to start YouTrack as a service"; a community unit used `youtrack.sh start --no-browser` ([forum](https://youtrack-support.jetbrains.com/hc/en-us/community/posts/4408147194258/comments/4437294877458)).
- **"Bare JVM from the image"** is technically possible but unsupported. The image's entrypoint just runs `./bin/youtrack.sh run` from `/opt/youtrack`, so one could extract that tree and run it under systemd with Corretto 21. But the build step rewrites `installation.xml` from `<type>ZIP</type>` to `<type>DOCKER</type>` (image history), nothing documents running it this way, and every upgrade would mean re-extracting. **Unverified / not recommended.**

| | Docker (official image) | ZIP 2025.1 (last available) | Bare JVM extracted from image |
|---|---|---|---|
| Vendor support | Yes, the only supported path | Frozen at 2025.1; upgrades only via Docker + backup restore | None |
| Eval → live without rebuild | Yes | **No**: leaving 2025.1 forces a backup/wizard migration to Docker | Fragile: each upgrade is a manual re-extract |
| Upgrade mechanics | Change tag, recreate container | n/a after 2025.1 | Unknown |
| Host footprint | Docker Engine + a ~2.2 GB compressed image | JRE bundled in the ZIP | Corretto 21 + tree |
| Firewalling | Published ports bypass ufw; needs the DOCKER-USER chain or the Proxmox firewall (see reverse-proxy.md) | Plain host firewall | Plain host firewall |
| Process model | systemd → dockerd → container (`docker exec stop` for a graceful stop) | systemd → `youtrack.sh` | systemd → `youtrack.sh` |

**Verdict:** Docker. The ZIP route can't satisfy the "no rebuild/data migration" constraint, and the bare-JVM route has no support.

## B7. Health/readiness endpoints and logging

- **No container HEALTHCHECK** in the image (registry config), and **no documented unauthenticated health endpoint**.
- **Documented monitoring options** ([Monitor YouTrack Performance](https://www.jetbrains.com/help/youtrack/server/monitor-youtrack-performance.html), 17 Sep 2026):
  - **jmx_exporter Java agent:** add `-javaagent:/opt/youtrack/prometheus/jmx_prometheus_javaagent.jar=9404:/opt/youtrack/prometheus/jmx_exporter.yml` to JVM options, mount `/opt/youtrack/prometheus`, publish 9404, then scrape `http://<host>:9404/metrics`. The page ships a Xodus/YouTrack/JVM rule set and Grafana dashboard **25479**.
  - **REST telemetry:** `GET <base-url>/api/admin/telemetry?fields=...` with a permanent token holding *Low-level Admin Read*. Fields include `uptime`, `databaseSize`, `pendingAsyncJobs`, `onlineUsers(users)`.
- **Liveness probe for blackbox:** `GET <base-url>/api/config?fields=version,build`. JetBrains support suggested this endpoint for version checks ([forum](https://youtrack-support.jetbrains.com/hc/en-us/community/posts/206576925/comments/205644385)). Unauthenticated, it returned `200 {"build":"4447","version":"2026.4",...}` on JetBrains' own instance (youtrack.jetbrains.com, a newer internal build) on 2026-11-17. **Unverified on Server 2026.2:** confirm it is unauthenticated on VM 112 before wiring a blackbox module. Also unknown is what it returns while the app is starting or the wizard is up.
- **Logs:**
  - The container's stdout carries startup output, including the wizard URL.
  - Files go to `/opt/youtrack/logs`: `youtrack.log` and Hub's `ring.log` ([Hub Integration](https://www.jetbrains.com/help/youtrack/server/hub-integration.html)), plus `security.log` (security events) and `hub-login.log` (logins) ([Safeguard Your Installation](https://www.jetbrains.com/help/youtrack/server/secure-your-installation.html)).
  - DEBUG/TRACE categories can be enabled at runtime under *Global Settings > Server Configuration > Logging* ([Server Configuration](https://www.jetbrains.com/help/youtrack/server/server-configuration-settings.html)).

## Open questions / decisions for the user

1. **Version pin:** start on `2026.2.19840` (released 2026-11-16/17), or on `2026.2.19766` for a week of soak? Either way, pin tag + digest in Ansible.
2. **Host path layout on VM 112** (e.g. `/srv/youtrack/{data,conf,logs,backups}` on the VM's own disk): this path is permanent once data lands.
3. **Runtime:** confirm Docker Engine from Docker's apt repo. The ZIP option no longer exists for current versions (B6).
4. **Wizard:** accept one manual wizard pass at first install (the documented path; restore needs the wizard anyway), or test the undocumented `disable.configuration.wizard.on.clean.install` path during evaluation?
5. **Backups:** what schedule, how many to keep, and where to copy archives off-host. Should Proxmox VM backups be counted as a second layer? (Crash-consistency of a running Xodus DB in a VM snapshot is **Unverified**.)
6. **Monitoring:** add `jmx_exporter` (an extra JVM agent plus port 9404), or just a blackbox probe on `/api/config` after confirming it's unauthenticated on Server?
7. **VM sizing:** 2 vCPU / 4 GB / 32–40 GB is my estimate; please confirm or adjust.
