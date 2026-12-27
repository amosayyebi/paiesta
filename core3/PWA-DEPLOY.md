# Paiesta Mobile PWA

Paiesta's installable mobile web app uses the collaboration server, the same
account system and the same remote chat interface as the native Android app.
There is no Apple developer account or App Store installation requirement.

## Existing Paiesta 3.0.0 server

1. Stop the collaboration server and back up its application files and data.
2. Extract the PWA update archive in the existing **collaboration application
   directory**, alongside `team`, `web` and `VERSION`. Preserve the application's
   other files. The archive contains the updated `team/server.py` and
   `web/mobile/` client; it does not contain any account data or model files.
3. Restart the collaboration server. Visit its `/mobile/` page. On a desktop
   local loopback address the installed shell can be previewed over HTTP.
4. For remote use, configure the existing HTTPS reverse proxy or Cloudflare
   Tunnel for the collaboration server (port 18893). Keep the private Core and
   inference service on loopback. Use the same hostname for `/mobile/` and `/api/`.
   See `deploy/CLOUDFLARE.md` for the controlled remote deployment guide.

## iPhone installation

1. Open `https://YOUR-PAIESTA-HOST/mobile/` in Safari.
2. Open the Share menu, choose Add to Home Screen, then Add (enable Open as Web
   App if offered).
3. Open Paiesta from the Home Screen and sign in with a collaboration account.

The app downloads only its interface. The service worker caches public interface
files; it does not cache API responses, prompts or account data. An internet
connection to the server is required to sign in or generate responses. The web
app retains neither passwords nor session tokens across process restarts.

## Building from source

From `mobile/`, run `npm ci`, `npm test`, and `npm run build:pwa`. The result is
`../web/mobile/`. `npm run build` still produces the native app's web bundle.
For a separate static host, configure a same-origin HTTPS proxy for `/api/` to
the collaboration server; a standalone static site cannot perform inference.
