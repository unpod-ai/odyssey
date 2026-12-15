"""Per-journey curation numbers: trainability by step, tokens, signals.

The one place that turns a folded journey into the counts the index stores
and the detail view returns, so the journey list, the reports and one
journey's own page cannot disagree about how many trainable turns or tokens a
journey holds -- the same rule `domain.provenance` follows for timing.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field
from typing import Any, Dict, List, Mapping, Optional

from odyssey.dpo import dpo_pairs
from odyssey.fold import FoldResult

from odyssey_api.domain.provenance import turn_messages

__all__ = [
    "TokenCounts",
    "JourneyStats",
    "normalize_usage",
    "journey_stats",
    "step_ranges",
    "incomplete_kind",
]

# Each provider names its usage fields its own way; these are the spellings
# the integrations write (see `odyssey.integrations`), mapped onto four.
_INPUT_KEYS = (
    "input_tokens",
    "prompt_tokens",
    "prompt_token_count",
    "promptTokenCount",
)
_OUTPUT_KEYS = (
    "output_tokens",
    "completion_tokens",
    "candidates_token_count",
    "candidatesTokenCount",
)
_CACHE_KEYS = (
    "cache_read_input_tokens",
    "cache_read_tokens",
    "cached_tokens",
    "cached_content_token_count",
)
_REASONING_KEYS = ("reasoning_tokens", "thoughts_token_count")


def _first_int(usage: Mapping[str, Any], keys: tuple) -> Optional[int]:
    for key in keys:
        value = usage.get(key)
        if isinstance(value, bool):
            continue
        if isinstance(value, (int, float)):
            return int(value)
    return None


@dataclass(frozen=True)
class TokenCounts:
    input_tokens: Optional[int] = None
    output_tokens: Optional[int] = None
    cache_read_tokens: Optional[int] = None
    reasoning_tokens: Optional[int] = None

    @property
    def metered(self) -> bool:
        return self.input_tokens is not None or self.output_tokens is not None


def normalize_usage(usage: Optional[Mapping[str, Any]]) -> Optional[TokenCounts]:
    """One turn's usage dict in four names, or None when it reported none."""
    if not usage:
        return None
    counts = TokenCounts(
        input_tokens=_first_int(usage, _INPUT_KEYS),
        output_tokens=_first_int(usage, _OUTPUT_KEYS),
        cache_read_tokens=_first_int(usage, _CACHE_KEYS),
        reasoning_tokens=_first_int(usage, _REASONING_KEYS),
    )
    return counts if counts.metered else None


@dataclass
class JourneyStats:
    num_messages: int = 0
    num_signals: int = 0
    has_voice: bool = False
    steps: int = 0
    trainable_steps: int = 0
    superseded_steps: int = 0
    not_trainable_steps: int = 0
    step_reasons: Dict[str, int] = field(default_factory=dict)
    sft_examples: int = 0
    dpo_pairs: int = 0
    input_tokens: int = 0
    output_tokens: int = 0
    cache_read_tokens: int = 0
    reasoning_tokens: int = 0
    trainable_output_tokens: int = 0
    metered_turns: int = 0
    assistant_turns: int = 0
    models: List[str] = field(default_factory=list)
    # {model_id: {"input": n, "output": n, "cache_read": n, "reasoning": n, "turns": n}}
    tokens_by_model: Dict[str, Dict[str, int]] = field(default_factory=dict)


def step_ranges(result: FoldResult) -> List[tuple]:
    """``(start, end)`` of each step in the flat message list.

    Steps are cumulative prefixes of one list, so a step is fully described by
    where its own turn starts and ends -- the range, not a copy.
    """
    ranges = []
    start = 0
    for step in result.journey.steps:
        end = len(step.messages)
        ranges.append((start, end))
        start = end
    return ranges


def _reason_at(result: FoldResult, index: int) -> Optional[str]:
    reasons = result.message_reasons
    return reasons[index] if 0 <= index < len(reasons) else None


def _model_at(result: FoldResult, index: int) -> Optional[str]:
    models = result.message_model_ids
    return models[index] if 0 <= index < len(models) else None


def journey_stats(result: FoldResult) -> JourneyStats:
    messages = turn_messages(result)
    stats = JourneyStats(
        num_messages=len(messages),
        num_signals=len(result.signals),
        has_voice=bool(result.voice_events),
        steps=len(result.journey.steps),
        models=list(result.model_ids),
    )

    reasons: Counter = Counter()
    for (_start, end), step in zip(step_ranges(result), result.journey.steps):
        status = step.trainable_status
        if status == "trainable":
            stats.trainable_steps += 1
        elif status == "superseded":
            stats.superseded_steps += 1
        else:
            stats.not_trainable_steps += 1
        reason = _reason_at(result, end - 1)
        if reason:
            reasons[reason] += 1
    stats.step_reasons = dict(reasons)
    stats.sft_examples = stats.trainable_steps if result.complete else 0
    stats.dpo_pairs = len(dpo_pairs(result)) if result.complete else 0

    for i, message in enumerate(messages):
        if message.role != "assistant":
            continue
        stats.assistant_turns += 1
        counts = normalize_usage(message.usage)
        if counts is None:
            continue
        stats.metered_turns += 1
        stats.input_tokens += counts.input_tokens or 0
        stats.output_tokens += counts.output_tokens or 0
        stats.cache_read_tokens += counts.cache_read_tokens or 0
        stats.reasoning_tokens += counts.reasoning_tokens or 0
        if message.trainable_status == "trainable":
            stats.trainable_output_tokens += counts.output_tokens or 0
        model = _model_at(result, i) or "unknown"
        bucket = stats.tokens_by_model.setdefault(
            model,
            {"input": 0, "output": 0, "cache_read": 0, "reasoning": 0, "turns": 0},
        )
        bucket["input"] += counts.input_tokens or 0
        bucket["output"] += counts.output_tokens or 0
        bucket["cache_read"] += counts.cache_read_tokens or 0
        bucket["reasoning"] += counts.reasoning_tokens or 0
        bucket["turns"] += 1
    return stats


def incomplete_kind(reason: Optional[str]) -> Optional[str]:
    """`FoldResult.incomplete_reason` reduced to a groupable cause."""
    if not reason:
        return None
    if reason.startswith("writer conflict"):
        return "writer_conflict"
    if reason.startswith("missing seq"):
        return "missing_seq"
    if reason.startswith("no terminal"):
        return "no_terminal"
    return "other"
