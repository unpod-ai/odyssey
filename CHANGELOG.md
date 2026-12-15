# Changelog

Format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/); this
project has not yet made a versioned release, so entries accumulate under
`[Unreleased]`. Pre-changelog history lives in `git log`.

## [Unreleased]

### Added

- **Curation dashboard: login, honest KPIs, trainability yield, tokens,
  filter-to-export.** `apps/web` now has a sign-in page and per-product read
  keys (`odyssey api read-key create|list|revoke`), so a reviewer sees only
  their product's conversations. The overview shows KPIs from one metric
  registry (`odyssey_schemas.metrics`), each marked `partial` when it is a
  lower bound and `—` when there is no data. The journey list gains lenses
  (Trainable / Has signals / Incomplete), facet filters, server-side sort and
  an Export menu (CSV, SFT, DPO, Trajectory, raw JSONL) that downloads exactly
  the filtered view. A journey opens as a conversation with each turn's
  trainability and the rule behind it, signals where they landed, a
  trainability table, a training-row preview and the raw events. `/reports`
  adds the yield funnel, label reasons, incomplete causes, and tokens by day,
  model and product. `scripts/seed_demo_journeys.py` writes a demo corpus.

- **Auto-capture covers streamed and async calls on every OpenAI-compatible
  provider.** `instrument="auto"` patched only the sync, non-streamed
  `Completions.create`, so a LiveKit or Pipecat voice agent — every LLM call
  `await AsyncOpenAI.chat.completions.create(stream=True)` — recorded nothing.
  The OpenAI patch now covers `Completions` and `AsyncCompletions`, sync and
  async streams, and `with_raw_response` (LangChain's `ChatOpenAI` path, whose
  response was never parsed). A stream is folded back into one assistant turn
  once the caller drains it, with time-to-first-token; each chunk is
  snapshotted as it passes, so a consumer rewriting chunks in place (LiveKit
  strips `<think>` tags) does not change what is recorded; a stream cut off
  early — a barge-in cancels it — records what arrived, marked `incomplete`.
  Gemini's `generate_content_stream` (sync and async, LiveKit's Google plugin)
  and Anthropic's `AsyncMessages.create`, `beta.messages` and `stream=True`
  (Pipecat's Anthropic service) are captured the same way, through one shared
  implementation (`integrations/_call.py`, `_streams.py`, `_scope.py`).
- **The 2.1 fields have a read path.** `framework`, `latency_ms`, `ttft_ms`,
  `provider` and the `<journey_id>.llm` link were written and nothing read
  them. `services/api` now indexes the per-journey shape of all of them at fold
  time — `framework`, `parent_journey_id`, the distinct `providers`, and
  `avg_latency_ms`/`avg_ttft_ms` — in one shared place
  (`domain/provenance.py`), so a listing answered from the SQLite index and a
  detail answered from the shard cannot disagree. New `provenance` object on
  `JourneySummaryOut`/`JourneyDetailOut`, and `provider`/`latency_ms`/`ttft_ms`
  on `StepOut`; `openapi.json` and both SDKs regenerated. The dashboard's
  journeys table gains provider and average latency/TTFT columns, the detail
  page gains the same as stat cards plus per-step timing, and a `.llm`
  journey's `parent_journey_id` is a link back to the call it came from.
  `odyssey-store` gained the columns plus an idempotent `ADD COLUMN` pass, so a
  database that predates them is migrated rather than rebuilt — the `products`
  table in the same file is not rebuildable.
- **Realtime/Live capture** (`integrations/realtime.py`) for an app that owns a
  speech-to-speech websocket itself: OpenAI Realtime, Azure Realtime (the same
  protocol) and Gemini Live. There is no `chat.completions.create` to patch —
  audio goes up, audio comes down — so the conversation is read from the server
  events, and it produces the corpus shape the LiveKit and Pipecat recorders
  already produce: user and assistant turns (committed transcripts, never the
  partials), tool calls plus the results the app sends back
  (`RealtimeRecorder.tool_result`, the one half the server never reports),
  barge-in as an `interrupted` turn and a `barge_in` voice event, `ttft_ms`
  measured from the caller falling silent to the first word back, `latency_ms`
  to the end of the reply, and the session's `instructions` as the system
  message, re-recorded whenever it changes. `attach(journey_id=...)` returns the
  recorder for an existing event loop; `observe(conn, journey_id=...)` wraps the
  stream for a loop that should not change. Both vendors are read by one
  recorder — OpenAI's events carry a `type`, Gemini's carry `server_content`, so
  the shape selects the reader — and every field is read by attribute *or* key,
  because the same session is a pydantic object through an SDK and a dict
  through a bare websocket. Inside LiveKit or Pipecat nothing changes: both
  recorders are provider-agnostic and already capture a realtime model.
- **AWS Bedrock capture** (`integrations/bedrock.py`), the provider behind
  LiveKit's `aws.LLM` and Pipecat's `AWSBedrockLLMService`. Neither touches a
  provider SDK odyssey could wrap: boto3 builds a client's methods at runtime,
  so the seam is `botocore.client.BaseClient._make_api_call` (and
  `aiobotocore`'s async twin), filtered to the `bedrock-runtime` service and
  the four operations that carry a conversation — `Converse`, `ConverseStream`,
  `InvokeModel`, `InvokeModelWithResponseStream`. The Converse API is the
  messages API in AWS spelling, so its shapes are translated into the ones
  `integrations/_base.py` already parses (tool calls, tool results, reasoning
  blocks, usage, stop reasons) rather than parsed a second time; a streamed
  call folds back into one turn with time-to-first-token, exactly like the
  other providers. `InvokeModel`'s per-family body is handled for the Anthropic
  family (whose body *is* the messages API) and for the text-completion
  families (Titan, Llama, Cohere), and its response body — an HTTP stream that
  reads once — is replaced with a replayable one, so the caller reads the same
  bytes it would have. `instrument="auto"` picks Bedrock up when `botocore` is
  installed; the patch sits under every boto3 call in the process and answers
  in one dict lookup for all of them but these four.
- **Provider named from the client's `base_url`, with per-provider logic**
  (`integrations/providers.py`). Groq, xAI, Cerebras, OpenRouter, Sarvam,
  DeepInfra, Azure, Ollama, DeepSeek, Modal and others are all the `openai`
  SDK, so `Message.provider` said `openai` for every one. Resolution order:
  `register_provider(name, hosts=/match=, adapt=)`, then
  `ODYSSEY_PROVIDER_HOSTS=host=name,...`, then a built-in host table, then the
  bare hostname. An `adapt` hook rewrites the assembled assistant message for
  one provider's quirks; one that raises is counted and the unadapted turn is
  recorded. `reasoning_content`/object-shaped `reasoning` are normalized for
  every provider. Gemini reports `vertex` for a Vertex AI client.
- **A voice call's provider calls land in one linked journey.** LiveKit's and
  Pipecat's `attach()` open `<journey_id>.llm` — the call's tags plus
  `parent_journey_id` — for the provider calls the session's tasks make
  (the main LLM, a filler model, a LangGraph node), instead of one unlinked
  journey per LLM call or a second copy of the conversation inside the call
  journey. Linked, not ambient: `odyssey.current()` and `journey()` are
  unchanged, an explicit `journey()` still wins, and a provider call made after
  the call ended opens its own journey. `attach` must run before
  `session.start()`; `record_provider_calls=False` turns it off. History
  offsets are kept per SDK client, so several conversations sharing the journey
  do not resync each other into silence.
- **`odyssey.init()` is now the *only* line an application adds** —
  `instrument` defaults to `"auto"` (it was `()`, i.e. nothing; see
  "Changed" below for the behavior change that implies). `"auto"` patches
  every provider SDK that is actually installed — `anthropic`, `openai`
  (including every OpenAI-compatible gateway, same SDK shape), `google-genai`
  — and registers LangChain's handler process-wide, so a provider-calling app
  records with no import to swap and no `callbacks=` threaded through each
  `invoke()`. New `ODYSSEY_INSTRUMENT` env var / `instrument=` argument accept
  `"auto"`, `"all"` (adds the OTel bridge), `"none"`/`()`, a single target
  name, or any list mixing them (`["auto", "otel"]` is the common one) —
  resolved by `client._resolve_instrument`, deduplicated and order-preserving.
  Presence is probed with `importlib.util.find_spec` (plus a `sys.modules`
  check), so asking "is `anthropic` installed" never costs the import of
  `anthropic` in a process that does not use it. An *expanded group* skips a
  missing package silently; an *explicitly named* target is always attempted,
  so a typo or a missing extra is reported through `odyssey.health()` instead
  of vanishing. `livekit`/`pipecat` are recognized but not attachable from
  `init()` (they need an object the app owns) — naming one raises with the
  `attach(...)` call to write instead of "unknown target".
- **Process-wide attachment for LangChain and the OTel bridge** —
  `integrations/langchain.instrument()`/`uninstrument()` register the handler
  through `langchain_core.tracers.context.register_configure_hook` (the same
  mechanism LangSmith attaches through, `inheritable=True` so a run started in
  a child thread/task is still covered), which is what makes a LangGraph node
  that never forwards `config` recordable at all. `integrations/otel.
  instrument()`/`uninstrument()` attach `OdysseySpanProcessor` to the global
  `TracerProvider` (installing one only when the process has none — the
  default global provider is a proxy with nothing to attach to; an existing
  provider is used as-is, never replaced), and `OdysseySpanProcessor.shutdown()`
  now actually detaches, since a `TracerProvider` offers no processor removal.
  `otel` is deliberately **excluded** from `"auto"`: a process running both it
  and a patched provider client records the same call twice under two
  journeys, and `opentelemetry-sdk` is a common transitive dependency nobody
  chose. Opt in with `instrument=["otel"]` or `"all"`.
- **Double-capture guard** (`integrations/_reentry.py`) — with `"auto"` on, an
  app that still uses the explicit drop-in client also has the in-place patch
  active underneath it, and the proxy's `create` calls the patched real method:
  without a guard the assistant's turn lands in the corpus twice, with two
  fresh `event_id`s the fold cannot dedupe. A `ContextVar` (not a thread local
  — the async wrappers await inside the guarded region) makes the outermost
  attachment the one that records; every provider wrapper now runs its capture
  inside `with outermost() as mine`. The outermost one wins because it sees the
  arguments the application actually passed.
- **Pipecat capture** — new `odyssey.integrations.pipecat`:
  `attach(task, journey_id=...)` on a `PipelineTask`, or
  `observers=[observer(journey_id=...)]` on the construction path. Implemented
  as a `BaseObserver` rather than a provider wrapper on purpose: which service
  sits in Pipecat's LLM slot is a deployment choice (`OpenAILLMService`,
  `AnthropicLLMService`, `GeminiMultimodalLiveLLMService`, a gateway), so
  patching a provider SDK would capture some deployments and silently miss
  others. Consumes `TranscriptionFrame` (never `InterimTranscriptionFrame` —
  that fires per partial hypothesis and would spool prefixes of one sentence),
  `LLMFullResponseStartFrame`/`LLMTextFrame`/`LLMFullResponseEndFrame`
  assembled into one turn per response (never one per chunk),
  `FunctionCallInProgressFrame`/`FunctionCallResultFrame` correlated by
  `tool_call_id`, `MetricsFrame` TTFB/processing time as `voice` latency
  events, `StartInterruptionFrame`/`InterruptionFrame` marking the interrupted
  reply truncated rather than trainable, and `EndFrame`/`CancelFrame` closing
  the journey so it folds. `on_push_frame` fires once per *hop*, so every
  frame is recorded at most once keyed on `frame.id`, held in a bounded ring —
  otherwise a six-processor pipeline would multiply the corpus by its own
  length. New `odyssey[pipecat]` extra (`pipecat-ai>=0.0.60`); the base class
  is imported lazily and falls back to a plain object when absent.
- **`SCHEMA_VERSION` `2.0` → `2.1` — timing and provenance on the
  wire** (additive MINOR, both directions safe: every field is optional and
  defaults to `None`, so a 2.0 shard decodes under 2.1 unchanged and a 2.0
  reader ignores the new keys the way a 1.0 reader ignored 1.1's). `Message`
  gained `latency_ms` (wall time of the provider call, on the *response* turn
  only — a request has no duration, and putting the pair's latency on both
  halves double-counts for anything summing the column), `ttft_ms` (streamed
  completions and voice, `None` for a non-streamed call where it would be
  indistinguishable from `latency_ms`), and `provider` (the SDK
  behind the call, distinct from the event's `model_id` — one provider serves
  many models, and an OpenAI-compatible gateway serves models that are not
  OpenAI's). `JourneyHeader` gained `framework`
  (`"livekit"`, `"pipecat"`, `"langchain"`, `"otel"`, or `None` for a directly
  wrapped provider client — "which integration is actually feeding the corpus",
  otherwise only inferable from the shape of what arrived). Agent identity is
  deliberately **not** a schema field: what an agent id means differs per
  deployment, so it stays a caller tag in `journey_metadata` (`attach(...,
  agent_id=...)` lands there like any other keyword), where a handoff that
  retags it already rides as a per-event delta. Timing is measured in
  the shared `integrations/_timing.py` (`Timer`, `perf_counter`-based so a
  wall-clock adjustment mid-call cannot produce a negative duration; `stamp()`
  never overwrites a value an integration that knew better already set) and
  wired through all three provider bases plus the Anthropic sync/async
  streaming wrappers. `jsonl.py` decodes the timing fields through an
  `_opt_float` helper — a string or null from a third-party object degrades
  that one field to `None` rather than taking the whole turn down. Golden
  fixture regenerated at `2.1` with `framework` in the header, a stamped
  assistant turn, and a latency-carrying `voice` event.
- **LiveKit framework tag and latency events** — the header now carries
  `framework="livekit"`. `metrics_collected` readings are recorded
  as `voice` latency events (LLM TTFT, TTS TTFB, EOU delay, STT/processing
  duration, with the stage named in metadata), and an LLM TTFT reading is also
  pipelined onto the next assistant turn's `ttft_ms`.
- `services/api` now maintains its own SQLite read index (`packages/odyssey-store`,
  a new shared schema/connection-helper package) instead of scanning the
  filesystem on every request — `GET /journeys` used to re-walk
  `journeys_dir` and re-fold every shard from scratch per request, an
  O(n²)-shaped cost as journey count grew. A background thread (default
  every 5s, `ODYSSEY_API_INDEX_INTERVAL_SECONDS`) incrementally reindexes
  only files that changed since last indexed (tracked via an
  `indexed_files` manifest keyed by `(mtime, size)`); metrics shards are
  tailed by byte offset rather than re-parsed whole; export shards are
  hashed once, not per request. `GET /journeys`, `GET /metrics`,
  `GET /exports`, `GET /products` all now read from the index; new
  `GET /journeys/counts` and `GET /metrics/counts` endpoints return
  product/project/date breakdowns via indexed `GROUP BY` queries. New
  `odyssey api reindex` CLI command forces an immediate full pass. Both
  Python and JS SDKs regenerated (`counts()` added to the journeys/metrics
  resources); the codegen scripts also gained a duplicate-generated-method-name
  guard, since two no-path-param routes on one resource (`/journeys` and
  `/journeys/counts`) previously would have silently clobbered each
  other's method name.

- `services/collector`'s product/tenant roster moved off a hand-edited
  `products.json` file onto the same shared SQLite file `services/api`'s
  index uses (`ODYSSEY_DB_URI`), with hash-only `api_key` storage (SHA-256,
  never the plaintext, at rest anywhere) and a new `--create-product`/
  `--list-products`/`--revoke-product`/`--rotate-product`/
  `--migrate-products-from-json` CLI. Auth checks go through an in-memory
  cache of the whole `products` table (default 60s TTL,
  `ODYSSEY_COLLECTOR_AUTH_CACHE_TTL_SECONDS`), refreshed on a background
  thread, with a direct DB query on a cache miss so a freshly-created
  product authenticates immediately. The old `--products-file`/
  `--init-products-file`/`--add-product-file` flags and
  `ODYSSEY_COLLECTOR_PRODUCTS_FILE` are removed entirely — existing
  deployments must run `--migrate-products-from-json` once before
  upgrading. A corrupt/unreadable shared DB file now makes both services
  refuse to start with a clear error rather than ever being auto-deleted,
  since the file holds real tenant credentials, not just a rebuildable
  cache. See `docs/superpowers/specs/2026-09-05-api-sqlite-index-design.md`
  for the full design.

### Changed

- **The web dashboard no longer forwards `ODYSSEY_API_AUTH_KEY`.** It sent the
  server's own key on every request, so anyone who could reach the dashboard
  read every product. Users now sign in; set the key on `services/api` only.
- **Adding a journeys column re-indexes journeys.** The index forgets which
  shards it has read when a new column appears, so existing rows get the new
  fields instead of keeping NULLs.

- **`odyssey.init(instrument=...)`'s default changed from `()` to `"auto"`** —
  a process that has a provider SDK installed now records that provider's
  calls after `init()` alone, where before it recorded nothing until the app
  swapped an import or passed `instrument=[...]`. This is the behavior change
  behind "one integration point", and it is deliberately opt-*out*:
  `instrument="none"` (or `ODYSSEY_INSTRUMENT=none`, or `()`) restores the old
  do-nothing default, and `ODYSSEY_ENABLED=false` still disables capture
  wholesale. The explicit drop-in clients are unchanged and still the clearer
  thing to read in a traceback — they are just no longer something a
  deployment has to remember, and the new `_reentry` guard means having both
  attached records one turn, not two.
- **`init()` now picks its default sink from `ODYSSEY_ENDPOINT`** — set, and
  drained journeys go to `HttpSink()` (the collector); unset, they land in
  `out_dir` through `FileSink` exactly as before. Having to *also* write
  `sink=HttpSink(...)` in application code made a deployment concern into a
  code change when the endpoint was already configured out of process. A
  malformed endpoint falls back to the file sink and counts the failure
  (visible in `odyssey.health()`) rather than raising — `init()` must never
  take the application down over a typo in an env var.

### Fixed

- **A LangChain run and the provider patch under it recorded the same turn
  twice.** `ChatOpenAI` calls the `openai` SDK, so with `auto` both the handler
  and the patch captured it, into different journeys. The handler now runs
  inline and marks each model run; every provider patch skips a call made while
  such a run is in progress. A mark names its handler and run and counts only
  while that run is still going, so one left in a context that never saw the
  run end cannot silence capture for the rest of the task.
- **LangChain turns now carry `provider` and timing.** The handler records
  the turn and the provider patch underneath skips the call, so nothing was
  left to fill in `provider`, `latency_ms` or `ttft_ms` — a LangChain corpus
  looked like it had been recorded by a client that could not time anything.
  The patch still writes no turn, but it measures the call and reports what
  only it can see to the handler's run
  (`_reentry.report_framework_call` → `_Handler.observed` →
  `_Recorder.note_provider_call`), which stamps it onto the assistant turn.
  Streamed runs report their time-to-first-token once the stream is drained; a
  measurement arriving after its run ended is dropped rather than stamped onto
  the next one.
- **`init(project=...)` now reaches every journey, not only hand-opened
  ones.** The tag was seeded inside `capture.journey()`, and every
  integration — `livekit`, `langchain`, `otel`, `pipecat` — builds its own
  `JourneyContext`, so the integration-recorded corpus carried no `project`
  and indexed with a NULL project column. Seeded now by
  `JourneyContext._tags()` when the header is built; a caller-supplied
  `project` still wins.
- **A LangChain run inside an ambient journey joins it.** The handler keyed
  every top-level run on LangChain's own run id and never consulted
  `current()`, so a graph invoked during a voice call landed in a second
  journey under a uuid appearing nowhere else. It now borrows the bound
  context and never terminates one it borrowed. Standalone runs are unchanged.
- **Process-wide `langchain`/`otel` attachment can tag what it opens.**
  `instrument()` built its handler/processor with no arguments, so those
  journeys carried nothing saying which service produced them. Both now take
  `data_source=`/`metadata=`, and `init(instrument_metadata=...)` passes
  metadata through — needed because `instrument()` is idempotent and `init()`'s
  `auto` attaches first.
- **`framework` is set for `langchain` and `otel`.** The field documented both
  values and no code path produced them.
- **A background drain that failed every tick was completely silent.**
  `IntervalDrainer._loop` kept each tick's `DrainResult` in `last_result` and
  did nothing else, so a sink rejecting every batch — a collector answering
  401 because no API key was configured, a wrong `ODYSSEY_ENDPOINT` — ticked
  forever with nothing logged and nothing counted: `odyssey.health()` reported
  `capture_errors: 0` while the spool grew without bound and no journey ever
  reached the collector. Recording looked healthy because, locally, it was.
  `IntervalDrainer` now takes (and exposes, rebindable) an `on_result`
  callback, `Client` wires `_note_drain_result` into it, and a failed drain is
  counted through the same `note_error` path every other swallowed failure
  uses — surfacing as a new `DrainFailed` entry in
  `health()["stats"]["recent_errors"]`. Not raised: a failed drain leaves the
  watermark and the events in place, which makes the next tick the retry. A
  callback that itself raises is swallowed too — reporting the failure must
  not become the failure.
- `services/api`'s `GET /journeys` (and `GET /journeys/{id}`) and
  `GET /metrics` both returned an empty list against a product-scoped
  `services/collector` deployment (`--products-file`) even with data
  present on disk — `repositories/filesystem.list_journeys`/
  `find_journey_path`/`list_metrics` only walked the flat
  `<journeys_dir>/<date>/<journey_id>.jsonl` / `<journeys_dir>/metrics/*.jsonl`
  layout, so the product-slug directory a product-scoped collector writes
  into (`<journeys_dir>/<product_slug>/...`) was silently skipped (its name
  doesn't parse as an ISO date). All three now also walk product-slug
  subdirectories. Also fixed in the same pass: `domain.journeys.
  list_journeys_with_status` was re-deriving each shard's path by hand
  (`journeys_dir / date / f"{id}.jsonl"`) instead of resolving it through
  `find_journey_path`, which silently broke `complete` status for any
  product-scoped journey even once listing itself was fixed.

- `services/api`'s `GET /metrics` 500ed instead of returning snapshots once
  real product-scoped metrics data was present, because some on-disk
  snapshots (older probe payloads) are missing `MetricsSnapshotOut`'s
  required `ts`/`os` fields. `routers/metrics.list_metrics` now skips a
  snapshot that fails schema validation instead of letting the
  `pydantic.ValidationError` propagate into a 500 for the whole response —
  same "malformed entries don't take down the rest" defensiveness
  `domain.list_metrics` already applies to unparseable JSON lines.

### Changed

- `odyssey-collector.service` (repo root) and
  `docs/runbooks/run-services.md`'s unit template no longer set
  `ProtectSystem=strict`/`ReadWritePaths`/`PrivateTmp` — a deliberate
  deployment choice to run without filesystem-hardening directives
  entirely, rather than maintain them. The underlying bug they'd
  triggered (`_store`'s temp-dir scratch write 500ing every journey
  ingest under `strict`) is already fixed in code regardless — `_store`'s
  scratch dir lives under `data_dir` now, not the system temp dir — so
  removing these directives is a deployment simplification, not a
  regression.

- `docs/runbooks/run-services.md` now also covers `apps/web` in
  production (`pnpm --filter @odyssey/web build` + `next start`, its own
  systemd unit) — previously only `services/api`/`services/collector`
  were covered and `apps/web` was explicitly out of scope. Both commands
  verified against this repo (`pnpm build` succeeds, `next start` serves
  a real `200`).

- **BREAKING**: `services/collector`'s `Project` auth concept renamed to
  `Product` — `--keys-file`/`ODYSSEY_COLLECTOR_KEYS_FILE` →
  `--products-file`/`ODYSSEY_COLLECTOR_PRODUCTS_FILE`, the JSON shape's
  `"projects"` key → `"products"`, `--init-keys-file`/`--project-slug`/
  `--project-name` → `--init-products-file`/`--product-slug`/
  `--product-name`, `GET /projects` → `GET /products`,
  `config.project_for_key()` → `config.product_for_key()`. A clean rename,
  no alias for the old names — nothing outside this repo has integrated
  against them yet (see
  `docs/superpowers/specs/2026-09-02-product-project-metrics-design.md`).
  Storage layout (`<data_dir>/<slug>/<date>/...`) is unchanged, `slug`
  just belongs to a `Product` now. `--api-key` (single-shared-key mode)
  is untouched — it was never project/product-scoped.
- `packages/odyssey-core/src/odyssey/sinks.py`'s `HttpSink` transport
  extracted into a standalone `HttpTransport` class (connection reuse,
  gzip, backoff/retry-after handling) — no behavior change for `HttpSink`
  itself, but it's now reusable by other stdlib-`http.client` senders in
  this package (the new metrics reporter below is the first).
- **BREAKING**: `SCHEMA_VERSION` bumped `1.1` → `2.0` (item 0′.4). Added a new
  `"voice"` `EventKind` and `VoiceEvent` payload (`voice_kind`, `text`,
  `confidence`, `latency_ms`, `metadata`) for STT/TTS/barge-in/latency
  signals, wired into `integrations/livekit.py`. A schema-1.x reader has no
  branch for `"voice"` and cannot safely ignore an unrecognized kind the way
  a 1.0 reader ignored 1.1's new header keys, so `jsonl.py`'s major-version
  gate now refuses any file declaring a `1.x` (or earlier) schema version. No
  migration tool ships with this change — a schema-1.x `*.jsonl` shard on
  disk simply stops parsing under this reader.
- `HttpSink` (item 1.7) now reuses one `http.client.HTTPConnection` across
  `send()`/`send_batch()` calls instead of opening a fresh connection per
  journey — `services/collector`'s `_Handler.protocol_version = "HTTP/1.1"`
  opts in server-side. Draining N journeys in one process now costs one
  TCP/TLS handshake, not N; a dropped keep-alive connection is retried once
  transparently.
- `packages/odyssey-core`'s `pyrefly` config now permanently checks `tests/`
  as well as `src`/`scripts` (item 9.10). Turning this on surfaced 200
  errors, not the ~157 previously estimated: 4 were real type-safety bugs in
  `src/` (a too-narrow `_guard` callback signature and some loosely-`str`-typed
  fields in `integrations/langchain.py` that should have been the real
  `Role`/`TerminationReason` literals), fixed properly rather than
  suppressed. The remaining 196 were `tests/` narrowing gaps — `Optional[...]`
  fields accessed without narrowing first — fixed per call site with
  `assert x is not None` / `(x or {})[...]` idioms, plus a couple of test
  helper signatures widened to their real `Literal` types.

### Fixed

- **`odyssey-collector.service`'s `ProtectSystem=strict` was silently
  breaking every journey ingest** — `_Handler._store` writes each posted
  batch to a `tempfile.TemporaryDirectory()` scratch file to validate it
  before appending (`services/collector/src/odyssey_collector/server.py`),
  but `ProtectSystem=strict` remounts `/tmp` read-only along with
  everything outside `ReadWritePaths`, so every `POST
  /journeys/<id>/events`/`/batch/events` 500'd with "no usable temporary
  directory" while `POST /metrics` (no temp file in its path) kept
  succeeding — a deployment-reported symptom, reproduced against the code
  before fixing. Fixed belt-and-suspenders: `_store`'s scratch dir now
  lives under `data_dir` itself (`tempfile.TemporaryDirectory(dir=base)`)
  rather than the system temp dir — the one path this service already
  must write to, so it no longer depends on `/tmp` at all — and
  `PrivateTmp=true` is also set on the unit in case anything else in the
  process needs `/tmp`. New tests cover both an unusable system temp dir
  and that no scratch directory leaks into `data_dir` after a request.
  Both `odyssey-collector.service` and `docs/runbooks/run-services.md`'s
  unit template updated to match.

### Added

- **`odyssey-collector --add-product-file`** — growing an already-running,
  product-scoped deployment's roster previously meant hand-editing the
  `--products-file` JSON on the box. New `_add_product` appends a product
  (a fresh `secrets.token_urlsafe(32)` `api_key`, same generation `--init-
  products-file` uses) to an existing roster, refuses a `slug` already
  present, and refuses to run at all if the file doesn't exist yet
  (bootstrapping stays `--init-products-file`'s explicit job, not an
  implicit side effect here). Mirrors `--init-products-file`'s CLI shape
  exactly — prints the new key once, doesn't start the server, no
  `ODYSSEY_COLLECTOR_*` env var equivalent (same one-shot-action
  reasoning). New tests cover append, duplicate-slug rejection, and
  missing-roster rejection; verified end to end against a real CLI
  process (init → add → duplicate rejected → missing-file rejected, all
  matching documented behavior).

- **`services/collector` opt-in per-request access logging** —
  `_Handler.log_message` was a hardcoded no-op (deliberately quiet
  stdout), with no way to see individual requests short of editing code.
  New `--debug`/`ODYSSEY_COLLECTOR_DEBUG` flag routes one log line per
  request (client, method, path, status) through a dedicated
  `odyssey_collector.requests` logger — off by default (unchanged, silent
  behavior when not set), visible via `journalctl -u odyssey-collector -f`
  or stdout when enabled. `main()` only calls `logging.basicConfig()` when
  debug is on, so nothing about default startup output changes. New tests
  cover both the off-by-default silence and the on-when-enabled log line;
  verified end to end with a real running CLI process (`--debug` producing
  real log lines, no flag producing none).

- **`GET /metrics` on `services/api` + a `apps/web` dashboard page** —
  exposes `services/collector`'s `POST /metrics` host telemetry snapshots
  (opt-in via `ODYSSEY_COLLECT_METRICS`, off by default) through the read
  API and a new `/metrics` page, closing the scope cut the original
  Product/Project/metrics design explicitly deferred ("no route reads
  `/metrics` data"). New `MetricsSnapshotOut` DTO in `odyssey_schemas`;
  `repositories/filesystem.list_metrics` reads
  `<journeys_dir>/metrics/*.jsonl` (mirrors `services/collector`'s
  storage path exactly, skips malformed lines rather than raising, same
  defensiveness as journey-shard folding), a thin `domain/metrics.py`
  passthrough, `routers/metrics.py` (`GET /metrics` → `List[MetricsSnapshotOut]`),
  registered in `main.py` behind `require_api_key` like every other data
  route. Deliberately only the flat, non-product-scoped layout, same
  documented scope cut `/journeys` already has. Both SDKs and `apps/web`
  regenerated a matching `metrics` resource/page (`sdk/python`,
  `sdk/javascript` codegen; `apps/web/src/app/(dashboard)/metrics/page.tsx`
  mirrors the existing `runs`/`exports` pages exactly, `Nav.tsx` gained a
  `Metrics` link). `client.py`/`client.ts` in both hand-written SDK
  wrappers updated to register the new resource (codegen only emits
  `resources/*`, not the top-level client wiring). `ODYSSEY_METRICS_INTERVAL`'s
  default lowered from 300s to 30s. Verified end to end against a real
  running `services/collector` + `services/api` + `apps/web` stack: a real
  host snapshot posted to the collector, read back through `GET /metrics`,
  and rendered in the server-rendered `/metrics` page HTML.
- **`services/api` optional bearer-token auth** — previously had none at
  all. `ODYSSEY_API_AUTH_KEY` env var / `--api-key` CLI flag on
  `odyssey api serve`, checked via `Authorization: Bearer <key>` on every
  route except `GET /health` (always open, for monitoring/liveness
  probes), open by default when unset — matches prior (unauthenticated)
  behavior exactly. Deliberately not named `ODYSSEY_API_KEY` — that name
  already belongs to `packages/odyssey-core`'s `HttpSink` (a different,
  client-side setting). Implemented with `fastapi.security.HTTPBearer` +
  `secrets.compare_digest` (not a raw `Header()` param — that leaked a
  spurious `authorization` parameter and `422` response into every
  route's OpenAPI schema) — `HTTPBearer` also adds the RFC-required
  `WWW-Authenticate: Bearer` header on a 401 and makes the scheme name
  case-insensitive. Both SDKs (`sdk/python`, `sdk/javascript`) gained a
  matching `ODYSSEY_API_AUTH_KEY` env var fallback for their existing
  `api_key`/`apiKey` constructor parameter; `apps/web`'s `apiClient()`
  passes it through (server-side only — confirmed it can never reach the
  browser bundle, and the app has zero client components to leak it
  through anyway). New tests across all four members proving 401 without
  auth, 200 with the right key, 401 with the wrong key, `/health` staying
  open even when a key is configured, and byte-for-byte unchanged
  behavior when no key is set at all. `services/api/openapi.json`
  regenerated (the only file the new security scheme touches — both SDK
  generators ignore header/security params, so no generated resource
  code moved). Verified end to end against a real running server.
- **`odyssey.init(project=...)`** (`packages/odyssey-core/src/odyssey/project.py`,
  `resolve_project()`) — tags `JourneyHeader.journey_metadata["project"]`
  with which repo/codebase a capturing process belongs to: explicit
  argument wins, then `ODYSSEY_PROJECT`, then `.git/config`'s
  `[remote "origin"]` URL (parsed with stdlib `configparser`, no `git`
  subprocess), then the cwd's directory name as the always-succeeding
  fallback. `odyssey.init(project=None)` explicitly opts out (no `project`
  key written at all) — same `_UNSET` sentinel trick `drain_interval_set`
  already uses to distinguish "not given" from "given as `None`". Purely
  descriptive metadata, never an auth boundary — unrelated to
  `services/collector`'s `Product` concept below despite the similar word
  (see `docs/environment-variables.md`'s "Naming collision" section).
- **`odyssey.init(collect_metrics=..., metrics_interval=...)`**
  (`packages/odyssey-core/src/odyssey/metrics.py`, `MetricsReporter`) —
  opt-in, off-by-default host telemetry. When enabled
  (`ODYSSEY_COLLECT_METRICS`/`collect_metrics=True`, default `False`), a
  background daemon thread modeled directly on `spool.IntervalDrainer`
  posts one OS/CPU/mem/disk snapshot (`build_snapshot()` — stdlib
  `platform`/`os.cpu_count`/`shutil.disk_usage`, plus Linux-only memory
  from `/proc/meminfo`, simply omitted elsewhere) to `POST /metrics` on
  the collector every `metrics_interval` seconds (`ODYSSEY_METRICS_INTERVAL`,
  default `300`). Reuses the new `HttpTransport` extraction above for
  connection reuse/gzip/backoff. Failures are counted (`Client.stats`),
  never raised — a metrics POST failure never crashes the host (ADR
  0004). When disabled, no code in this module runs and nothing leaves
  the process.
- **`POST /metrics`** on `services/collector` — the server side of the
  opt-in metrics channel above. Same auth path as every other POST
  (`--api-key` or a `--products-file` key); adds `public_ip` server-side
  from `self.client_address[0]` (the real TCP peer address — the SDK
  never sends or determines its own public IP). Stores one line per
  snapshot at `<data_dir>/<product_slug>/metrics/<date>.jsonl` in
  product-scoped mode, `<data_dir>/metrics/<date>.jsonl` in
  single-shared-key mode — its own subdirectory, never mixed into a
  journey shard file. `prune.py` is unaware of `metrics/` in this pass.
- **`docs/environment-variables.md`** — every `ODYSSEY_*` variable in the
  repo, grouped by which process reads it (capture layer,
  `services/collector`, `services/api`, `apps/web`), with the
  `ODYSSEY_API_KEY` (client, sent to a collector) vs
  `ODYSSEY_COLLECTOR_API_KEY` (server, required by a collector) naming
  collision called out explicitly. Also documents a real finding:
  `ODYSSEY_DRAIN_INTERVAL` is declared but not currently reachable
  through `odyssey.init()`'s public API (`init()`'s own `drain_interval`
  parameter always defaults to a concrete `30.0`, so `resolve()`'s
  env-var branch never runs) — verified by setting the env var and
  calling `resolve()` with no arguments. Notes `ODYSSEY_WIRE_DIR`/
  `ODYSSEY_ALL_STEPS`/`ODYSSEY_SYSTEM_PROMPT` (named in `docs/WORKING.md`)
  belong to a LiveKit deployment in the separate `super` repo, not to
  anything implemented here — confirmed via repo-wide grep, zero hits.
- **`odyssey-collector --init-keys-file`** — bootstraps a real
  `--keys-file` roster (one project, a fresh `secrets.token_urlsafe(32)`
  `api_key`, printed once) and exits without starting the server. A
  deployment following `docs/runbooks/run-services.md` hit
  `_load_keys_file`'s `FileNotFoundError` on startup after pointing
  `ODYSSEY_COLLECTOR_KEYS_FILE` at a path that was never created;
  `_load_keys_file` deliberately still refuses to start on a missing,
  empty, or malformed roster (a silently-created empty/placeholder file
  would look identical to "no keys configured" and every request would
  just 401 with no explanation), so this adds a safe, explicit, one-shot
  way to create a real one instead — never a side effect of `serve`, and
  deliberately with **no** `ODYSSEY_COLLECTOR_*` env var equivalent
  (giving it one would make every `Restart=on-failure` restart re-run the
  bootstrap and restart-loop once the file exists). Refuses to overwrite
  an existing file. 3 new tests; verified end to end against a real
  server (bootstrap → start with `--keys-file` → the generated key
  authenticates, a wrong key doesn't).
- **`docs/runbooks/run-services.md`** — how to run `services/collector`
  and `services/api` in production: a systemd unit for the collector
  (stdlib `ThreadingHTTPServer`, not WSGI/ASGI — gunicorn does not apply
  to it), and two verified options for the API — `uvicorn --workers N`
  (no new dependency) or gunicorn with `uvicorn.workers.UvicornWorker`
  (new optional `prod` extra on `services/api`, `gunicorn>=23`). Both
  commands actually run against this repo before being documented.
- `services/api`'s `prod` optional-dependency extra (`gunicorn>=23`) —
  only pulled in by `uv sync --extra prod`, not part of the base install.
- `integrations/langchain.py` — `OdysseyCallbackHandler()` for LangChain
  (optional `odyssey[langchain]` extra), one flat journey per top-level
  `run_id`.
- `odyssey.pii` — regex-based `scan_pii`/`redact_pii` for content-level PII
  (email/phone/credit card with Luhn check/SSN), wired into
  `data_preparation`'s `clean_dir`/`validate_dir` as opt-in.
- Sampling: `ODYSSEY_SAMPLE_RATE` / `Config.sample_rate`, one coin-flip per
  journey at open time.
- `HttpSink` gzip compression (default on) and client-side `Retry-After`
  backoff on HTTP 429; `services/collector` decompresses accordingly.
- `data_preparation`'s `collect_from_object_store()` — S3-compatible raw-layer
  collection (optional `odyssey-dataprep[s3]` extra), wired into
  `odyssey data collect --bucket`.
- `spool.gc()` / `odyssey spool prune` and `services/collector`'s
  `prune.py` / `python -m odyssey_collector.prune` — retention/TTL for
  fully-drained shards and stale date partitions, operator-invoked only.
- `integrations/anthropic.py`: async streaming capture (item 0′.5) —
  `AsyncAnthropic.messages.stream()` now records the assembled final message,
  matching the existing sync `messages.stream()` behavior.
- `services/collector`: server-side idempotency (item 1.9) — `_store()` skips
  any `event_id` already committed to the destination file, so a retried
  `HttpSink` POST no longer double-writes the raw layer.
- `integrations/gemini.py` (item 0.9) — drop-in `Client` for `google-genai`
  (optional `odyssey[gemini]` extra), sync (`client.models`) + async
  (`client.aio.models`) + opt-in `instrument()` patch. New
  `builders.messages.messages_from_gemini` parser for Gemini's
  `Content`/`parts` shape (`function_call`/`function_response` parts,
  `thought` parts → `Message.reasoning`).
- LangGraph compatibility (item 0′.2) — no new code: verified that a
  compiled `StateGraph`'s `invoke()`/`ainvoke()` and every node (including
  `langgraph.prebuilt.ToolNode`) dispatch through the same
  `on_chain_start`/`on_chain_end`/`on_llm_*`/`on_tool_*` callback tree the
  existing `OdysseyCallbackHandler()` already records, against real
  installed `langgraph`/`langchain-core`.
- `services/collector`: project scoping (item 1.6) — a `projects` roster
  (`--keys-file`/`ODYSSEY_COLLECTOR_KEYS_FILE`, JSON `{"projects":
  [{"slug", "name", "api_key"}, ...]}`), mutually exclusive with the
  existing single shared `api_key`. Each project's key writes into its own
  `<data_dir>/<slug>/<date>/` partition — structural isolation, not just an
  access check on shared storage. New `GET /projects` (any registered key)
  lists `{slug, name}` for the roster, never keys.
- `integrations/otel.py` (items 0.11/0′.3) — `OdysseySpanProcessor()`, an
  `opentelemetry.sdk.trace.SpanProcessor` (optional `odyssey[otel]` extra).
  One journey per OTel trace; a span becomes a `Message` only when it
  carries `gen_ai.*` content, checked across the three shapes actually
  emitted in practice (`gen_ai.input.messages`/`.output.messages`
  attributes, `gen_ai.content.prompt`/`.completion` events, legacy
  `gen_ai.prompt`/`.completion` attributes). Other instrumentation
  vocabularies (OpenInference, etc.) are an explicit, documented scope cut.
- `data_preparation`'s `augmentation.paraphrase_journey`/
  `.generate_synthetic_negative` (item 3.5, optional `odyssey-dataprep[llm]`
  extra) — LLM-backed paraphrase and synthetic-negative generation, both
  opt-in and off by default. `paraphrase_journey` rewords only real user
  turns, keeping the assistant's trainable output untouched.
  `generate_synthetic_negative` emits a `superseded`-then-`trainable` step
  chain — the shape `odyssey.dpo.dpo_pairs` looks for. Wired into
  `odyssey data augment --paraphrase N --synthetic-negatives`.
- Cross-journey payload batching (item 1.7) — `HttpSink.send_batch()` posts
  several journeys' events in one `POST /batch/events` request instead of
  one POST per journey; `services/collector` validates and stores each
  journey independently through the same path a single-journey POST uses
  and reports a per-journey `{"ok": true|false, ...}` result. `drain()`
  gains `batch_size` (`Spool.push(..., batch_size=N)`,
  `odyssey.init(drain_batch_size=N)` / `ODYSSEY_DRAIN_BATCH_SIZE`), opt-in
  and defaulting to `1` (today's per-journey behavior, unchanged for a sink
  without `send_batch`). Every journey's watermark still advances or
  retries off *that journey's own* reported outcome, never off other
  journeys in the same batch — resolves the earlier "needs a redesign of
  `drain()`'s per-journey semantics for partial-batch failure" concern
  rather than working around it.

- `training/checkpoints.py`'s `upload_checkpoint()` (item 5.9) — uploads a
  `soup train --output` checkpoint dir's bytes to an S3-compatible object
  store (`odyssey-training[s3]` extra, `boto3` lazily imported only when
  no `client=` double is injected — the same seam `data_preparation`'s
  `collect_from_object_store` (item 1.10) uses), returning
  `{uri, files, manifest_sha256}`. `experiments.write_experiment_manifest`
  gained `checkpoint_uri`/`checkpoint_sha256` params to record that
  pointer, per ADR 0002's "git holds the recipe and the hash, the object
  store holds the bytes." New `odyssey train upload-checkpoint` /
  `odyssey train record-experiment --checkpoint-uri/--checkpoint-sha256`.
  Closes Step 5.

- `training/models_registry.py`'s `register_model()` (item 6.1) — writes
  `models/registry.yaml` entries (`name -> version -> sha256 -> URI ->
  base model -> corpus version`, per `docs/STRUCTURE.md`'s schema),
  idempotent on `(name, version)` — replaces in place rather than
  duplicating, mirroring `data_preparation`'s `datasets.update_registry`.
  `sha256`/`uri` are meant to be `checkpoints.upload_checkpoint`'s own
  output (item 5.9). New top-level `odyssey model register` CLI group.
- `models_registry.write_model_card()` (item 6.2) — `models/cards/<name>
  -v<version>.md`, mirroring `datasets.write_card`'s provenance + policy
  shape; `promote_model()`/`resolve_model()`/`export_model()` (item 6.4)
  — a named alias (default `"production"`) points at a registered
  version, kept separate from registering it in the first place;
  `export_model()` downloads that version's checkpoint bytes via a new
  `checkpoints.download_checkpoint()` (the inverse of `upload_checkpoint`)
  and verifies the result against the registry's own recorded `sha256`.
  Deliberately does not convert to a serving format (GGUF/ONNX/
  safetensors) — real, format-specific tooling with no named consumer
  yet, the same scope cut 0.11/3.5 got before either had one. New
  `odyssey model card`/`promote`/`export` commands. Closes Step 6.

- **New `evaluation/` workspace member (`odyssey-eval`), closing Step 7.**
  Offline evaluation harness — item 7.1's `runner.py` (load a
  `benchmarks/*.yaml` suite + a caller-produced completions JSONL + a
  metric, score, aggregate) and `harness.py` (write `reports/*.json`/`*.md`
  from `reports/templates/`). No live model-serving path exists in this
  repo, so the harness never calls a model itself — same "operate on an
  already-produced shard" shape `odyssey sft`/`odyssey dpo` already have.
  `judges.py` (LLM-as-judge, named in `docs/STRUCTURE.md`) is deliberately
  **not built** — same explicit-deferral treatment items 0.11/3.5 got
  before a named consumer existed.
- `eval_datasets.py` (item 7.2) — frozen eval set manifests/registry/cards,
  mirroring `data_preparation`'s `datasets.py` shape minus
  `recipe_hash`/`curated_watermark` (not applicable to a frozen/hand-built
  eval set). "Frozen" is enforced by the no-overlap gate, not
  write-protection here.
- `metrics/exact_match.py` and `metrics/tool_call_accuracy.py` (item 7.3) —
  tracked metric implementation code outside the installable package,
  loaded dynamically by `runner.load_metric` so a new metric needs no
  package release; `tool_call_accuracy` reuses `JourneyMetrics.
  tool_error_rate` rather than re-deriving it.
- `overlap.py`'s `check_no_overlap()` (item 7.4) — reuses
  `odyssey_dataprep.validation.check_leakage` directly for the "an eval-set
  journey id must never also appear in a training split" gate.
  `audit.py`'s `audit_registry()` additionally verifies every registered
  corpus/eval-set manifest's `sha256` still matches its on-disk file. New
  `dataset-audit.yml` CI workflow runs the audit; exits 3 on either kind of
  breach, same lineage-violation exit code `odyssey data validate`/`odyssey
  eval check-overlap` use. New `ci-eval.yml`, path-filtered on
  `evaluation/**` + `packages/odyssey-core/**` + `data_preparation/**`.
  New `odyssey eval run/compare/build-set/card/check-overlap` CLI commands.

- **New `packages/odyssey-schemas` and `services/api` workspace members,
  closing items 8.1-8.3.** `odyssey-schemas` is a pure pydantic-DTO
  package (no `fastapi`/`odyssey-core` dependency) — a stable wire
  contract a future generated SDK (item 8.4, not built) can depend on
  independently of the service. `services/api` (`odyssey-api`) is a new
  FastAPI read service layered `routers/` (parse/validate/render) ->
  `domain/` (use-cases, zero fastapi imports) -> `repositories/
  filesystem.py`, exposing `GET /health`, `/journeys`+`/journeys/{id}`
  (via `odyssey.export.fold_shard`, the same folding path every exporter
  uses), `/datasets`+`/datasets/{name}`, `/models`+`/models/{name}`
  (reading `data_preparation`'s/`training`'s own `registry.yaml` files
  directly), `/runs` (`odyssey eval run`'s own report JSON), and
  `/exports` (a caller-configured directory of `*.jsonl` shards, sha256/row
  count computed fresh). New `odyssey api serve/openapi/routes` CLI
  commands; `services/api/openapi.json` generated and committed.
  **Deliberately not built**, same explicit-deferral treatment `judges.py`
  (item 7) got: `repositories/mongo.py`/`postgres.py`/`objectstore.py`
  (only `filesystem.py`), `workers/drain_consumer.py` (no Kafka anywhere
  in this repo), `migrations/` (alembic — no relational schema). This
  service is a pure read layer — `services/collector` (item 1.8) keeps
  owning ingest; merging "8.2 and 1.8 are the same server" (flagged in
  `docs/WORKING.md`) was deliberately not attempted, since it would mean
  rewriting the collector's idempotency/project-scoping/backoff handling
  into FastAPI for no functional gain today. 25 new tests; full workspace
  (919 tests, 8 members) re-verified green.

- **New `sdk/python` workspace member (`odyssey-sdk`), closing items
  8.4/8.7.** `client.py`/`errors.py`/`models.py`/`codegen.py` are
  hand-written; `resources/{journeys,datasets,models,runs,exports}.py`
  are generated from `services/api/openapi.json` by `odyssey_sdk.codegen`
  — one resource class per path group (`client.journeys.list()`/
  `.get(id)`, etc.), each method returning an `odyssey_schemas` DTO
  parsed via `.model_validate()`. `Transport` is stdlib `urllib` only
  (mirrors `odyssey.sinks.HttpSink`'s own choice) — this package depends
  on `odyssey-schemas` only at runtime, not `odyssey-core`/`odyssey-api`,
  so it stays usable by someone with only network access to a deployed
  `services/api`. New `odyssey sdk codegen`/`check-drift` CLI commands;
  `services/api`'s own `odyssey api openapi` gained `--check` (exits 3 on
  drift). New `scripts/codegen.sh` (regenerates both, in order) and
  `codegen-drift.yml`/`ci-sdk.yml` CI workflows. The `docs/WORKING.md`
  naming-collision flag (`odyssey-sdk` vs. "the SDK" people mean when
  they say `odyssey-core`) is resolved by documentation
  (`sdk/python/README.md`), not a rename — `STRUCTURE.md`'s names stay as
  specified. 11 new tests (client tests run against a real live
  `services/api` instance via `uvicorn`, not a mock); full workspace (926
  tests, 9 members) green.

- **New `apps/web` workspace (Next.js 16, App Router, TypeScript), closing
  item 8.6.** Read-only dashboard over `services/api`:
  `journeys`/`datasets`/`models`/`runs`/`exports` list pages plus a
  journey-detail page, adapted from `docs/STRUCTURE.md`'s
  `journeys/datasets/experiments/models/reports` page list to the
  resources `services/api` actually exposes. Every page is a React Server
  Component (`fetch(..., {cache: "no-store"})`, no client-side
  data-fetching library). `src/lib/api/{types,client}.ts` is a
  hand-written stand-in for `@odyssey/sdk` (`sdk/javascript`, item 8.5 —
  not built this pass); `docs/STRUCTURE.md`'s "consumes `@odyssey/sdk`,
  NOT its own generated client" rule is a documented, temporary scope cut
  here, not the intended end state. New `ci-web.yml`. 3 new vitest unit
  tests; verified end-to-end against a real `uvicorn`-served `services/api`
  instance via `npm run dev` + `curl` (no browser tool available in this
  environment — documented in `apps/web/README.md`'s "Tests" section,
  `tests/e2e/` stays empty until one exists).

- **New `sdk/javascript` workspace member (`@odyssey/sdk`), closing item
  8.5 — Step 8 (`api → sdk → web`) has no open items left.** Mirrors
  `sdk/python` 1:1: `client.ts`/`errors.ts`/`codegen.ts` are hand-written,
  `types.generated.ts` + `resources/{journeys,datasets,models,runs,
  exports}.ts` are generated from `services/api/openapi.json` by
  `src/codegen.ts` — same narrowness as the Python generator (`GET`-only,
  ≤1 path param, one object/array-of-object response). `tsup` builds
  ESM+CJS+`.d.ts`. Converted the whole JS side of the repo to a single
  root `pnpm-workspace.yaml`/`pnpm-lock.yaml` (`apps/web` and
  `sdk/javascript` as members), replacing `apps/web`'s prior standalone
  npm setup — pnpm is available via corepack in this environment, closing
  the deviation `docs/WORKING.md`/`docs/NEXT.md` had flagged. New
  `pnpm --filter @odyssey/sdk codegen`/`codegen:check` CLI entry points;
  `scripts/codegen.sh` and `codegen-drift.yml` now regenerate/check all
  three codegen'd artifacts (openapi.json, sdk/python, sdk/javascript) in
  sequence. `ci-sdk.yml` gained the `js` matrix leg `docs/STRUCTURE.md`
  names ("sdk/** (py + js matrix)"). 7 new tests (client tests run
  against a real `uv run odyssey api serve` child process, not a mocked
  `fetch`).
- **`apps/web` now consumes `@odyssey/sdk` directly**, closing the scope
  cut from item 8.6 — `src/lib/api/{types,client}.ts` (hand-written
  stand-in) is gone; `src/lib/api/index.ts` is now a single `apiClient()`
  wrapping `OdysseySDK`, and every page imports `@odyssey/sdk`'s own
  types. `ci-web.yml` installs via the root pnpm workspace instead of
  `npm ci`. Re-verified end to end the same way item 8.6 originally was:
  a real `uvicorn`-served `services/api` + `pnpm dev` + `curl` against
  every route (including the 404 path), resolved SSR HTML inspected for
  real API data.
- **New `docs/COMPONENTS.md`** — one page per app/service/package: what it
  does, its real CLI/API surface (verified against each member's
  `pyproject.toml` entry points and `cli.py` registrations, not just
  README prose), how to run it, and its deliberate scope cuts. Root
  `README.md` gained a "Run the whole stack" section (collector → api →
  sdk → web, plus the training/eval pipeline) and a full "Documentation"
  index linking every doc in the repo, topic-grouped and priority-ordered.
  Fixed several member READMEs (`cli`, `data_preparation`, `evaluation`,
  `packages/odyssey-schemas`, `sdk/python`, `services/collector`) that
  still described an earlier, unbuilt state (e.g. "services/api not built
  yet", "only normalization exists") even though those items had long
  since shipped. README's Phases checklist and layout table also updated
  to match `docs/WORKING.md`'s real Steps 3-8 scorecard (all ✅).

- **Four new top-level docs**, closing the gap between `docs/STRUCTURE.md`'s
  original plan and what actually got written: `docs/architecture.md`
  (the two pipelines — capture→serve, train→evaluate — and the design
  principles behind every member), `docs/journey-schema.md` (the
  `JourneyEvent` wire format, field by field, cross-referenced against
  `primitives.py`/`fold.py`), `docs/data-contracts.md` (the
  `odyssey_schemas` → `openapi.json` → both SDKs codegen/drift-check
  chain, including the narrowness both generators share), and
  `docs/model-lifecycle.md` (corpus → training config → checkpoint →
  registered model → evaluation, as a sequence of real `odyssey`
  commands). Root `README.md`'s Documentation index and
  `docs/COMPONENTS.md` both updated to link them.
- **`sdk/examples/{python,javascript}` are runnable now**, closing the
  README Phases checklist's last stub note. `basic_usage.py` and
  `basic-usage.mjs` walk through the same sequence in both languages
  (`health()`, `journeys.list()`/`.get()`, a 404, then
  `datasets`/`models`/`runs`/`exports`) against a real `services/api`
  instance, not mocked — both verified locally against a live `uvicorn`
  instance before committing. `sdk/examples/README.md` covers setup;
  linked from both SDKs' own READMEs.

### Fixed

- `ci-web.yml` now builds `@odyssey/sdk` (`pnpm --filter @odyssey/sdk
  build`) before apps/web's lint/test/build steps — `apps/web` imports
  `@odyssey/sdk`'s `package.json` `exports`, which point at `dist/`,
  never built in CI before this; `pnpm test` failed with "Failed to
  resolve entry for package @odyssey/sdk". Reproduced locally
  (`rm -rf sdk/javascript/dist`) before fixing.

### Removed

- `primitives.TelemetryEvent` (item 1.11) — dead code targeting a
  `push_events()` pipeline and a `POST /api/v1/telemetry/events` backend,
  neither of which exists anywhere in this repo. `Telemetry` (no suffix,
  `JourneyEvent.telemetry`) is unrelated and unaffected.
