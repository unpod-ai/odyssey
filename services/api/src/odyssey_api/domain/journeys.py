"""Journeys use-case (routers/journeys.py) — reads exactly what
`services/collector` writes, through the same `fold_shard` every exporter
(`odyssey sft`/`odyssey dpo`/Trajectory JSON) already uses, so a journey
looks identical here to how it looks everywhere else in the repo.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from odyssey.export import fold_shard
from odyssey.fold import FoldResult
from odyssey.jsonl import read_events
from odyssey.primitives import JourneyEvent, JourneyHeader

from odyssey_api.domain.provenance import Provenance, provenance, split_providers
from odyssey_api.index.manager import IndexHandle
from odyssey_api.repositories import filesystem

__all__ = [
    "IndexedJourney",
    "JourneyNotFoundError",
    "list_journeys",
    "list_journeys_with_status",
    "list_journeys_with_status_indexed",
    "JourneyFilter",
    "SORTS",
    "query_journeys",
    "provenance_of_row",
    "LoadedJourney",
    "load_journey",
    "get_journey",
]


class JourneyNotFoundError(LookupError):
    pass


@dataclass(frozen=True)
class IndexedJourney:
    """One row of the `journeys` table, as the listing endpoint returns it."""

    journey_id: str
    date: str
    complete: bool
    provenance: Provenance = field(default_factory=Provenance)


def list_journeys(
    journeys_dir: Path, product_slug: Optional[str] = None
) -> List[Tuple[str, str]]:
    return filesystem.list_journeys(journeys_dir, product_slug)


def list_journeys_with_status(
    journeys_dir: Path, product_slug: Optional[str] = None
) -> List[Tuple[str, str, bool]]:
    """``[(journey_id, date, complete), ...]`` — folds every shard once
    (not the two-pass "list then re-find-then-fold" a naive router would
    do) to answer whether it's `trainable` per `fold.FoldResult.complete`.
    A shard that fails to fold (malformed on disk) is reported incomplete
    rather than aborting the whole listing. Reuses `filesystem.list_journeys`
    for partition/shard discovery so there is exactly one place that walks
    `journeys_dir` and decides what counts as a journey shard, not two.
    The shard's actual path is re-resolved via `find_journey_path` rather
    than rebuilt as `journeys_dir / journey_date / f"{journey_id}.jsonl"` —
    that flat-layout join is wrong for a product-scoped journey, which
    lives one level deeper at `<journeys_dir>/<product_slug>/<journey_date>/...`.
    """
    out: List[Tuple[str, str, bool]] = []
    for journey_id, journey_date in filesystem.list_journeys(
        journeys_dir, product_slug
    ):
        shard = filesystem.find_journey_path(journeys_dir, journey_id)
        try:
            if shard is None:
                raise OSError(f"shard for {journey_id!r} vanished mid-listing")
            complete = fold_shard(shard).complete
        except (OSError, ValueError):
            complete = False
        out.append((journey_id, journey_date, complete))
    return out


@dataclass(frozen=True)
class JourneyFilter:
    """Every filter the journey list, the export and the reports share, so a
    download always holds exactly the rows the list on screen showed."""

    product: Optional[str] = None
    date: Optional[str] = None
    date_from: Optional[str] = None
    date_to: Optional[str] = None
    complete: Optional[bool] = None
    framework: Optional[str] = None
    provider: Optional[str] = None
    model: Optional[str] = None
    data_source: Optional[str] = None
    has_signals: Optional[bool] = None
    trainable: Optional[bool] = None
    has_voice: Optional[bool] = None
    q: Optional[str] = None

    def where(self) -> Tuple[str, List[Any]]:
        clauses: List[str] = []
        params: List[Any] = []

        def eq(column: str, value: Any) -> None:
            clauses.append(f"{column} = ?")
            params.append(value)

        if self.product is not None:
            eq("product_slug", self.product)
        if self.date:
            eq("date", self.date)
        if self.date_from:
            clauses.append("date >= ?")
            params.append(self.date_from)
        if self.date_to:
            clauses.append("date <= ?")
            params.append(self.date_to)
        if self.complete is not None:
            eq("complete", 1 if self.complete else 0)
        if self.framework:
            eq("framework", self.framework)
        if self.data_source:
            eq("data_source", self.data_source)
        # `providers`/`models` hold a comma-joined list; match a whole member.
        for column, value in (("providers", self.provider), ("models", self.model)):
            if value:
                clauses.append(
                    f"(',' || COALESCE({column}, '') || ',') LIKE ? ESCAPE '\\'"
                )
                params.append(f"%,{_like_escape(value)},%")
        if self.has_signals is not None:
            clauses.append(
                "COALESCE(num_signals, 0) > 0"
                if self.has_signals
                else "COALESCE(num_signals, 0) = 0"
            )
        if self.trainable is not None:
            clauses.append(
                "(complete = 1 AND COALESCE(trainable_steps, 0) > 0)"
                if self.trainable
                else "NOT (complete = 1 AND COALESCE(trainable_steps, 0) > 0)"
            )
        if self.has_voice is not None:
            eq("COALESCE(has_voice, 0)", 1 if self.has_voice else 0)
        if self.q:
            clauses.append("journey_id LIKE ? ESCAPE '\\'")
            params.append(f"%{_like_escape(self.q)}%")
        return (" AND ".join(clauses) or "1=1"), params


def _like_escape(value: str) -> str:
    return value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


# Sort keys the list accepts, and the column each one orders by. Ties always
# break on date then id, newest first, so paging is stable.
SORTS: Dict[str, str] = {
    "date": "date",
    "messages": "COALESCE(num_messages, 0)",
    "tokens": "(COALESCE(input_tokens, 0) + COALESCE(output_tokens, 0))",
    "trainable": "COALESCE(trainable_steps, 0)",
    "signals": "COALESCE(num_signals, 0)",
    "latency": "COALESCE(avg_latency_ms, -1)",
    "reward": "COALESCE(aggregated_reward, -1e18)",
}


def query_journeys(
    index: IndexHandle,
    flt: JourneyFilter,
    sort: str = "date",
    order: str = "desc",
    limit: Optional[int] = None,
) -> List[Any]:
    """`journeys` rows matching ``flt``, sorted. Reads the SQLite index (see
    `odyssey_api.index`) rather than re-folding shards per request."""
    where, params = flt.where()
    column = SORTS.get(sort, SORTS["date"])
    direction = "ASC" if order == "asc" else "DESC"
    sql = (
        f"SELECT * FROM journeys WHERE {where} "
        f"ORDER BY {column} {direction}, date DESC, journey_id DESC"
    )
    if limit is not None:
        sql += " LIMIT ?"
        params.append(limit)
    return index.query(sql, tuple(params))


def list_journeys_with_status_indexed(
    index: IndexHandle, product_slug: Optional[str], date: Optional[str]
) -> List[IndexedJourney]:
    """Index-backed replacement for `list_journeys_with_status`: reads each
    journey's row straight out of the `journeys` table (populated at index
    time by `odyssey_api.index.journeys_indexer`) instead of re-walking
    `journeys_dir` and re-folding every shard on every request.

    Schema 2.1's provenance and timing come from the same row, so a listing
    carries them without a second read of anything."""
    rows = query_journeys(index, JourneyFilter(product=product_slug, date=date))
    return [
        IndexedJourney(
            journey_id=r["journey_id"],
            date=r["date"],
            complete=bool(r["complete"]),
            provenance=provenance_of_row(r),
        )
        for r in rows
    ]


def provenance_of_row(r: Any) -> Provenance:
    return Provenance(
        framework=r["framework"],
        parent_journey_id=r["parent_journey_id"],
        providers=split_providers(r["providers"]),
        avg_latency_ms=r["avg_latency_ms"],
        avg_ttft_ms=r["avg_ttft_ms"],
    )


@dataclass(frozen=True)
class LoadedJourney:
    """A journey folded from its shard, with what only the shard knows."""

    result: FoldResult
    marks: Provenance
    header: JourneyHeader
    events: List[JourneyEvent]
    product_slug: Optional[str]
    date: Optional[str]


def load_journey(journeys_dir: Path, journey_id: str) -> LoadedJourney:
    """One journey, folded, with its header, raw events and the product and
    date partition it sits in (which is how a product key is checked against
    it: the directory the collector wrote it to, not anything it claims)."""
    path = filesystem.find_journey_path(journeys_dir, journey_id)
    if path is None:
        raise JourneyNotFoundError(journey_id)
    read = read_events(path)
    if not read.events:
        raise JourneyNotFoundError(journey_id)
    result = fold_shard(path)
    rel = path.relative_to(journeys_dir).parts
    product = rel[0] if len(rel) == 3 else None
    return LoadedJourney(
        result=result,
        marks=provenance(result, read.header),
        header=read.header,
        events=list(read.events),
        product_slug=product,
        date=path.parent.name,
    )


def get_journey(journeys_dir: Path, journey_id: str) -> Tuple[FoldResult, Provenance]:
    """One journey, folded, with the provenance its header carries.

    The header is read here rather than in the router because `fold_shard`
    keeps none of it, and `framework`/`parent_journey_id` live nowhere else.
    """
    path = filesystem.find_journey_path(journeys_dir, journey_id)
    if path is None:
        raise JourneyNotFoundError(journey_id)
    read = read_events(path)
    if not read.events:
        raise JourneyNotFoundError(journey_id)
    result = fold_shard(path)
    return result, provenance(result, read.header)
