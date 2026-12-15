# apps/web

Read-only dashboard over `services/api` (item 8.6): journeys, datasets,
models, eval runs, exports, metrics. Next.js 16 (App Router), TypeScript, pnpm.

`docs/STRUCTURE.md` describes this app's pages as
`{journeys,datasets,experiments,models,reports}` — adapted here to
`{journeys,datasets,models,runs,exports,metrics}`, the resources
`services/api` actually exposes today. "experiments"/"reports" have no
backing endpoint yet.

## Consumes `@odyssey/sdk`

Per `docs/STRUCTURE.md`, this app consumes `@odyssey/sdk`
(`sdk/javascript`, item 8.5) rather than its own generated client.
`src/lib/api/index.ts` is the only place that knows the base URL —
`apiClient()` builds an `OdysseySDK` from `ODYSSEY_API_BASE_URL`; every
page imports `apiClient` and `@odyssey/sdk`'s own types directly.

## Run it

```bash
pnpm install                                      # from the repo root — one pnpm workspace
ODYSSEY_API_BASE_URL=http://127.0.0.1:8000 pnpm --filter @odyssey/web dev
```

Every page is a React Server Component — data is fetched server-side per
request via `@odyssey/sdk`, no client-side data-fetching library. A
failed fetch renders an inline error instead of crashing the page.

| Env var | Default |
|---|---|
| `ODYSSEY_API_BASE_URL` | `http://127.0.0.1:8000` |

### Sign in

Open the dashboard and sign in with the API's admin key
(`ODYSSEY_API_AUTH_KEY` on `services/api`) or a product read key
(`odyssey api read-key create --product <slug> --name <you>`). The key lives
in an httpOnly cookie and is checked by the API on every request; the web
server has no key of its own. An API with no keys configured lets everyone
in and the dashboard says so in a banner.

### Try it on demo data

```bash
uv run python scripts/seed_demo_journeys.py demo-data/journeys
ODYSSEY_API_JOURNEYS_DIR=demo-data/journeys \
ODYSSEY_DB_URI=sqlite:///demo-data/odyssey.sqlite3 \
ODYSSEY_API_AUTH_KEY=demo-admin uv run odyssey api serve
# then sign in with demo-admin
```

### Pages

- **Overview** — KPI tiles from the API's metric registry, the capture → trainable → exportable funnel, and incomplete journeys.
- **Journeys** — lenses, facet filters, sort, and an Export menu that downloads exactly the filtered view through `/api/export` (which adds the signed-in key server-side).
- **Journey** — Conversation, Trainability, Training preview, Voice and Raw events tabs.
- **Reports** — trainability yield and tokens, scoped by product.

## Tests

```bash
pnpm --filter @odyssey/web test    # vitest — apiClient(), URL state, formatters
pnpm --filter @odyssey/web build   # also type-checks (`tsc`) and prerenders every route
pnpm --filter @odyssey/web lint    # eslint (flat config, eslint-config-next)
```

**No browser/e2e test runner is wired up** (`tests/e2e/` stays empty,
same "not done here" treatment as other deferred pieces in this repo) —
this was verified instead by starting a real `services/api` instance,
running `pnpm dev` against it, and `curl`-ing every route
(`/`, `/journeys`, `/journeys/{id}`, `/datasets`, `/models`, `/runs`,
`/exports`, `/metrics`, including the 404 path for a missing journey) to
confirm the server-rendered HTML actually contains the live API's data,
not by opening a browser. If Playwright/e2e is wanted later, `tests/e2e/`
is where it belongs.

## Architecture

```
src/app/(dashboard)/{journeys,datasets,models,runs,exports,metrics}/page.tsx   list pages
src/app/(dashboard)/journeys/[journeyId]/page.tsx                      detail page
src/components/       Nav, DataTable (shared across every list page)
src/lib/api/          index.ts — apiClient(), the one @odyssey/sdk entry point
tests/unit/           vitest, no browser
tests/e2e/            empty — see "Tests" above
```
