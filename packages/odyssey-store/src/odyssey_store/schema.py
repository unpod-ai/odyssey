"""The one shared schema definition -- see this package's README for why
it lives here rather than in either service. Every statement is
IF NOT EXISTS/idempotent: whichever service starts first applies the
whole schema, the other's later apply is a no-op.
"""

from __future__ import annotations

SCHEMA_STATEMENTS: list[str] = [
    # Bookkeeping: what services/api's indexer has already seen, and
    # where it left off (metrics files are tailed, not fully reparsed).
    """
    CREATE TABLE IF NOT EXISTS indexed_files (
        path        TEXT PRIMARY KEY,
        kind        TEXT NOT NULL,
        mtime_ns    INTEGER NOT NULL,
        size_bytes  INTEGER NOT NULL,
        byte_offset INTEGER NOT NULL DEFAULT 0,
        indexed_at  TEXT NOT NULL
    )
    """,
    # Owned/written by services/collector only (Part B). services/api
    # only ever reads this table.
    """
    CREATE TABLE IF NOT EXISTS products (
        slug          TEXT PRIMARY KEY,
        name          TEXT NOT NULL,
        api_key_hash  TEXT NOT NULL,
        revoked       INTEGER NOT NULL DEFAULT 0,
        created_at    TEXT NOT NULL
    )
    """,
    "CREATE UNIQUE INDEX IF NOT EXISTS ix_products_api_key_hash ON products(api_key_hash)",
    """
    CREATE TABLE IF NOT EXISTS journeys (
        journey_id        TEXT PRIMARY KEY,
        product_slug      TEXT,
        project           TEXT,
        date              TEXT NOT NULL,
        complete          INTEGER NOT NULL,
        incomplete_reason TEXT,
        num_steps         INTEGER,
        aggregated_reward REAL,
        num_tool_calls    INTEGER,
        num_tool_failures INTEGER,
        tool_error_rate   REAL,
        framework         TEXT,
        parent_journey_id TEXT,
        providers         TEXT,
        avg_latency_ms    REAL,
        avg_ttft_ms       REAL,
        data_source         TEXT,
        models              TEXT,
        num_messages        INTEGER,
        num_signals         INTEGER,
        has_voice           INTEGER,
        trainable_steps     INTEGER,
        superseded_steps    INTEGER,
        not_trainable_steps INTEGER,
        step_reasons        TEXT,
        input_tokens        INTEGER,
        output_tokens       INTEGER,
        cache_read_tokens   INTEGER,
        reasoning_tokens    INTEGER,
        trainable_output_tokens INTEGER,
        metered_turns       INTEGER,
        assistant_turns     INTEGER,
        dpo_pairs           INTEGER,
        tokens_by_model     TEXT,
        source_path       TEXT NOT NULL,
        source_mtime_ns   INTEGER NOT NULL,
        indexed_at        TEXT NOT NULL
    )
    """,
    "CREATE INDEX IF NOT EXISTS ix_journeys_product_date ON journeys(product_slug, date)",
    # Read keys for services/api: one per product reviewer or integration,
    # hashed exactly like an ingest key (`odyssey_store.auth.hash_api_key`) but
    # kept apart from them -- an ingest key ships inside the instrumented app,
    # and must never be able to read the conversations it writes.
    """
    CREATE TABLE IF NOT EXISTS read_keys (
        id            INTEGER PRIMARY KEY,
        product_slug  TEXT NOT NULL,
        name          TEXT NOT NULL,
        key_hash      TEXT NOT NULL,
        revoked       INTEGER NOT NULL DEFAULT 0,
        created_at    TEXT NOT NULL
    )
    """,
    "CREATE UNIQUE INDEX IF NOT EXISTS ix_read_keys_key_hash ON read_keys(key_hash)",
    "CREATE INDEX IF NOT EXISTS ix_journeys_product_project ON journeys(product_slug, project)",
    """
    CREATE TABLE IF NOT EXISTS metrics_snapshots (
        id                      INTEGER PRIMARY KEY,
        product_slug            TEXT,
        ts                      TEXT NOT NULL,
        hostname                TEXT NOT NULL,
        os                      TEXT,
        cpu_count               INTEGER,
        memory_total_bytes      INTEGER,
        memory_available_bytes  INTEGER,
        disk_total_bytes        INTEGER,
        disk_free_bytes         INTEGER,
        project                 TEXT,
        public_ip               TEXT,
        source_path             TEXT NOT NULL,
        indexed_at              TEXT NOT NULL
    )
    """,
    "CREATE INDEX IF NOT EXISTS ix_metrics_product_project ON metrics_snapshots(product_slug, project)",
    "CREATE INDEX IF NOT EXISTS ix_metrics_hostname_ts ON metrics_snapshots(hostname, ts)",
    """
    CREATE TABLE IF NOT EXISTS exports (
        path        TEXT PRIMARY KEY,
        name        TEXT NOT NULL,
        rows        INTEGER NOT NULL,
        sha256      TEXT NOT NULL,
        mtime_ns    INTEGER NOT NULL,
        indexed_at  TEXT NOT NULL
    )
    """,
]


# Columns added to a table that already shipped without them. The index tables
# are rebuildable, but a deployment holding one must not have to know that --
# and `products` in the same file is not rebuildable at all, so "delete it and
# start again" is never the answer here. SQLite has no
# `ADD COLUMN IF NOT EXISTS`, so each is applied only when `PRAGMA table_info`
# says it is missing; see `db.connect`.
ADDED_COLUMNS: list[tuple[str, str, str]] = [
    # Schema 2.1's provenance and timing, as `services/api` indexes them.
    ("journeys", "framework", "TEXT"),
    ("journeys", "parent_journey_id", "TEXT"),
    ("journeys", "providers", "TEXT"),
    ("journeys", "avg_latency_ms", "REAL"),
    ("journeys", "avg_ttft_ms", "REAL"),
    # Curation UI, phase 1: filters, trainability yield and token reports.
    ("journeys", "data_source", "TEXT"),
    ("journeys", "models", "TEXT"),
    ("journeys", "num_messages", "INTEGER"),
    ("journeys", "num_signals", "INTEGER"),
    ("journeys", "has_voice", "INTEGER"),
    ("journeys", "trainable_steps", "INTEGER"),
    ("journeys", "superseded_steps", "INTEGER"),
    ("journeys", "not_trainable_steps", "INTEGER"),
    ("journeys", "step_reasons", "TEXT"),
    ("journeys", "input_tokens", "INTEGER"),
    ("journeys", "output_tokens", "INTEGER"),
    ("journeys", "cache_read_tokens", "INTEGER"),
    ("journeys", "reasoning_tokens", "INTEGER"),
    ("journeys", "trainable_output_tokens", "INTEGER"),
    ("journeys", "metered_turns", "INTEGER"),
    ("journeys", "assistant_turns", "INTEGER"),
    ("journeys", "dpo_pairs", "INTEGER"),
    ("journeys", "tokens_by_model", "TEXT"),
]
