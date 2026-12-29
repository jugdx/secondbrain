# Deployment

secondbrain runs as two containers on a server you control (a NAS, a mini PC, a VPS behind a VPN):

- `api`: the Python server from [`server/`](../server/README.md) (code mounted read-only, vault mounted read-write);
- `web`: nginx serving the compiled app and proxying `/api/` to `api`.

The web image is built on your computer (Docker or OrbStack, `linux/amd64`), sent with `scp`, and a script restarts the web service. The API container uses the stock `python:3.12-slim` image, so updating the server code is just copying files.

Prerequisites on the server: Docker with Compose (for example through Dockge), `ssh` access with `sudo`, and Ollama with a chat model (`gemma4:e4b` by default) and `bge-m3` (`ollama pull gemma4:e4b && ollama pull bge-m3`).
Prerequisites on your computer: Docker with buildx (or OrbStack), `ssh`, `scp`.

## One-time setup

1. **Create three folders on the server** (owned by the user the container will run as: see `BRAIN_UID` and `BRAIN_GID` in `deploy/.env.example`).
   - the vault, with a `notes/` subfolder: put it on its own storage and back it up (snapshots or copy);
   - the server code (`BRAIN_APP_DIR`);
   - a folder that receives the image on each deployment (`NAS_DIR`).
2. **Add your registry** to the vault: copy `server/registry.example.json` to `<vault>/registry.json` and fill it with the people and things you will mention, with their aliases ("my daughter", ...). Without it, search cannot filter by person. Once the app runs, you can keep it up to date from the **People and things** page (the vault folder must be writable by the container user).
   - **Already have notes from the older French-keyed version?** Convert the vault first: see [Migrating an older vault](../server/README.md#migrating-an-older-vault).
3. **Copy the server code**: `./deploy/deploy-server.sh` after step 5 (it copies the files the server needs (including `accounts.py`) into `BRAIN_APP_DIR`; the first run also needs the container to exist, so a failing restart at that point is normal).
4. **Create the stack** (for example in Dockge) from [`deploy/compose.yaml`](../deploy/compose.yaml). In its `.env`, fill the values of [`deploy/.env.example`](../deploy/.env.example), including `BRAIN_TOKEN`: a token you invent (`openssl rand -hex 24`). The token goes there only.
5. **On your computer**: `cp deploy/deploy.env.example deploy/deploy.env` and fill it (`NAS_HOST`, `NAS_DIR`, `STACK_DIR`, `IMAGE`). `deploy.env` is ignored by git.
6. **First deployment**: `./deploy/deploy.sh`, then start the stack.

## Accounts (optional)

To let several people use the server, each with their own notes, create their accounts once the stack runs: see [Accounts and sharing](ACCOUNTS.md).
Without accounts, nothing changes: the access token opens your vault.

## Each update

Web app:

```bash
./deploy/deploy.sh
```

The script asks for the server's `sudo` password (never written to disk), builds, sends, loads the image and restarts **only** the web service. The API and the notes stay untouched.

Server code:

```bash
./deploy/deploy-server.sh
```

It copies only the files the server needs to run (not the demo data or the tests) into `APP_DIR`, then restarts the `api` container. The notes and the web app stay untouched.

## Access

`http://<server-address>:8099` on your local network, your VPN outside. The token protects against another device on the network, not against someone listening to the Wi-Fi: do not use this port on a public network. Never forward the port from the Internet, and never expose Ollama's port (11434).

## Check

```bash
curl http://<server-address>:8099/healthz                      # {"ok": true}
curl -H "Authorization: Bearer $BRAIN_TOKEN" http://<server-address>:8099/api/graph | head -c 200
```

## What has not been tested in CI

The Docker image build, the nginx configuration (`nginx -t`) and the real Ollama path are not covered by automated tests: the first deployment is the real test. If the build fails, send the log.
