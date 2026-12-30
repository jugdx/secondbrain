# secondbrain web

The interface of secondbrain: the network of notes (2D), natural-language search, and an "Add" button where the model fills the card of a note that you check before saving. Part of the [secondbrain](../README.md) repository; the API it talks to is served by [`../server`](../server/README.md).

## Stack

- **React 19 + Vite + TypeScript**, `react-router-dom`, PWA (`vite-plugin-pwa`) to add it to a phone's home screen
- **Tailwind CSS 3** + **CVA**: design system components in `@brain/ui`
- **pnpm** + **Turborepo** (monorepo)
- Graph: `force-graph` (2D canvas)
- Bundled fonts (`@fontsource`): no request to a CDN

## Structure

```text
web/
├── apps/web/src/
│   ├── core/              # chosen API client (live/demo), design system showcase
│   ├── components/layout  # top bar, status line
│   ├── features/
│   │   ├── auth/          # token screen, session
│   │   ├── graph/         # network: engine, legend, shared state (model/)
│   │   ├── search/        # search bar, results panel
│   │   ├── notes/         # note panel
│   │   └── compose/       # add: one side panel; ⌘↵ saves at once (the model fills the card later, "To check" pile), or "Fill the card first" → check → ⌘↵ save
│   └── lib/               # date formats, labels
├── packages/
│   ├── ui/                # @brain/ui: tokens (theme.css), Tailwind preset, components
│   ├── api/               # @brain/api: types, liveApi, mockApi + demo data
│   ├── eslint-config/
│   └── typescript-config/
├── nginx/                 # nginx config used by the Docker image
└── Dockerfile
```

Each feature keeps its components in `components/` and its state logic in `model/` (hooks, contexts).

## Develop

Requires Node 20+ and pnpm.

```bash
pnpm install
pnpm dev:mock                                   # demo data, no server needed: token "demo"
pnpm dev                                        # /api forwarded to http://127.0.0.1:8099
BRAIN_API=http://your-server:8099 pnpm dev      # ... or to your own server
```

Other commands: `pnpm build`, `pnpm lint`, `pnpm check-types`, `pnpm format`. Environment variables are listed in [`apps/web/.env.example`](apps/web/.env.example).

The design system showcase is at `/design-system`: every `showcases/XxxShowcase.tsx` file appears there by itself.

## Design system

Everything starts from `packages/ui/src/theme.css`: colours (surfaces, text, states, **the colour of each theme family**), fonts and corner radius are CSS variables. The Tailwind preset (`packages/ui/tailwind-preset.js`) exposes them as classes (`bg-deep`, `text-muted`, `border-line`...) and the graph canvas reads them with `tokenColor()`. Changing a value in `theme.css` changes the interface **and** the network.

To add a component: a file in `packages/ui/src/components/`, an export in `index.ts`, and a `XxxShowcase.tsx` sheet in the showcase. Theme families (grouping the 24 server themes) are in `apps/web/src/features/graph/families.ts`.

## Contract with the server

Types are in `packages/api/src/types/`, the live client in `client/live.ts`. The app sends the token as `Authorization: Bearer`. Routes: see the API table in the [server README](../server/README.md#api).

`VITE_USE_MOCKS=true` replaces everything with `mockApi` (85 fictional notes in `packages/api/src/mock-data`). That data comes from the demo vault: `pnpm --filter @brain/api export-mock` regenerates it (never against real notes: the files are versioned).

## Docker image

`Dockerfile` builds the app and serves it with nginx, which also proxies `/api/` to the `api` container. Build context is this folder; see [../docs/DEPLOYMENT.md](../docs/DEPLOYMENT.md).
