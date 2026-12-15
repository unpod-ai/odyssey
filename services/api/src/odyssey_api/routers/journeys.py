from __future__ import annotations

import csv
import io
import json
from datetime import datetime, timezone
from typing import Any, Iterator, Literal, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import StreamingResponse
from odyssey_schemas import (
    CountsOut,
    CountByKeyOut,
    DateCountOut,
    FacetsOut,
    JourneyDetailOut,
    JourneyEventsOut,
    JourneyPageOut,
    JourneyPreviewOut,
    JourneySummaryOut,
    ProductCountOut,
    ProjectCountOut,
)

from odyssey_api import deps
from odyssey_api.deps import Principal, get_index_dep, get_principal
from odyssey_api.domain import journey_view as view
from odyssey_api.domain import journeys as domain
from odyssey_api.domain.provenance import split_providers
from odyssey_api.index.manager import IndexHandle
from odyssey_api.pagination import paginate
from odyssey_api.settings import Settings

router = APIRouter(prefix="/journeys", tags=["journeys"])

# A download is built in one request; past this many journeys it belongs in
# the CLI (`odyssey export`/`sft`/`dpo`), which streams from disk without a
# request timeout. The manifest header says when a download was cut short.
EXPORT_CAP = 5000

SortKey = Literal[
    "date", "messages", "tokens", "trainable", "signals", "latency", "reward"
]
ExportFormat = Literal["csv", "jsonl", "sft", "dpo", "trajectory"]


def journey_filter(
    product: Optional[str] = None,
    date: Optional[str] = None,
    date_from: Optional[str] = None,
    date_to: Optional[str] = None,
    complete: Optional[bool] = None,
    framework: Optional[str] = None,
    provider: Optional[str] = None,
    model: Optional[str] = None,
    data_source: Optional[str] = None,
    has_signals: Optional[bool] = None,
    trainable: Optional[bool] = None,
    has_voice: Optional[bool] = None,
    q: Optional[str] = None,
) -> domain.JourneyFilter:
    """The query parameters every journey listing shares -- the list, the
    export and the reports -- as one dependency, so they cannot drift."""
    return domain.JourneyFilter(
        product=product,
        date=date,
        date_from=date_from,
        date_to=date_to,
        complete=complete,
        framework=framework,
        provider=provider,
        model=model,
        data_source=data_source,
        has_signals=has_signals,
        trainable=trainable,
        has_voice=has_voice,
        q=q,
    )


def scoped(
    flt: domain.JourneyFilter, principal: Principal
) -> Optional[domain.JourneyFilter]:
    """``flt`` narrowed to what ``principal`` may see, or None for nothing."""
    visible, product = principal.scope(flt.product)
    if not visible:
        return None
    if product == flt.product:
        return flt
    return domain.JourneyFilter(**{**flt.__dict__, "product": product})


def _summary(r: Any) -> JourneySummaryOut:
    return JourneySummaryOut(
        journey_id=r["journey_id"],
        date=r["date"],
        complete=bool(r["complete"]),
        provenance=view.provenance_out(domain.provenance_of_row(r)),
        product_slug=r["product_slug"],
        project=r["project"],
        data_source=r["data_source"],
        models=split_providers(r["models"]),
        incomplete_reason=r["incomplete_reason"],
        num_messages=r["num_messages"],
        num_signals=r["num_signals"],
        has_voice=bool(r["has_voice"]),
        aggregated_reward=r["aggregated_reward"],
        trainable_steps=r["trainable_steps"],
        superseded_steps=r["superseded_steps"],
        not_trainable_steps=r["not_trainable_steps"],
        dpo_pairs=r["dpo_pairs"],
        input_tokens=r["input_tokens"],
        output_tokens=r["output_tokens"],
        trainable_output_tokens=r["trainable_output_tokens"],
    )


@router.get("", response_model=JourneyPageOut)
def list_journeys(
    flt: domain.JourneyFilter = Depends(journey_filter),
    sort: SortKey = "date",
    order: Literal["asc", "desc"] = "desc",
    cursor: Optional[str] = None,
    limit: Optional[int] = None,
    index: IndexHandle = Depends(get_index_dep),
    principal: Principal = Depends(get_principal),
) -> JourneyPageOut:
    """Filtered and sorted server-side against the SQLite index (see
    `odyssey_api.index`). ``?cursor=``/``?limit=`` paginate the result; a
    product read key only ever sees its own product's journeys."""
    effective = scoped(flt, principal)
    rows = (
        domain.query_journeys(index, effective, sort, order)
        if effective is not None
        else []
    )
    items, next_cursor, has_more, total = paginate(
        [_summary(r) for r in rows], cursor, limit
    )
    return JourneyPageOut(
        items=items, next_cursor=next_cursor, has_more=has_more, total=total
    )


