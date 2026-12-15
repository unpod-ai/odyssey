"""Corpus reports, computed from the `journeys` index rows.

Every number is a sum or ratio over columns the indexer already wrote (see
`domain.journey_stats`), so a report and the journey list it links to always
count the same journeys. A ratio or average over nothing is reported as
``no_data`` with no value, never as 0 -- a day with no signals is not a day
with 0% signal coverage.
"""

from __future__ import annotations

import json
from collections import Counter, defaultdict
from typing import Any, Dict, Iterable, List, Optional

from odyssey_schemas import (
    METRICS,
    CountByKeyOut,
    MetricValueOut,
    OverviewOut,
    TokenDayOut,
    TokenGroupOut,
    TokenReportOut,
    TrainabilityDayOut,
    TrainabilityGroupOut,
    TrainabilityReportOut,
)

from odyssey_api.domain.journey_stats import incomplete_kind

__all__ = ["overview", "trainability", "tokens"]


def _i(value: Any) -> int:
    return int(value or 0)


def _steps(r: Any) -> int:
    return (
        _i(r["trainable_steps"])
        + _i(r["superseded_steps"])
        + _i(r["not_trainable_steps"])
    )


def _exportable(r: Any) -> int:
    return _i(r["trainable_steps"]) if r["complete"] else 0


def _metric(
    key: str,
    value: Optional[float],
    *,
    state: Optional[str] = None,
    numerator: Optional[float] = None,
    denominator: Optional[float] = None,
) -> MetricValueOut:
    d = METRICS[key]
    if state is None:
        state = "no_data" if value is None else "complete"
    return MetricValueOut(
        key=d.key,
        label=d.label,
        unit=d.unit,
        direction=d.direction,
        description=d.description,
        value=value,
        state=state,
        numerator=numerator,
        denominator=denominator,
    )


def _ratio(key: str, num: float, den: float) -> MetricValueOut:
    if not den:
        return _metric(key, None, numerator=num, denominator=den)
    return _metric(key, num / den, numerator=num, denominator=den)


def overview(rows: List[Any]) -> OverviewOut:
    journeys = len(rows)
    complete = sum(1 for r in rows if r["complete"])
    steps = sum(_steps(r) for r in rows)
    trainable = sum(_i(r["trainable_steps"]) for r in rows)
    exportable = sum(_exportable(r) for r in rows)
    with_signals = sum(1 for r in rows if _i(r["num_signals"]) > 0)
    dpo = sum(_i(r["dpo_pairs"]) for r in rows)
    metered = sum(_i(r["metered_turns"]) for r in rows)
    assistant = sum(_i(r["assistant_turns"]) for r in rows)
    captured = sum(_i(r["input_tokens"]) + _i(r["output_tokens"]) for r in rows)
    trainable_tokens = sum(
        _i(r["trainable_output_tokens"]) for r in rows if r["complete"]
    )
    token_state = (
        "no_data"
        if metered == 0
        else ("partial" if metered < assistant else "complete")
    )
    latencies = [
        (r["avg_latency_ms"], _i(r["assistant_turns"]) or 1)
        for r in rows
        if r["avg_latency_ms"] is not None
    ]
    weight = sum(w for _, w in latencies)
    avg_latency = sum(v * w for v, w in latencies) / weight if weight else None

    return OverviewOut(
        metrics=[
            _metric(
                "journeys", float(journeys), state="complete" if journeys else "no_data"
            ),
            _ratio("complete_rate", complete, journeys),
            _ratio("trainable_yield", trainable, steps),
            _metric(
                "exportable_steps",
                float(exportable),
                state="complete" if journeys else "no_data",
            ),
            _metric(
                "dpo_pairs", float(dpo), state="complete" if journeys else "no_data"
            ),
            _ratio("signal_coverage", with_signals, journeys),
            _metric(
                "captured_tokens",
                float(captured) if metered else None,
                state=token_state,
                numerator=metered,
                denominator=assistant,
            ),
            _metric(
                "trainable_tokens",
                float(trainable_tokens) if metered else None,
                state=token_state,
                numerator=metered,
                denominator=assistant,
            ),
            _metric("avg_latency_ms", avg_latency),
        ]
    )


def _group(rows: Iterable[Any], key_of) -> List[TrainabilityGroupOut]:
    acc: Dict[str, List[int]] = defaultdict(lambda: [0, 0, 0, 0])
    for r in rows:
        bucket = acc[key_of(r) or "unknown"]
        bucket[0] += 1
        bucket[1] += _steps(r)
        bucket[2] += _i(r["trainable_steps"])
        bucket[3] += _exportable(r)
    out = [
        TrainabilityGroupOut(
            key=k,
            journeys=v[0],
            steps=v[1],
            trainable_steps=v[2],
            exportable_steps=v[3],
            yield_rate=(v[2] / v[1]) if v[1] else None,
        )
        for k, v in acc.items()
    ]
    return sorted(out, key=lambda g: (-g.journeys, g.key))


