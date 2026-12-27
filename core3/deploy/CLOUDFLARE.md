# Paiesta Cloud: recommended deployment for a private pilot

Paiesta 3 includes its full web interface. The Python collaboration service serves the compiled React workspace and authenticated API from the same origin on port 18893. Use the **Paiesta Mobile** Android APK or the installable iPhone/iPad and Mac PWA at `/mobile/` after applying the [PWA update](../PWA-DEPLOY.md). They share server accounts, workspaces, history and inference. No additional frontend server is required. A hosted endpoint must still be configured and tested.

## Recommended architecture

```text
Browser / Mac web app / Mobile app
                |
               HTTPS
                |
          Cloudflare edge
                |
       Cloudflare Tunnel
       (outbound connector)
                |
        Paiesta 3 on loopback
        127.0.0.1:18893
                |
   Local model runtime + private SQLite data
```

Cloudflare Tunnel is available across Cloudflare plans and connects your server without requiring inbound public ports. A named tunnel and a domain you control are appropriate for a stable pilot address such as `app.paiesta.com`. The existing [private deployment guide](README.md) covers the origin service. Cloudflare provides the edge connection, while you operate the server, inference hardware, storage and backups.

## Pilot access

1. Run Paiesta 3 with test accounts on a dedicated staging server; create accounts locally using the existing operator CLI. Verify the web interface and inference on the server first.
2. Use Cloudflare Tunnel with the collaboration origin only. Keep the inference port and separate local Core profile private. Do not enable public access to the current preview.
3. Restrict the pilot web hostname with a Cloudflare Access application and allow only invited testers. Cloudflare's Zero Trust Free plan currently lists a 50-user limit. Keep Paiesta's own account checks in place as well.
4. The mobile app currently implements Paiesta bearer login only. A Cloudflare Access browser sign-in flow is not integrated in it. Test the mobile app through an approved private network and valid HTTPS endpoint until a compatible identity flow is implemented. Never bundle a shared Cloudflare service token in a distributed app.
5. Verify sign-in, session expiry, account isolation, workspace permissions, HTTPS, error handling, cancellation, reconnection, and server restart before inviting anyone. Ensure edge rules do not cache authenticated API responses, and do not expose the inference or administrative service.

## Cloudflare Pages

Cloudflare Pages is a useful optional host for the public project website, documentation and account acquisition pages. Keep the authenticated Workspace and its API together behind the existing collaboration origin for now. A separately hosted application would require an API gateway or explicit cross-origin configuration, and adds a deployment to maintain. Pages' static hosting does not provide Paiesta's persistent Python server, local inference process or model compute.

## macOS

For the remote client, macOS Sonoma (14) or later supports adding a Safari web app to the Dock (File > Add to Dock). This provides a separate app window and avoids a third desktop codebase. A native macOS client can be considered later if the product needs Mac-specific integrations, notifications, secure session storage, or on-device inference. A local-first Mac edition has different requirements from the remote client and needs native macOS hardware testing.

## Before commercial launch

The current service has a single shared inference slot and operator-created accounts. Cloudflare's free edge services are a practical starting point for a controlled trial, but do not replace model hardware or production access controls. Implement server-enforced subscriptions, quotas, job queues, account recovery and capacity planning, then test on a dedicated staging environment. The owner should define hosted-service commercial terms independently from the existing Core license. No Cloudflare account, DNS record, tunnel, public service or paid plan was created by this guide.

Official references checked December 26, 2026:

- Cloudflare Tunnel: https://developers.cloudflare.com/tunnel/
- Cloudflare Zero Trust plans: https://www.cloudflare.com/plans/zero-trust-services/
- Cloudflare Pages limits: https://developers.cloudflare.com/pages/platform/limits/
- Apple Safari web apps: https://support.apple.com/en-us/104996
