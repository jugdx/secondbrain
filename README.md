# secondbrain

A **private, self-hosted second brain**. You drop notes over time; a local model ([Ollama](https://ollama.com)) fills a card for each one (date, people, themes, status), the code links the notes together, and you find them again by association: a network you can explore, plus natural-language search.

Everything stays on your own machine: the app is served by your server, the model runs on your server (CPU is enough), no request leaves, no CDN.

> **Security.** Access is protected by a token, not by obscurity. Never expose this service to the Internet: use your local network or a VPN (WireGuard, Tailscale...). Never expose Ollama's port either.

## What is in the repository

| Folder | Content |
|---|---|
| [`server/`](server/README.md) | Python server (standard library only): markdown notes, links, search, card extraction through Ollama, evaluation scripts and a fictional demo corpus |
| [`web/`](web/README.md) | React + Vite single-page app (pnpm + Turborepo monorepo): network view, search, "Add" flow, design system |
| [`deploy/`](deploy/) | Docker Compose stack, deployment scripts and `.env` templates |
| [`e2e/`](e2e/run.py) | End-to-end test in Chrome (Playwright) against the real server and a fake Ollama |
| [`docs/`](docs/DEPLOYMENT.md) | Deployment guide, [how links are scored](docs/LINKS.md), [accounts and sharing](docs/ACCOUNTS.md) |

## Quick start (demo data, nothing to install on a server)

```bash
cd web
pnpm install
pnpm dev:mock        # demo notes in the browser, token: demo
```

With the real server and its demo vault:

```bash
# terminal 1
cd server
python3 make_demo_vault.py --out ./demo_vault
export BRAIN_TOKEN=$(openssl rand -hex 24)
python3 graph_server.py --vault ./demo_vault

# terminal 2
cd web
pnpm dev             # /api is forwarded to http://127.0.0.1:8099
```

Adding a note needs an Ollama with a chat model (`gemma4:e4b` by default) and `bge-m3`; pass its address with `--ollama-url`. Searching and browsing need no model.

## Deploy

Build the image on your computer, send it to your server, restart the web service: see [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md).

## Tests

```bash
cd server && python3 test_graph.py && python3 test_graph_server.py && python3 test_accounts.py
cd web && pnpm lint && pnpm check-types && pnpm build
pip install playwright && playwright install chromium && python3 e2e/run.py
```

## Privacy of your data

The notes, `registry.json` and questions in this repository are **fictional** (a demo and measurement corpus). Your real notes and your real registry live in the vault folder of your server, never in this repository. Do not put real notes on a machine you do not control (a work laptop, for example).

## Language

Code, comments, documentation, API and UI are in English. The demo corpus and the model prompts are in French; everything that depends on the language of your notes is isolated in [`server/lang_fr.py`](server/lang_fr.py).

## Contributing

Issues and pull requests are welcome. Before opening a PR, run the tests above (CI runs the same). Never commit real notes, tokens or personal addresses.

## License

[MIT](LICENSE). Dependencies are under permissive licenses (MIT, ISC, Apache-2.0, BSD); the Geist font (via `@fontsource`) are under SIL OFL 1.1.
