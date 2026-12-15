# odyssey-api

The read API for journeys/datasets/models/eval-runs/metrics (items 8.1-8.3):
`GET /journeys`, `/journeys/{id}`, `/datasets`, `/datasets/{name}`,
`/models`, `/models/{name}`, `/runs`, `/exports`, `/metrics`, `/health`.

## Not the ingest endpoint

`services/collector` (item 1.8) stays the write side —
`odyssey.HttpSink` posts there, not here. `docs/WORKING.md` flags "8.2 and
1.8 are the same server" as something to plan for eventually, but merging
them now would mean rewriting the collector's ingest path (idempotency,
project-scoping, gzip/`Retry-After` backoff) into FastAPI for no functional
gain today. This service reads the exact files the collector already
writes (`<data_dir>/<date>/<journey_id>.jsonl`) — read-only, through
`odyssey.export.fold_shard`, the same folding path every exporter uses —
and nothing here writes back into that directory.

## Architecture

```
routers/     parse/validate/render only — zero business logic
domain/      use-cases, zero fastapi imports (docs/STRUCTURE.md's rule)
repositories/ storage adapters — filesystem.py is the only one built (see below)
```

`domain/` never imports `fastapi`; it depends only on `repositories/` and
the sibling members whose files it reads (`odyssey`, `odyssey-dataprep`,
`odyssey-training`, `odyssey-eval`). `odyssey_schemas` supplies every
request/response DTO — `routers/` translates a domain result into one of
those models, nothing more.

## Not done here (deliberate scope cuts)

- **`repositories/mongo.py` / `postgres.py` / `objectstore.py`** —
  `docs/STRUCTURE.md` names these; only `filesystem.py` is built. Every
  registry/journey store this service reads is a real file on disk today
  (same "no object-store integration yet" state `odyssey_dataprep.datasets`
  is already in) — a DB-backed repository has no concrete deployment target
  yet. Same explicit-deferral treatment `judges.py` (item 7) got.
- **`workers/drain_consumer.py`** (Kafka -> spool drain) — no Kafka
  broker/topic exists anywhere in this repo. See `src/odyssey_api/workers/README.md`.
- **`migrations/` (alembic)** — no relational schema exists (filesystem
  only). See `migrations/README.md`.
- **`odyssey db` CLI group** — depends on alembic migrations, not built.
  `odyssey sdk` (item 8.4) is mounted by `sdk/python`'s own CLI plugin, not
  this member. Only `odyssey api serve|openapi|routes` is mounted here.

## Run it

```bash
cd services/api
uv sync --extra dev
uv run uvicorn odyssey_api.main:app --host 127.0.0.1 --port 8000
```

Or, via the `odyssey` CLI (root-level, once `uv sync` has picked up this
member's `odyssey.commands` entry point):

```bash
uv run odyssey api serve --host 127.0.0.1 --port 8000
uv run odyssey api openapi --out services/api/openapi.json
uv run odyssey api routes
```

Point it at real data:

| Env var | Default |
|---|---|
| `ODYSSEY_API_HOST` / `ODYSSEY_API_PORT` | `127.0.0.1` / `8000` |
| `ODYSSEY_API_JOURNEYS_DIR` | `./collector-data` (a `services/collector --data-dir`) |
| `ODYSSEY_API_DATASETS_REGISTRY` | `data_preparation/datasets/registry.yaml` |
| `ODYSSEY_API_MODELS_REGISTRY` | `training/models/registry.yaml` |
| `ODYSSEY_API_EVAL_REGISTRY` | `evaluation/datasets/registry.yaml` |
| `ODYSSEY_API_EVAL_REPORTS_DIR` | `evaluation/reports` |
| `ODYSSEY_API_EXPORTS_DIR` | `./exports` |
| `ODYSSEY_API_AUTH_KEY` | unset — no auth required |

`GET /metrics` has no env var of its own — it reads
`<ODYSSEY_API_JOURNEYS_DIR>/metrics/*.jsonl`, the same directory
`services/collector`'s `POST /metrics` already writes to (host telemetry
snapshots from `ODYSSEY_COLLECT_METRICS`-enabled clients), plus, in a
product-scoped deployment, every `<ODYSSEY_API_JOURNEYS_DIR>/<product_slug>/metrics/*.jsonl`
— same both-layouts handling `/journeys` has.

## Auth

Two kinds of key, both sent as `Authorization: Bearer <key>`:

- **Admin key** — `ODYSSEY_API_AUTH_KEY` (or `--api-key` on
  `odyssey api serve`). Sees every product and the registries (datasets,
  models, eval runs, exports).
- **Product read keys** — one per reviewer, stored hashed (sha256) in the
  index database's `read_keys` table, prefix `odr_`. A read key sees only its
  own product's journeys, reports, facets and exports; another product's
  journey (and any journey in the flat, product-less layout) answers 404, and
  the registries answer 403.

```bash
odyssey api read-key create --product acme --name priya   # prints the key once
odyssey api read-key list [--product acme]
odyssey api read-key revoke 3
```

With no admin key and no active read key the API stays open, as before
(`GET /auth/whoami` then answers `{"mode": "open"}`, and the dashboard shows
a warning banner). Creating the first read key closes it. `GET /health` is
always open so load balancers can hit it without credentials.

Deliberately not named `ODYSSEY_API_KEY` — `packages/odyssey-core`'s
`HttpSink` already uses that name for an unrelated, client-side setting;
see `docs/environment-variables.md`'s "Naming collision to know about".
The `--api-key` CLI flag is visible to any local user via `ps aux` or
`/proc/<pid>/cmdline` — prefer the `ODYSSEY_API_AUTH_KEY` env var for
production and reserve the flag for local development only.

## Curation endpoints

| Route | What it returns |
|---|---|
| `GET /auth/whoami` | who the key is: `open`, `admin`, or `product` + slug |
| `GET /journeys` | filters `product`, `date_from`/`date_to`, `framework`, `provider`, `model`, `data_source`, `complete`, `has_signals`, `trainable`, `has_voice`, `q`; `sort` (`date`, `messages`, `tokens`, `trainable`, `signals`, `latency`, `reward`) and `order` |
| `GET /journeys/facets` | each filter's values with counts, for dropdowns |
| `GET /journeys/export?format=csv\|jsonl\|sft\|dpo\|trajectory` | the filtered list as a download (cap 5000 journeys); `X-Odyssey-Export-Manifest` records the filter, count and whether it was truncated |
| `GET /journeys/{id}` | the conversation: messages with per-turn trainability and its reason, signals, voice events, reward, token totals, completeness diagnostics |
| `GET /journeys/{id}/events` | the raw stored events |
| `GET /journeys/{id}/preview?format=sft\|dpo\|trajectory` | the rows an export would write for this journey |
| `GET /reports/overview` | the metric registry (`odyssey_schemas.metrics`): each KPI with its unit and a `state` of `complete`, `partial` (a lower bound — some turns reported no usage) or `no_data` |
| `GET /reports/trainability`, `GET /reports/tokens` | yield funnel, label reasons, incomplete causes, and token totals by date, model, framework and product |

Every report takes the same filters as `GET /journeys`. A ratio over nothing
is `null` with `state: "no_data"`, never `0`.

## Tests

```bash
uv run pytest tests
```

`tests/unit/` exercises `repositories/`/`domain/` directly; `tests/integration/`
drives the real FastAPI app via `TestClient` against real files on disk
(`Settings` is overridden per-test through FastAPI's own dependency-override
mechanism — no monkeypatching of module globals).
