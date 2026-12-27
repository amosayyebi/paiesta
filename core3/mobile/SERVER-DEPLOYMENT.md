# Private cloud deployment

Paiesta 3 collaboration mode runs on one operator-managed machine and serves
multiple authenticated members. A private Linux VM or an internal network host
can run the same Python service and local model runtime. There is no required
external model provider or subscription.

1. Install Python 3.10 or later and a compatible llama.cpp runtime on the host.
   Extract the release to an application directory such as `/opt/paiesta`.
2. Provision a dedicated non-root service account named `paiesta` and a private,
   writable state directory (the service template uses `/var/lib/paiesta`).
   Create the initial account interactively under the service account, from
   the application directory:
   `python3 -m team.server create-account admin --data /var/lib/paiesta`
   Create additional accounts with the same command and the appropriate username.
3. Start a compatible llama-server on `127.0.0.1:19933`, with a model installed
   by the operator. The shared browser interface cannot install programs or
   change the inference endpoint.
4. Review `paiesta.service`, adjust paths for the host, and use the host's
   service manager to start it. Check the local `/health` endpoint on port 18893.
5. Configure an HTTPS reverse proxy using the provided Caddyfile template. Set
   `PAIESTA_HOSTNAME` to the host's actual domain and configure DNS and TLS
   certificates. Allow access only to your organization or private network.
   The application and inference ports must stay on loopback; forward only
   the collaboration service through HTTPS. Do not proxy the local Core profile.

The database is SQLite in WAL mode. Run one Paiesta process per data directory.
Back up the database coherently using SQLite's backup API or stop the service
before copying its entire state directory. Keep the state directory private;
it contains shared conversation data. Restoring old data is an operator action.

## Scope

The cloud configuration is a deployment template, not a running cloud service.
It has not been installed on a real Linux VM in this development session.
This preview supports an internal, small-team deployment with one inference
slot. It is not a public SaaS or horizontally scaled production deployment.
The existing Paiesta source licensing terms continue to apply.

For a controlled remote pilot using Cloudflare and the existing web and mobile
clients, see [the Cloudflare deployment guide](CLOUDFLARE.md).
