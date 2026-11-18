# YouTrack Server behind the existing Traefik (CT 111)

Researched 2026-11-17. Sources:
- YouTrack Server **2026.2** [Reverse Proxy Configuration](https://www.jetbrains.com/help/youtrack/server/reverse-proxy-configuration.html), last modified 27 Oct 2026.
- JetBrains Knowledge Base articles for **Traefik** ([SUPPORT-A-4619](https://youtrack.jetbrains.com/articles/SUPPORT-A-4619), updated 2026-08-20; a community contribution published by JetBrains) and **NGINX** ([SUPPORT-A-4617](https://youtrack.jetbrains.com/articles/SUPPORT-A-4617), updated 2026-10-06).
- Traefik **v3.7** reference docs.
- This repo's `ansible/roles/docker_host/templates/traefik.yml.j2` and `dynamic.yml.j2`.

## Summary

JetBrains' requirements for a TLS-terminating proxy:
- a base URL equal to the public `https://` address (no port, no context path when on a dedicated hostname)
- `Host`/`X-Forwarded-Host` set by the proxy (not passed from the client) and `X-Forwarded-Proto: https`
- HTTP/2 and TLS ≥ 1.2, plus HSTS
- **unbuffered** server-sent events on `/api/eventSourceBus` (live updates)
- **WebSockets** on `/ws` and `/debug` (Whiteboards, script debugger)
- uploads of at least 10 MB
- **`X-Frame-Options: SAMEORIGIN`, never `DENY`**: DENY "causes periodic logouts" because the built-in Hub refreshes tokens in a hidden frame

Traefik covers most of this by default. It passes `Host`, sets `X-Forwarded-*`, does WebSockets natively, streams SSE without buffering, has no request-body cap, and offers h2 over TLS. One built-in Hub on the same origin (`/hub`) means a single `Host()` router covers everything; no extra routes are needed.

**Two repo-specific findings:**
1. The shared `security-headers` middleware in `dynamic.yml.j2` sets `frameDeny: true`, which is exactly the `DENY` JetBrains warns against. YouTrack needs its own headers middleware.
2. YouTrack's GitLab integration says the install "must be accessible to inbound connections over the internet" (webhooks). That conflicts with putting YouTrack behind `internal-allowlist` like the other internal routers. Exposure is the main decision left open below.

A smaller one: Traefik v3's entrypoint `readTimeout` defaults to **60 s**, and the JetBrains KB sets `readTimeout`/`idleTimeout` to `0` on `websecure`. That entrypoint also carries public Plex, so this should be measured before it is changed globally.

Recommendation: a dedicated hostname `youtrack.<domain>` on `websecure`, using the existing `*.<domain>` wildcard cert, routed by the file provider to `http://192.168.1.112:8080`.

```mermaid
flowchart LR
    subgraph Clients
        U["Browser (LAN / Tailscale)"]
        M["MCP client / REST script<br/>Bearer token"]
        G["GitLab.com webhooks<br/>(internet)"]
    end
    subgraph CT111["CT 111 - 192.168.1.111 - Traefik v3.7"]
        EP["entrypoint websecure :443<br/>TLS le-dns-cf, *.DOMAIN, h2"]
        R["router youtrack<br/>Host(youtrack.DOMAIN)"]
        MW["middlewares:<br/>internal-allowlist, youtrack-headers<br/>(SAMEORIGIN, HSTS, XFP=https)"]
        S["service youtrack<br/>passHostHeader: true"]
    end
    subgraph VM112["VM 112 - 192.168.1.112 - Ubuntu 26.04"]
        FW["DOCKER-USER / Proxmox FW<br/>tcp/8080 from .111 only"]
        DP["docker-proxy :8080"]
        subgraph C["container jetbrains/youtrack:2026.2.x - uid 13001"]
            J["Jetty 0.0.0.0:8080<br/>/ , /api, /api/eventSourceBus (SSE),<br/>/ws, /debug (WebSocket), /hub, /mcp"]
            X[("Xodus DB<br/>/opt/youtrack/data")]
        end
    end
    U -->|"HTTPS h2"| EP
    M -->|"HTTPS /mcp, /api"| EP
    G -.->|"HTTPS webhook, needs public exposure (C6)"| EP
    EP --> R --> MW --> S
    S -->|"HTTP/1.1 to 192.168.1.112:8080<br/>Host, X-Forwarded-For/Host/Port/Proto"| FW
    FW --> DP --> J
    J --> X
```

## C1. JetBrains' official guidance for a TLS-terminating proxy

From [Reverse Proxy Configuration](https://www.jetbrains.com/help/youtrack/server/reverse-proxy-configuration.html) (2026.2, 27 Oct 2026) unless noted.

- **Base URL:** point YouTrack at the proxy's address with `configure --base-url=https://youtrack.mydomain.com[:port]`. Run it as the service user, with the container stopped. For a context path, "the base URL ... includes the context path". The Traefik KB's version is `docker compose run --rm --no-deps youtrack configure --base-url=https://youtrack.example.com` ([SUPPORT-A-4619](https://youtrack.jetbrains.com/articles/SUPPORT-A-4619)). Behind an SSL-terminating proxy the base URL "should begin with `https`" ([Configuration Parameters](https://www.jetbrains.com/help/youtrack/server/youtrack-java-start-parameters.html), 17 Sep 2026).
- **Headers:**
  - "Configure the proxy to replace client-supplied Host and X-Forwarded-Host headers ... The proxy must set these values itself and must not pass unvalidated client values through to YouTrack."
  - "Set X-Forwarded-Proto to the public protocol, such as https."
  - The page doesn't mention `X-Forwarded-For`. The NGINX KB sets `X-Forwarded-Host $http_host`, `X-Forwarded-For $proxy_add_x_forwarded_for` and `X-Forwarded-Proto $scheme` ([SUPPORT-A-4617](https://youtrack.jetbrains.com/articles/SUPPORT-A-4617)).
- **Prerequisites:**
  - TLS 1.2+ and HTTP/2 ("Most servers support it only over HTTPS").
  - HSTS on the proxy.
  - Enough concurrent connections for live updates. Too few makes "issues and boards in new tabs ... load blank or partially". NGINX's specific numbers are `worker_connections ≥ 2048` and `worker_rlimit_nofile ≥ 4096`.
  - "Restrict direct access to YouTrack so clients can't bypass the proxy."
- **Live updates (SSE):** NGINX gets a separate `location /api/eventSourceBus` with `proxy_buffering off`, `proxy_cache off`, `proxy_read_timeout 86400s`, `proxy_send_timeout 86400s`, `proxy_set_header Connection ''` and `proxy_http_version 1.1`. "Do not add a trailing slash to the `proxy_pass` address. A trailing slash can cause problems with live updates." ([SUPPORT-A-4617](https://youtrack.jetbrains.com/articles/SUPPORT-A-4617)).
- **WebSockets:** "required for Whiteboards and the remote script debugger". The paths are `/debug` (debugger) and `/debug` + `/ws` (Whiteboards); `/ws` gets 86400 s timeouts in the NGINX example ([SUPPORT-A-4617](https://youtrack.jetbrains.com/articles/SUPPORT-A-4617)).
- **Upload size:** `client_max_body_size` of at least 10 MB, which "matches the default maximum attachment size in YouTrack" (NGINX's own default is 1 MB). The in-app *Max upload file size* defaults to 10,485,760 bytes and is capped at 2 GB ([Server Configuration](https://www.jetbrains.com/help/youtrack/server/server-configuration-settings.html), 27 Oct 2026).
- **X-Frame-Options:** "All responses that contain static content from the Hub service set the value for the X-Frame-Options header to SAMEORIGIN." Preserve that value; `DENY` causes users to be "logged out periodically" ([Reverse Proxy Configuration](https://www.jetbrains.com/help/youtrack/server/reverse-proxy-configuration.html), "users logged out" troubleshooting). The Traefik KB adds: "Do not set it to `DENY`, as this can interfere with the mechanism that keeps users signed in."
- **Timeouts:** NGINX uses 86400 s read/send on the SSE and `/ws` locations. The Traefik KB sets `websecure.transport.respondingTimeouts.readTimeout: 0` and `idleTimeout: 0`: "Setting `readTimeout` and `idleTimeout` to `0` keeps the long-lived connections used for YouTrack live updates open."

### Subpath vs dedicated hostname

A subpath is supported, but the context path must appear in the base URL and in every proxy location (`/contextPath`, `/contextPath/api/eventSourceBus`, `/contextPath/ws`). The NGINX KB's own `/debug` block is written *without* a context path, which shows how easily the two drift apart.

**Recommend a dedicated hostname** `youtrack.<domain>`:
- it matches the Traefik KB (root context)
- it is already covered by the wildcard SAN carried on the `traefik-dashboard` router in `dynamic.yml.j2`
- the MCP endpoint becomes simply `https://youtrack.<domain>/mcp`

## C2. Hub, internal services, base URL / allowed origins / CORS

- **Hub is built in and same-origin.** "YouTrack is always connected to a Hub service." External Hub was discontinued: "Starting from YouTrack version 2024.2, we discontinued support for new installations that could be connected to an external Hub service" ([Working with External Hub](https://www.jetbrains.com/help/youtrack/server/working-with-external-hub.html); [Migrate to a Built-in Hub Service](https://www.jetbrains.com/help/youtrack/server/migration-to-built-in-hub.html)).
  - On JetBrains' own instance, Hub answers under the same host at `/hub/...` (`/hub/api/rest/settings/public` returned 200, 2026-11-17). **Unverified on Server 2026.2**, but no separate host or port appears anywhere in the docs.
  - **No extra Traefik routes are needed.** One `Host()` router carries `/`, `/api`, `/api/eventSourceBus`, `/ws`, `/debug`, `/hub` and `/mcp`.
- **Base URL in-app:** *Global Settings > Server Configuration > Base URL* is the same value used "for constructing links in notifications, reports, and RSS feeds" ([Server Configuration](https://www.jetbrains.com/help/youtrack/server/server-configuration-settings.html)). Hub keeps a separate **Base URLs list for the YouTrack service** (*Hub > Server Settings > Services > YouTrack > Authentication*). "Remove addresses that are unfamiliar or no longer used" ([Safeguard Your Installation](https://www.jetbrains.com/help/youtrack/server/secure-your-installation.html), 27 Oct 2026). Do first-run setup through the final hostname so that list contains only `https://youtrack.<domain>`. Whether the wizard on `http://192.168.1.112:8080` would register an extra URL is **Unverified**.
- **CORS / allowed origins:** *Server Configuration > Resource Sharing* ("Allow all origins" / "Allowed origins") only governs browser JavaScript from *other* origins calling the REST API ([Server Configuration](https://www.jetbrains.com/help/youtrack/server/server-configuration-settings.html)). MCP clients, scripts with Bearer tokens, and GitLab webhooks aren't browsers, so **leave it off and empty**. The docs advise "a fixed list of trusted origins" if one is ever needed ([Safeguard Your Installation](https://www.jetbrains.com/help/youtrack/server/secure-your-installation.html)).
- The CORS header pass-through and OPTIONS caveats in the proxy doc apply only to "an external Hub service" ([Reverse Proxy Configuration](https://www.jetbrains.com/help/youtrack/server/reverse-proxy-configuration.html)), so they're not relevant here.

## C3. How this Traefik is actually configured

Read from `traefik.yml.j2` and `dynamic.yml.j2`.

- **Entrypoints:**
  - `web :80` deliberately has **no global redirect**: "the plain-HTTP ingress for the Cloudflare tunnel (cloudflared -> http://traefik:80)". The upgrade to HTTPS is per router.
  - `websecure :443` has no entrypoint-level `transport` block, so Traefik defaults apply.
  - `metrics :8082` is internal only.
- **Providers:** docker (`exposedByDefault: false`) and file (`directory: /etc/traefik/dynamic`, `watch: true`), so dynamic edits hot-reload.
- **TLS:** one resolver, `le-dns-cf` (Cloudflare DNS-01). Routers use `certResolver: "{{ acme_resolver }}"`. The `*.{{ domain }}` wildcard SAN is attached to the `traefik-dashboard` router, so `youtrack.{{ domain }}` is already covered.
- **Shared middlewares:**
  - `redirect-to-https`
  - `security-headers`: `stsSeconds: 31536000`, `stsIncludeSubdomains`, `contentTypeNosniff`, `browserXssFilter`, **`frameDeny: true`**, `referrerPolicy: strict-origin-when-cross-origin`
  - `internal-allowlist`: `192.168.1.0/24`, `100.64.0.0/10`, `fd7a:115c:a1e0::/48`, `172.16.0.0/12`
- **Non-Docker backend pattern:**
  - The `plex` router/service points at `"{{ docker_host_plex_url }}"`.
  - Internal routers carry `internal-allowlist@file` + `security-headers@file`.
  - Tunnel-served hosts get a plain-HTTP `*-web` twin on `web` with no `tls`; the public `plex-web` twin only redirects.

## C4. Proposed Traefik v3 file-provider snippets (fit `dynamic.yml.j2`)

Add these under the existing `http.middlewares`, `http.routers` and `http.services` keys. `docker_host_youtrack_url` is a suggested group_var named after `docker_host_plex_url`, with value `http://192.168.1.112:8080`.

```yaml
http:
  middlewares:
    # YouTrack-specific hardening. Mirrors security-headers EXCEPT frameDeny:
    # JetBrains requires X-Frame-Options SAMEORIGIN (DENY breaks Hub's hidden-frame
    # token refresh and logs users out). Also pins X-Forwarded-Proto to https so the
    # value is right even if this router is ever reached via the tunnel's :80 hop.
    youtrack-headers:
      headers:
        stsSeconds: 31536000
        stsIncludeSubdomains: true
        contentTypeNosniff: true
        browserXssFilter: true
        customFrameOptionsValue: "SAMEORIGIN"
        referrerPolicy: strict-origin-when-cross-origin
        customRequestHeaders:
          X-Forwarded-Proto: "https"
          X-Forwarded-Scheme: "https"

  routers:
    youtrack:
      rule: "Host(`youtrack.{{ domain }}`)"
      entryPoints:
        - websecure
      service: youtrack
      middlewares:
        - internal-allowlist@file      # drop/replace per the exposure decision (C6)
        - youtrack-headers@file        # NOT security-headers@file (frameDeny)
      tls:
        certResolver: "{{ acme_resolver }}"

    # Plain-HTTP twin on :80. Pick ONE variant:
    #  (a) LAN/WAN plain HTTP -> redirect only (plex-web pattern; recommended unless
    #      YouTrack is served via the Cloudflare tunnel):
    youtrack-web:
      rule: "Host(`youtrack.{{ domain }}`)"
      entryPoints:
        - web
      service: youtrack
      middlewares:
        - redirect-to-https@file
    #  (b) Tunnel-served (traefik-dashboard-web pattern): same middlewares as the
    #      websecure router, no tls block; youtrack-headers forces XFP=https.

  services:
    youtrack:
      loadBalancer:
        passHostHeader: true             # Traefik default; explicit as in the JetBrains KB
        servers:
          - url: "{{ docker_host_youtrack_url }}"   # http://192.168.1.112:8080
        # Optional; only after confirming the path is unauthenticated on Server
        # (see install-and-upgrade.md B7). With one server, a failing check = 503.
        # healthCheck:
        #   path: /api/config?fields=version
        #   interval: 30s
        #   timeout: 5s
```

Notes on the snippet:
- `customFrameOptionsValue` "overrides the `FrameDeny` option", and custom headers "will overwrite existing headers if they have identical names" ([Traefik headers middleware, v3.7](https://doc.traefik.io/traefik/reference/routing-configuration/http/middlewares/headers/)). Stacking `security-headers@file` with a second headers middleware would leave the final `X-Frame-Options` value depending on middleware order, so a dedicated middleware is the unambiguous fix.
- `X-Forwarded-Scheme`/`X-Forwarded-Proto: https` come straight from the JetBrains Traefik KB middleware (`youtrack-headers`, [SUPPORT-A-4619](https://youtrack.jetbrains.com/articles/SUPPORT-A-4619)).
- The KB's `tls.options.default` (`minVersion: VersionTLS12`, `sniStrict: true`) would change the **default TLS options for every router** on this Traefik, Plex included. Traefik's built-in default `minVersion` isn't stated in the [v3.7 TLS options reference](https://doc.traefik.io/traefik/reference/routing-configuration/http/tls/tls-options/). **Unverified**; probe with `openssl s_client -tls1_1` before deciding whether to add it.

**Static config (`traefik.yml.j2`) decision on timeouts:**

```yaml
entryPoints:
  websecure:
    address: ":443"
    transport:
      respondingTimeouts:
        readTimeout: 0     # JetBrains KB value; Traefik v3 default is 60s
        idleTimeout: 0     # JetBrains KB value; Traefik v3 default is 180s
```

- Traefik's defaults are `readTimeout` **60 s** ("the maximum duration for reading the entire request, including the body"), `writeTimeout` **0** (none), and `idleTimeout` **180 s** ([Traefik v3.7 entrypoints](https://doc.traefik.io/traefik/reference/install-configuration/entrypoints/)).
- `writeTimeout: 0` already lets SSE responses run indefinitely. Whether the 60 s `readTimeout` actually cuts YouTrack's SSE/WebSocket streams through this Traefik is **Unverified**. It certainly bounds slow uploads (10 MB in under 60 s needs about 1.4 Mbit/s).
- `websecure` also serves the WAN-exposed Plex router. Setting `0` removes slow-request protection for everything on :443.
- Suggested approach: measure first. Hold a board open for more than 3 minutes and watch for the "live update connection is taking longer than expected" banner. Then upload a 10 MB file over a throttled link. Only if either fails, raise the timeouts to a bounded value (e.g. `readTimeout: 600s`) rather than `0`.

## C5. Traefik defaults vs JetBrains' NGINX example

| Concern | NGINX example ([SUPPORT-A-4617](https://youtrack.jetbrains.com/articles/SUPPORT-A-4617)) | Traefik v3 default | Action here |
|---|---|---|---|
| Host / X-Forwarded-Host | `proxy_set_header X-Forwarded-Host $http_host` | `passHostHeader` defaults to **true** ([v3.7 service docs](https://doc.traefik.io/traefik/reference/routing-configuration/http/load-balancing/service/)). Per the JetBrains Traefik KB, Traefik "automatically sets the standard `X-Forwarded-For`, `X-Forwarded-Host`, `X-Forwarded-Port`, and `X-Forwarded-Proto` headers" ([SUPPORT-A-4619](https://youtrack.jetbrains.com/articles/SUPPORT-A-4619)) | The `Host()` rule means only `youtrack.<domain>` reaches the service, which satisfies "replace client-supplied Host" in effect |
| Untrusted client X-Forwarded-* | n/a | `forwardedHeaders.trustedIPs` unset and `insecure: false` by default, so Traefik does not trust client-sent forwarded headers ([v3.7 entrypoints](https://doc.traefik.io/traefik/reference/install-configuration/entrypoints/)). That they are *overwritten* rather than passed through is the documented intent but **Unverified** here | Verify: `curl -H 'X-Forwarded-Host: evil' https://youtrack.<domain>/` and check that generated links still use the real host |
| X-Forwarded-Proto/Port behind the tunnel | n/a | On `web :80` (cloudflared hop) Traefik would set Proto `http` and Port `80` unless the cloudflared source is trusted | Both forced by `youtrack-headers` (Proto `https`, Port `"443"`). Proto alone was not enough: measured 2026-11-18, Port 80 makes `/hub/api/rest/oauth2/auth` 303 to `https://youtrack.<domain>:80/hub/auth/login` |
| SSE `/api/eventSourceBus` | `proxy_buffering off`, 86400 s timeouts | No buffering. "Streaming responses bypass" `flushInterval` (default 100 ms) and are flushed immediately ([v3.7 service docs](https://doc.traefik.io/traefik/reference/routing-configuration/http/load-balancing/service/)). The KB says: "Do not add a Traefik buffering middleware." | No extra router needed; timeouts as in C4 |
| WebSockets `/ws`, `/debug` | `Upgrade`/`Connection` headers, `proxy_http_version 1.1` | Native ("Traefik supports WebSockets without a separate middleware", [SUPPORT-A-4619](https://youtrack.jetbrains.com/articles/SUPPORT-A-4619)) | None |
| Upload size | `client_max_body_size 10m` (NGINX default 1 MB) | No body limit unless a Buffering middleware is added | None; the YouTrack in-app limit (10 MB) governs |
| Connections | `worker_connections ≥ 2048`, `worker_rlimit_nofile ≥ 4096` | No worker model; Go per-connection | None (container `nofile` is **Unverified**, but irrelevant at 2 users) |
| HTTP/2 | `listen 443 ssl http2` | ALPN default `h2, http/1.1, acme-tls/1` ([v3.7 TLS options](https://doc.traefik.io/traefik/reference/routing-configuration/http/tls/tls-options/)) | None; the backend hop stays HTTP/1.1 to :8080 |
| HSTS | `add_header Strict-Transport-Security` | Via headers middleware | `stsSeconds` in `youtrack-headers` |
| X-Frame-Options | SAMEORIGIN, not DENY | **This repo's `security-headers` sets DENY** (`frameDeny: true`) | Use `youtrack-headers` (C4) |
| Caching | `proxy_cache off` | Traefik doesn't cache | None |
| Trailing slash in upstream | "Do not add a trailing slash to `proxy_pass`" | n/a (no path rewrite) | Don't add StripPrefix/ReplacePath |

## C6. Exposure: internal-only vs. internet (GitLab.com, cloud MCP connectors)

- **GitLab.com VCS integration needs inbound reachability.** "To set up an integration with GitLab, your YouTrack installation must be accessible to inbound connections over the internet" ([GitLab Integration](https://www.jetbrains.com/help/youtrack/server/integration-with-gitlab.html), 17 Sep 2026). YouTrack creates webhooks in GitLab against its base URL. If needed, it can use a different URL via `-Djetbrains.youtrack.webHooksBaseUrl=<base URL>` ([same page](https://www.jetbrains.com/help/youtrack/server/integration-with-gitlab.html); [Configuration Parameters](https://www.jetbrains.com/help/youtrack/server/youtrack-java-start-parameters.html)). The GitLab-side "YouTrack integration" (issue-ID links in commits) only renders links and needs no inbound path.
- **MCP:** the endpoint is `<base-url>/mcp` (Streamable HTTP; Bearer permanent token or OAuth/CIMD). Clients on the LAN or Tailscale work behind `internal-allowlist`. Claude's and ChatGPT's *cloud* connectors need the endpoint reachable from the public internet, and for "a YouTrack Server site on a private network or ... VPN", the docs say to "use an MCP client that runs inside the network" ([MCP Server](https://www.jetbrains.com/help/youtrack/server/model-context-protocol-server.html), 27 Oct 2026).
- **Options:**
  - **(A) Internal-only.** Keep `internal-allowlist@file` on the router. GitLab.com webhooks fail; MCP works from LAN/Tailscale clients only.
  - **(B) Fully public, like `plex`.** Remove the allowlist and rely on YouTrack auth (disable guest, enforce 2FA, throttle logins; [Safeguard Your Installation](https://www.jetbrains.com/help/youtrack/server/secure-your-installation.html)).
  - **(C) Split.** Keep the main router internal, and add a second public router (higher priority via a longer rule) for the webhook path only. Optionally allowlist GitLab.com's webhook source ranges: archived GitLab docs list `34.74.90.64/28` and `34.74.226.0/24` ([GitLab.com settings, archived 16.11](https://archives.docs.gitlab.com/16.11/ee/user/gitlab_com)), current list **Unverified**. **The webhook URL path YouTrack registers is not documented (Unverified)**: create one integration and read the URL from the GitLab project's webhook settings before writing this router.
  - **(D) Cloudflare tunnel.** Existing `web :80` pattern. Note that `internal-allowlist` admits `172.16.0.0/12`, i.e. *all* tunnel traffic (comment in `dynamic.yml.j2`), so the allowlist doesn't restrict tunnel users.
- **Backend lock-down on VM 112:**
  - JetBrains says to stop clients bypassing the proxy ([Reverse Proxy Configuration](https://www.jetbrains.com/help/youtrack/server/reverse-proxy-configuration.html)).
  - Docker-published ports skip ufw: "Packets are routed before the firewall rules can be applied" ([Docker: packet filtering and firewalls](https://docs.docker.com/engine/network/packet-filtering-firewalls/)). Filter in the `DOCKER-USER` chain (e.g. `iptables -I DOCKER-USER -i <ext_if> ! -s 192.168.1.111 -j DROP`, plus a RELATED,ESTABLISHED accept first; [Docker with iptables](https://docs.docker.com/engine/network/firewall-iptables/)) or at the Proxmox VM firewall. Only 192.168.1.111 (Traefik, and the blackbox exporter if it runs on CT 111) needs `tcp/8080`.
  - With that rule in place, run the first-run wizard through `https://youtrack.<domain>/` and its token, not via `http://192.168.1.112:8080`.

## Open questions / decisions for the user

1. **Exposure model (C6):** internal-only (A), fully public (B), a split webhook-only public router (C), or the tunnel (D)? This decides whether GitLab.com issue/commit linking works and whether Claude/ChatGPT cloud connectors can reach `/mcp`.
2. **Hostname:** confirm `youtrack.<domain>`. It becomes the permanent base URL (see install-and-upgrade.md B3). How LAN clients resolve it to 192.168.1.111 isn't covered here.
3. **Entrypoint timeouts:** measure SSE/WebSocket and 10 MB uploads under the Traefik defaults (60 s read / 180 s idle) before changing `websecure` globally. If a change is needed: `0` (as in the JetBrains KB) or a bounded value?
4. **`:80` twin:** redirect-only (`plex-web` pattern) or tunnel-served (`traefik-dashboard-web` pattern)?
5. **Default TLS options:** adopt the KB's `minVersion: VersionTLS12` + `sniStrict: true` for *all* routers, or leave Traefik's defaults after a TLS 1.1 probe?
6. **Backend firewall:** `DOCKER-USER` rule managed by Ansible on VM 112, or the Proxmox firewall on vmid 112 (as done for VM 120)?
7. **Health check in Traefik:** add a `loadBalancer.healthCheck` once `/api/config` is confirmed unauthenticated on Server, or rely on the external blackbox probe only?
