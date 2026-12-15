"""Incrementally indexes journey shards into the `journeys` table.

Walks the same flat (`<journeys_dir>/<date>/<id>.jsonl`) and
product-scoped (`<journeys_dir>/<slug>/<date>/<id>.jsonl`) layouts
`repositories/filesystem.py` already knows about, but -- unlike
`filesystem.list_journeys` -- tags each journey with the product slug
it came from, which the fact table needs and the pooled listing
function doesn't provide.

A shard is only re-read (re-folded) if its (mtime, size) changed since
last indexed -- this is what turns "fold every journey, every request"
into "fold only what changed since the last pass".
"""

from __future__ import annotations

import json
import logging
from datetime import datetime, timezone
from pathlib import Path
from sqlite3 import Connection
from typing import Optional

from odyssey.export import ExportError
from odyssey.fold import fold
from odyssey.jsonl import MalformedHeaderError, SchemaVersionError, read_events

from odyssey_api.domain.journey_stats import journey_stats
from odyssey_api.domain.provenance import join_providers, provenance
from odyssey_api.index.manifest import get_file_state, upsert_file_state
from odyssey_api.repositories.filesystem import is_date_dir

logger = logging.getLogger("odyssey_api.index")


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _iter_shards(journeys_dir: Path):
    """Yields ``(shard_path, date, product_slug)`` for every journey
    shard under ``journeys_dir``, in either layout. ``product_slug`` is
    ``None`` in the flat layout."""
    if not journeys_dir.is_dir():
        return
    for entry in sorted(p for p in journeys_dir.iterdir() if p.is_dir()):
        if is_date_dir(entry):
            for shard in sorted(entry.glob("*.jsonl")):
                yield shard, entry.name, None
            continue
        if entry.name == "metrics":
            continue
        # Product-scoped: entry is a product-slug directory.
        for date_dir in sorted(p for p in entry.iterdir() if is_date_dir(p)):
            for shard in sorted(date_dir.glob("*.jsonl")):
                yield shard, date_dir.name, entry.name


def _index_one_shard(
    conn: Connection, shard: Path, date: str, product_slug: Optional[str]
) -> bool:
    stat = shard.stat()
    state = get_file_state(conn, str(shard))
    if state is not None and state[0] == stat.st_mtime_ns and state[1] == stat.st_size:
        return False  # unchanged since last index

    try:
        result = read_events(shard)
        if not result.events:
            raise ExportError(f"{shard}: no events to fold")
        header = result.header
        project = (
            (header.journey_metadata or {}).get("project")
            if header.journey_metadata
            else None
        )
        fold_result = fold(
            result.events,
            data_source=header.data_source or "unknown",
            conversation_id=header.journey_id,
            trace_id=header.trace_id,
            start_time=header.started_at,
        )
    except (MalformedHeaderError, SchemaVersionError, ExportError, ValueError) as exc:
        logger.warning("skipping malformed journey shard %s: %s", shard, exc)
        return False

    metrics = fold_result.journey.metrics
    # Schema 2.1: who recorded the journey, who served it, how long it took.
    # Indexed here rather than folded again per request -- see `domain.provenance`.
    marks = provenance(fold_result, header)
    stats = journey_stats(fold_result)
    now = _now()
    row = {
        "journey_id": fold_result.journey_id,
        "product_slug": product_slug,
        "project": project,
        "date": date,
        "complete": 1 if fold_result.complete else 0,
        "incomplete_reason": fold_result.incomplete_reason,
        "num_steps": metrics.steps if metrics else None,
        "aggregated_reward": metrics.aggregated_reward if metrics else None,
        "num_tool_calls": metrics.num_tool_calls if metrics else None,
        "num_tool_failures": metrics.num_tool_failures if metrics else None,
        "tool_error_rate": metrics.tool_error_rate if metrics else None,
        "framework": marks.framework,
        "parent_journey_id": marks.parent_journey_id,
        "providers": join_providers(marks.providers),
        "avg_latency_ms": marks.avg_latency_ms,
        "avg_ttft_ms": marks.avg_ttft_ms,
        "data_source": header.data_source,
        "models": join_providers(stats.models),
        "num_messages": stats.num_messages,
        "num_signals": stats.num_signals,
        "has_voice": 1 if stats.has_voice else 0,
        "trainable_steps": stats.trainable_steps,
        "superseded_steps": stats.superseded_steps,
        "not_trainable_steps": stats.not_trainable_steps,
        "step_reasons": json.dumps(stats.step_reasons, sort_keys=True),
        "input_tokens": stats.input_tokens,
        "output_tokens": stats.output_tokens,
        "cache_read_tokens": stats.cache_read_tokens,
        "reasoning_tokens": stats.reasoning_tokens,
        "trainable_output_tokens": stats.trainable_output_tokens,
        "metered_turns": stats.metered_turns,
        "assistant_turns": stats.assistant_turns,
        "dpo_pairs": stats.dpo_pairs,
        "tokens_by_model": json.dumps(stats.tokens_by_model, sort_keys=True),
        "source_path": str(shard),
        "source_mtime_ns": stat.st_mtime_ns,
        "indexed_at": now,
    }
    _upsert_journey(conn, row)
    upsert_file_state(
        conn, str(shard), "journey", stat.st_mtime_ns, stat.st_size, 0, now
    )
    return True


def _upsert_journey(conn: Connection, row: dict) -> None:
    """Built from one dict, so a column cannot be added to the INSERT and
    forgotten in the UPDATE, or bound to the wrong placeholder."""
    names = list(row)
    updates = ", ".join(f"{n} = excluded.{n}" for n in names if n != "journey_id")
    conn.execute(
        f"INSERT INTO journeys ({', '.join(names)}) "
        f"VALUES ({', '.join('?' for _ in names)}) "
        f"ON CONFLICT(journey_id) DO UPDATE SET {updates}",
        tuple(row.values()),
    )


def index_journeys(conn: Connection, journeys_dir: Path) -> int:
    count = 0
    for shard, date, product_slug in _iter_shards(journeys_dir):
        if _index_one_shard(conn, shard, date, product_slug):
            count += 1
    conn.commit()
    return count