@router.get("/counts", response_model=CountsOut)
def journey_counts(
    index: IndexHandle = Depends(get_index_dep),
    principal: Principal = Depends(get_principal),
) -> CountsOut:
    """Registered before `/{journey_id}` -- otherwise FastAPI would match
    ``GET /journeys/counts`` as ``GET /journeys/{journey_id}`` with
    ``journey_id="counts"``."""
    where, params = (
        ("", ())
        if principal.is_admin
        else (" WHERE product_slug = ?", (principal.product_slug,))
    )
    by_product = index.query(
        f"SELECT product_slug, COUNT(*) AS count FROM journeys{where} GROUP BY product_slug",
        params,
    )
    by_project = index.query(
        f"SELECT product_slug, project, COUNT(*) AS count FROM journeys{where} "
        "GROUP BY product_slug, project",
        params,
    )
    by_date = index.query(
        f"SELECT date, COUNT(*) AS count FROM journeys{where} GROUP BY date ORDER BY date",
        params,
    )
    return CountsOut(
        by_product=[ProductCountOut(**dict(r)) for r in by_product],
        by_project=[ProjectCountOut(**dict(r)) for r in by_project],
        by_date=[DateCountOut(**dict(r)) for r in by_date],
    )


@router.get("/facets", response_model=FacetsOut)
def journey_facets(
    index: IndexHandle = Depends(get_index_dep),
    principal: Principal = Depends(get_principal),
) -> FacetsOut:
    """Distinct values of each filterable column, with counts, over every
    journey the caller may see. Registered before `/{journey_id}`."""
    effective = scoped(domain.JourneyFilter(), principal)
    rows = domain.query_journeys(index, effective) if effective is not None else []
    counters: dict = {k: {} for k in FacetsOut.model_fields}
    for r in rows:
        singles = {
            "product": r["product_slug"],
            "framework": r["framework"],
            "data_source": r["data_source"],
            "date": r["date"],
        }
        for key, value in singles.items():
            if value:
                counters[key][value] = counters[key].get(value, 0) + 1
        for key, column in (("provider", "providers"), ("model", "models")):
            for value in split_providers(r[column]):
                counters[key][value] = counters[key].get(value, 0) + 1

    def ordered(key: str) -> list:
        items = counters[key].items()
        if key == "date":
            return [CountByKeyOut(key=k, count=c) for k, c in sorted(items, reverse=True)]
        return [
            CountByKeyOut(key=k, count=c)
            for k, c in sorted(items, key=lambda kv: (-kv[1], kv[0]))
        ]

    return FacetsOut(**{k: ordered(k) for k in counters})


_CSV_COLUMNS = [
    "journey_id",
    "product_slug",
    "project",
    "date",
    "complete",
    "incomplete_reason",
    "data_source",
    "framework",
    "providers",
    "models",
    "num_messages",
    "num_signals",
    "has_voice",
    "trainable_steps",
    "superseded_steps",
    "not_trainable_steps",
    "dpo_pairs",
    "input_tokens",
    "output_tokens",
    "trainable_output_tokens",
    "avg_latency_ms",
    "avg_ttft_ms",
    "aggregated_reward",
]


def _csv_lines(rows: list) -> Iterator[str]:
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(_CSV_COLUMNS)
    for r in rows:
        writer.writerow([r[c] for c in _CSV_COLUMNS])
        yield buf.getvalue()
        buf.seek(0)
        buf.truncate()
    if buf.getvalue():
        yield buf.getvalue()


def _journey_lines(rows: list, fmt: ExportFormat, settings: Settings) -> Iterator[str]:
    for r in rows:
        try:
            loaded = domain.load_journey(settings.journeys_dir, r["journey_id"])
        except (domain.JourneyNotFoundError, OSError, ValueError):
            # The index can be a pass behind the disk; a shard that vanished
            # is skipped, not a broken download.
            continue
        if fmt == "jsonl":
            for line in view.raw_event_lines(loaded):
                yield line + "\n"
            continue
        for row in view.preview_rows(loaded.result, fmt):
            yield json.dumps(row, sort_keys=True) + "\n"