def _counts(counter: Counter) -> List[CountByKeyOut]:
    return [
        CountByKeyOut(key=k, count=c)
        for k, c in sorted(counter.items(), key=lambda kv: (-kv[1], kv[0]))
    ]


def trainability(rows: List[Any]) -> TrainabilityReportOut:
    reasons: Counter = Counter()
    incomplete: Counter = Counter()
    days: Dict[str, List[int]] = defaultdict(lambda: [0, 0, 0, 0, 0])
    for r in rows:
        for k, v in json.loads(r["step_reasons"] or "{}").items():
            reasons[k] += int(v)
        if not r["complete"]:
            incomplete[incomplete_kind(r["incomplete_reason"]) or "other"] += 1
        d = days[r["date"]]
        d[0] += 1
        d[1] += 1 if r["complete"] else 0
        d[2] += _steps(r)
        d[3] += _i(r["trainable_steps"])
        d[4] += _exportable(r)

    return TrainabilityReportOut(
        journeys=len(rows),
        complete_journeys=sum(1 for r in rows if r["complete"]),
        journeys_with_trainable=sum(
            1 for r in rows if r["complete"] and _i(r["trainable_steps"]) > 0
        ),
        steps=sum(_steps(r) for r in rows),
        trainable_steps=sum(_i(r["trainable_steps"]) for r in rows),
        exportable_steps=sum(_exportable(r) for r in rows),
        superseded_steps=sum(_i(r["superseded_steps"]) for r in rows),
        not_trainable_steps=sum(_i(r["not_trainable_steps"]) for r in rows),
        dpo_pairs=sum(_i(r["dpo_pairs"]) for r in rows),
        step_reasons=_counts(reasons),
        incomplete=_counts(incomplete),
        by_date=[
            TrainabilityDayOut(
                date=day,
                journeys=v[0],
                complete=v[1],
                steps=v[2],
                trainable_steps=v[3],
                exportable_steps=v[4],
            )
            for day, v in sorted(days.items())
        ],
        by_framework=_group(rows, lambda r: r["framework"]),
        by_product=_group(rows, lambda r: r["product_slug"]),
    )


def _token_group(acc: Dict[str, Dict[str, int]]) -> List[TokenGroupOut]:
    out = [
        TokenGroupOut(
            key=k,
            input_tokens=v.get("input", 0),
            output_tokens=v.get("output", 0),
            cache_read_tokens=v.get("cache_read", 0),
            reasoning_tokens=v.get("reasoning", 0),
            turns=v.get("turns", 0),
        )
        for k, v in acc.items()
    ]
    return sorted(out, key=lambda g: (-(g.input_tokens + g.output_tokens), g.key))


def tokens(rows: List[Any]) -> TokenReportOut:
    by_model: Dict[str, Dict[str, int]] = defaultdict(lambda: defaultdict(int))
    by_product: Dict[str, Dict[str, int]] = defaultdict(lambda: defaultdict(int))
    days: Dict[str, List[int]] = defaultdict(lambda: [0, 0, 0])
    totals: Dict[str, int] = defaultdict(int)
    for r in rows:
        for model, v in json.loads(r["tokens_by_model"] or "{}").items():
            for k, n in v.items():
                by_model[model][k] += int(n)
        product = by_product[r["product_slug"] or "unscoped"]
        product["input"] += _i(r["input_tokens"])
        product["output"] += _i(r["output_tokens"])
        product["cache_read"] += _i(r["cache_read_tokens"])
        product["reasoning"] += _i(r["reasoning_tokens"])
        product["turns"] += _i(r["metered_turns"])
        d = days[r["date"]]
        d[0] += _i(r["input_tokens"])
        d[1] += _i(r["output_tokens"])
        d[2] += _i(r["trainable_output_tokens"]) if r["complete"] else 0
        for col in (
            "input_tokens",
            "output_tokens",
            "cache_read_tokens",
            "reasoning_tokens",
            "trainable_output_tokens",
            "metered_turns",
            "assistant_turns",
        ):
            totals[col] += _i(r[col])
        if r["complete"]:
            totals["exportable_output_tokens"] += _i(r["trainable_output_tokens"])

    metered, assistant = totals["metered_turns"], totals["assistant_turns"]
    state = (
        "no_data"
        if metered == 0
        else ("partial" if metered < assistant else "complete")
    )
    return TokenReportOut(
        state=state,
        input_tokens=totals["input_tokens"],
        output_tokens=totals["output_tokens"],
        cache_read_tokens=totals["cache_read_tokens"],
        reasoning_tokens=totals["reasoning_tokens"],
        trainable_output_tokens=totals["trainable_output_tokens"],
        exportable_output_tokens=totals["exportable_output_tokens"],
        metered_turns=metered,
        assistant_turns=assistant,
        by_date=[
            TokenDayOut(
                date=day,
                input_tokens=v[0],
                output_tokens=v[1],
                trainable_output_tokens=v[2],
            )
            for day, v in sorted(days.items())
        ],
        by_model=_token_group(by_model),
        by_product=_token_group(by_product),
    )
