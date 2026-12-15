"""The metric registry: every number the dashboard shows, defined once.

A tile, a column, a digest or a report reads its label, unit, direction and
meaning from here, so two screens can never describe one number two ways.
Adapted from LangWatch's analytics registry (see
``reports/LLM observability reports for Odyssey.md``, item 1), with its rule
kept: a ratio or average over nothing is "no data", never zero.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, Literal

__all__ = ["MetricDef", "METRICS"]


@dataclass(frozen=True)
class MetricDef:
    key: str
    label: str
    # "count", "ratio" (0..1), "tokens" or "ms".
    unit: str
    # Which way is good: "up", "down", or "neutral" when neither is.
    direction: Literal["up", "down", "neutral"]
    description: str


_DEFS = [
    MetricDef(
        "journeys",
        "Journeys captured",
        "count",
        "neutral",
        "Journeys the collector has written, in the selected range.",
    ),
    MetricDef(
        "complete_rate",
        "Complete",
        "ratio",
        "up",
        "Share of journeys with no gap in seq, a terminal event and a single "
        "writer. Only complete journeys are ever exported.",
    ),
    MetricDef(
        "trainable_yield",
        "Trainable-turn yield",
        "ratio",
        "up",
        "Share of captured steps whose final turn is labelled trainable.",
    ),
    MetricDef(
        "exportable_steps",
        "Exportable examples",
        "count",
        "up",
        "Trainable steps inside complete journeys: the SFT rows an export "
        "would write today.",
    ),
    MetricDef(
        "dpo_pairs",
        "DPO pairs",
        "count",
        "up",
        "Preference pairs from regenerations and edits in complete journeys.",
    ),
    MetricDef(
        "signal_coverage",
        "Signal coverage",
        "ratio",
        "up",
        "Share of journeys carrying at least one human signal (thumbs, "
        "regeneration or edit).",
    ),
    MetricDef(
        "captured_tokens",
        "Captured tokens",
        "tokens",
        "neutral",
        "Input plus output tokens over every assistant turn that reported "
        "usage. A lower bound when some turns reported none.",
    ),
    MetricDef(
        "trainable_tokens",
        "Exportable output tokens",
        "tokens",
        "up",
        "Output tokens of trainable assistant turns in complete journeys: "
        "the target tokens a fine-tune would learn from.",
    ),
    MetricDef(
        "avg_latency_ms",
        "Avg reply latency",
        "ms",
        "down",
        "Mean provider latency per assistant turn, over journeys that "
        "recorded timing.",
    ),
]

METRICS: Dict[str, MetricDef] = {m.key: m for m in _DEFS}
