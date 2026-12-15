# Curation UI, Phase 1: read auth, visible corpus, first four reports

Date: 2026-12-15. Source: `reports/LLM observability reports for Odyssey.md`
(items 1–4) and `reports/Langfuse LangWatch LangGraph vs Odyssey.md` (Phase 1).
The user approved "the first four points plus login" and asked for a first
build to review, not a design review round.

## Scope

1. **Read auth** (precondition for showing content).
2. **Metric registry + honest KPIs** (report item 1).
3. **Trainability yield** (item 2): per-turn status *with the reason*, and the
   corpus funnel captured → complete → trainable → exportable.
4. **Token report** (item 3): captured vs trainable tokens. Cost is Phase 4.
5. **Filter-to-export** (item 4): CSV / raw JSONL / SFT / DPO / Trajectory
   from any filtered journey list.
6. The conversation itself in the journey detail page (the content view every
   other item needs).

Out of scope: write paths (review queues, labels), lineage pages, cost, topic
clustering, full-text search.

## Auth model

- `ODYSSEY_API_AUTH_KEY` stays the **admin** key: every product, every route.
- New **product read keys** in a `read_keys` table (sha256-hashed, like ingest
  keys, but separate from them: an ingest key ships inside an app and must not
  read conversations). Created by `odyssey api read-key create --product X
  --name alice`, which prints the plaintext once; `list` and `revoke` too.
- A product key sees only journeys whose shard sits under its product
  directory. Another product's journey answers 404, not 403, so ids do not
  leak. Flat-layout (unscoped) journeys are admin-only.
- Registry routes (datasets, models, runs, exports) are admin-only: they are
  not product-tagged, and exports hold conversation text. Metrics are filtered
  by product.
- Unset admin key and no read keys = open mode, as today, for local dev. The
  API says so in `GET /auth/whoami` and the UI shows a warning banner.
- Web: `/login` takes a key, checks it against `/auth/whoami`, stores it in an
  httpOnly, SameSite=Lax cookie. Every server-side API call uses the cookie.
  The web server no longer forwards its own `ODYSSEY_API_AUTH_KEY` (that
  would let anyone who reaches the UI read everything).

## API

- `GET /auth/whoami` → `{mode: open|admin|product, product_slug, name}`.
- `GET /journeys` gains filters `complete`, `framework`, `provider`,
  `data_source`, `has_signals`, `trainable`, `q` (id substring), sort
  `sort=date|tokens|trainable|latency` + `order`, page size up to 100.
- `GET /journeys/{id}` gains a flat, de-duplicated `messages[]` (steps are
  prefixes of it, so each step carries `message_start`/`message_end`, not a
  copy), `signals[]`, `voice_events[]`, `reward`, token totals and a
  trainability summary. Each message carries `trainable_status` and a
  `trainable_reason` code.
- `GET /journeys/{id}/events` — raw event stream.
- `GET /journeys/{id}/preview?format=sft|dpo|trajectory` — the rows this
  journey would export, via the existing exporters.
- `GET /journeys/export?format=csv|jsonl|sft|dpo|trajectory&<list filters>` —
  streamed download; the filter, count and time go in an
  `X-Odyssey-Export-Manifest` header. Capped at 5,000 journeys.
- `GET /reports/overview`, `/reports/trainability`, `/reports/tokens` — values
  computed from index columns, every metric described by the registry in
  `odyssey_schemas.metrics` (label, unit, direction, description) and returned
  with a completeness state: an average or ratio over no data is `null` with
  state `no_data`, never 0.

## Core and index changes

- `odyssey.fold.explain_trainable_status` returns `(status, reason)`;
  `derive_trainable_status` becomes a thin wrapper, so the reason can never
  disagree with the status.
- `FoldResult.message_seqs` / `message_model_ids`: seq and model of each
  message, so signals attach to the turn they target.
- `journeys` index gains `data_source`, `models`, `num_messages`,
  `num_signals`, `has_voice`, step counts by status, a JSON reason histogram,
  and token columns. When a column is added to an existing database, journey
  shards are re-indexed (previously the 2.1 columns stayed NULL on old rows).

## UI

- Route group restructure so `/login` renders without the sidebar.
- Overview: KPI tiles from `/reports/overview`.
- Journeys explorer: lens tabs (All / Trainable / Incomplete / Has signals),
  filter bar, server-side sort, 50 per page, export menu.
- Journey detail tabs: **Conversation** (chat view, tool calls and results,
  reasoning, per-turn trainability badge with reason, signals inline),
  **Trainability**, **Training preview** (SFT/DPO/Trajectory), **Raw events**.
- Reports page: trainability funnel and reason breakdown, token report.

## Testing

Unit tests for the core reason function and index columns; API integration
tests for scoping (admin, product, cross-product 404, open mode), content
shape, export formats and reports; web vitest for formatters; `next build`,
lint, and codegen drift checks; a demo seed script to look at the UI.