@router.get(
    "/export",
    response_class=StreamingResponse,
    responses={
        200: {
            "description": "A CSV or JSON Lines file.",
            "content": {"text/csv": {}, "application/x-ndjson": {}},
        }
    },
    # Not a JSON resource: the SDK generators skip it (see their codegen).
    openapi_extra={"x-odyssey-download": True},
)
def export_journeys(
    format: ExportFormat = "csv",
    flt: domain.JourneyFilter = Depends(journey_filter),
    sort: SortKey = "date",
    order: Literal["asc", "desc"] = "desc",
    index: IndexHandle = Depends(get_index_dep),
    principal: Principal = Depends(get_principal),
    settings: Settings = Depends(deps.get_settings_dep),
) -> StreamingResponse:
    """Download the journeys a list filter selects.

    ``csv`` is one summary row per journey. ``jsonl`` is the raw event
    stream, exactly as stored. ``sft``/``dpo``/``trajectory`` run the same
    exporters as the CLI, with the same gate: an incomplete journey adds no
    SFT or DPO rows. The filter, the journey count and the time go in the
    ``X-Odyssey-Export-Manifest`` header, so a file can be traced back to the
    view that produced it.
    """
    effective = scoped(flt, principal)
    rows = (
        domain.query_journeys(index, effective, sort, order, limit=EXPORT_CAP + 1)
        if effective is not None
        else []
    )
    truncated = len(rows) > EXPORT_CAP
    rows = rows[:EXPORT_CAP]
    manifest = {
        "format": format,
        "filter": {
            k: v for k, v in (effective or flt).__dict__.items() if v is not None
        },
        "sort": sort,
        "order": order,
        "journeys": len(rows),
        "truncated": truncated,
        "generated_at": datetime.now(timezone.utc).isoformat(),
    }
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    if format == "csv":
        body: Iterator[str] = _csv_lines(rows)
        media, ext = "text/csv", "csv"
    else:
        body = _journey_lines(rows, format, settings)
        media, ext = "application/x-ndjson", "jsonl"
    return StreamingResponse(
        body,
        media_type=media,
        headers={
            "Content-Disposition": f'attachment; filename="odyssey-{format}-{stamp}.{ext}"',
            "X-Odyssey-Export-Manifest": json.dumps(manifest, sort_keys=True),
            "Access-Control-Expose-Headers": "X-Odyssey-Export-Manifest",
        },
    )


def _load_visible(
    journey_id: str, settings: Settings, principal: Principal
) -> domain.LoadedJourney:
    """The journey, or 404 -- including when it belongs to another product,
    so a product key cannot tell "not yours" apart from "does not exist"."""
    try:
        loaded = domain.load_journey(settings.journeys_dir, journey_id)
    except domain.JourneyNotFoundError:
        loaded = None
    if loaded is None or (
        not principal.is_admin and loaded.product_slug != principal.product_slug
    ):
        raise HTTPException(status_code=404, detail=f"journey {journey_id!r} not found")
    return loaded


@router.get("/{journey_id}", response_model=JourneyDetailOut)
def get_journey(
    journey_id: str,
    settings: Settings = Depends(deps.get_settings_dep),
    principal: Principal = Depends(get_principal),
) -> JourneyDetailOut:
    """The whole conversation, once: ``messages`` is flat and each step names
    its range of it (see `domain.journey_view`)."""
    return view.detail(_load_visible(journey_id, settings, principal))


@router.get("/{journey_id}/events", response_model=JourneyEventsOut)
def get_journey_events(
    journey_id: str,
    settings: Settings = Depends(deps.get_settings_dep),
    principal: Principal = Depends(get_principal),
) -> JourneyEventsOut:
    return view.events(_load_visible(journey_id, settings, principal))


@router.get("/{journey_id}/preview", response_model=JourneyPreviewOut)
def get_journey_preview(
    journey_id: str,
    format: Literal["sft", "dpo", "trajectory"] = Query("sft"),
    settings: Settings = Depends(deps.get_settings_dep),
    principal: Principal = Depends(get_principal),
) -> JourneyPreviewOut:
    """The rows this journey would add to a training file, through the same
    exporters the CLI runs."""
    loaded = _load_visible(journey_id, settings, principal)
    return JourneyPreviewOut(
        journey_id=loaded.result.journey_id,
        format=format,
        exportable=loaded.result.trainable,
        blocked_reason=loaded.result.incomplete_reason,
        rows=view.preview_rows(loaded.result, format),
    )
