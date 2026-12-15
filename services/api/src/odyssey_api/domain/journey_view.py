"""One journey as the detail view, preview and export show it.

The conversation goes out as one flat, de-duplicated message list. Steps are
cumulative prefixes of it, so they are sent as index ranges: serializing each
step's own copy would repeat the conversation once per turn and make the
response quadratic in its length (see `odyssey.export.journey_to_dict`'s
``last_step_only``, which exists for the same reason).
"""

from __future__ import annotations

import dataclasses
import json
from typing import Any, Dict, Iterator, List, Literal, Optional

from odyssey.dpo import dpo_pairs
from odyssey.export import trajectory_row
from odyssey.fold import FoldResult
from odyssey.jsonl import encode_event
from odyssey.primitives import JourneyEvent, Message
from odyssey.sft import sft_examples
from odyssey_schemas import (
    JourneyDetailOut,
    JourneyEventOut,
    JourneyEventsOut,
    JourneyMetricsOut,
    JourneyProvenanceOut,
    MessageOut,
    RewardComponentOut,
    RewardOut,
    SignalOut,
    StepOut,
    TokensOut,
    TokenUsageOut,
    ToolCallOut,
    ToolResultOut,
    TrainabilityOut,
    VoiceEventOut,
)

from odyssey_api.domain.journey_stats import (
    JourneyStats,
    journey_stats,
    normalize_usage,
    step_ranges,
)
from odyssey_api.domain.journeys import LoadedJourney
from odyssey_api.domain.provenance import Provenance, turn_messages

__all__ = [
    "PreviewFormat",
    "detail",
    "events",
    "preview_rows",
    "provenance_out",
]

PreviewFormat = Literal["sft", "dpo", "trajectory"]

# Message metadata keys the SDK owns (`_odyssey_*`) are bookkeeping, not
# conversation; they stay in the raw events tab, out of the chat view.
_HIDDEN_META_PREFIX = "_odyssey"


def provenance_out(marks: Provenance) -> JourneyProvenanceOut:
    return JourneyProvenanceOut(
        framework=marks.framework,
        parent_journey_id=marks.parent_journey_id,
        providers=list(marks.providers),
        avg_latency_ms=marks.avg_latency_ms,
        avg_ttft_ms=marks.avg_ttft_ms,
    )


def _jsonable(value: Any) -> Any:
    """Tool payloads are arbitrary Python; round-trip anything JSON can't
    carry through ``str`` rather than failing the whole response."""
    return json.loads(json.dumps(value, default=str))


def _message_out(
    index: int,
    message: Message,
    seq: Optional[int],
    model_id: Optional[str],
    reason: Optional[str],
) -> MessageOut:
    counts = normalize_usage(message.usage)
    meta = {
        k: v
        for k, v in (message.metadata or {}).items()
        if not str(k).startswith(_HIDDEN_META_PREFIX)
    }
    tr = message.tool_response
    return MessageOut(
        index=index,
        seq=seq,
        role=message.role,
        content=message.content,
        reasoning=message.reasoning,
        tool_calls=[
            ToolCallOut(id=c.id, name=c.name, arguments=_jsonable(c.arguments or {}))
            for c in (message.tool_calls or [])
        ],
        tool_result=(
            ToolResultOut(
                id=tr.id,
                name=tr.name,
                arguments=_jsonable(tr.arguments or {}),
                response=_jsonable(tr.response),
                error=tr.error,
            )
            if tr is not None
            else None
        ),
        usage=(
            TokenUsageOut(**dataclasses.asdict(counts)) if counts is not None else None
        ),
        finish_reason=message.finish_reason,
        model_id=model_id,
        provider=message.provider,
        latency_ms=message.latency_ms,
        ttft_ms=message.ttft_ms,
        trainable_status=message.trainable_status,
        trainable_reason=reason,
        metadata=_jsonable(meta) if meta else None,
    )


def _at(values: List[Any], i: int) -> Any:
    return values[i] if 0 <= i < len(values) else None


def _trainability(result: FoldResult, stats: JourneyStats) -> TrainabilityOut:
    return TrainabilityOut(
        exportable=result.complete,
        blocked_reason=result.incomplete_reason,
        trainable_steps=stats.trainable_steps,
        superseded_steps=stats.superseded_steps,
        not_trainable_steps=stats.not_trainable_steps,
        step_reasons=stats.step_reasons,
        sft_examples=stats.sft_examples,
        dpo_pairs=stats.dpo_pairs,
    )


def _tokens(stats: JourneyStats) -> TokensOut:
    return TokensOut(
        input_tokens=stats.input_tokens,
        output_tokens=stats.output_tokens,
        cache_read_tokens=stats.cache_read_tokens,
        reasoning_tokens=stats.reasoning_tokens,
        trainable_output_tokens=stats.trainable_output_tokens,
        metered_turns=stats.metered_turns,
        assistant_turns=stats.assistant_turns,
    )


def detail(loaded: LoadedJourney) -> JourneyDetailOut:
    result = loaded.result
    stats = journey_stats(result)
    flat = turn_messages(result)
    seqs = result.message_seqs if len(result.message_seqs) == len(flat) else []
    index_of_seq = {seq: i for i, seq in enumerate(seqs)}

    messages = [
        _message_out(
            i,
            m,
            _at(seqs, i),
            _at(result.message_model_ids, i) if seqs else None,
            _at(result.message_reasons, i) if seqs else None,
        )
        for i, m in enumerate(flat)
    ]

    steps: List[StepOut] = []
    for i, ((start, end), step) in enumerate(
        zip(step_ranges(result), result.journey.steps)
    ):
        answer = next(
            (m for m in reversed(step.messages) if m.role == "assistant"), None
        )
        steps.append(
            StepOut(
                index=i,
                trainable_status=step.trainable_status,
                message_count=len(step.messages),
                message_start=start,
                message_end=end,
                trainable_reason=messages[end - 1].trainable_reason if end else None,
                provider=answer.provider if answer else None,
                latency_ms=answer.latency_ms if answer else None,
                ttft_ms=answer.ttft_ms if answer else None,
            )
        )

    reward = result.journey.reward
    metrics = result.journey.metrics
    header = loaded.header
    return JourneyDetailOut(
        journey_id=result.journey_id,
        complete=result.complete,
        incomplete_reason=result.incomplete_reason,
        metrics=JourneyMetricsOut(
            steps=metrics.steps if metrics else None,
            aggregated_reward=metrics.aggregated_reward if metrics else None,
            num_tool_calls=metrics.num_tool_calls if metrics else None,
            num_tool_failures=metrics.num_tool_failures if metrics else None,
            tool_error_rate=metrics.tool_error_rate if metrics else None,
        ),
        provenance=provenance_out(loaded.marks),
        steps=steps,
        product_slug=loaded.product_slug,
        date=loaded.date,
        data_source=header.data_source,
        started_at=header.started_at,
        journey_metadata=(
            _jsonable(header.journey_metadata) if header.journey_metadata else None
        ),
        models=list(result.model_ids),
        messages=messages,
        signals=[
            SignalOut(
                signal=s.signal,
                target_seq=s.target_seq,
                target_index=index_of_seq.get(s.target_seq),
                regen_order=s.regen_order,
                edited_output=s.edited_output,
            )
            for s in result.signals
        ],
        voice_events=[
            VoiceEventOut(
                voice_kind=v.voice_kind,
                text=v.text,
                confidence=v.confidence,
                latency_ms=v.latency_ms,
                metadata=_jsonable(v.metadata) if v.metadata else None,
            )
            for v in result.voice_events
        ],
        reward=(
            RewardOut(
                aggregated_value=reward.aggregated_value,
                aggregation_method=reward.aggregation_method,
                components=[
                    RewardComponentOut(
                        name=c.name,
                        value=c.value,
                        scaled_value=c.scaled_value,
                        explanation=c.explanation,
                        weight=c.weight,
                    )
                    for c in (reward.components or [])
                ],
            )
            if reward is not None
            else None
        ),
        trainability=_trainability(result, stats),
        tokens=_tokens(stats),
        missing_seqs=list(result.missing_seqs),
        duplicates_dropped=result.duplicates_dropped,
        rejected_after_terminal=result.rejected_after_terminal,
        writers=list(result.writers),
    )


def _event_out(event: JourneyEvent) -> JourneyEventOut:
    # `encode_event` is the on-disk encoding, so the raw tab shows exactly what
    # the shard holds (None-valued keys dropped), not a re-serialization of it.
    d = json.loads(encode_event(event))
    payload_key = event.kind
    return JourneyEventOut(
        seq=event.seq,
        kind=event.kind,
        ts=event.ts,
        event_id=event.event_id,
        model_id=event.model_id,
        payload=d.get(payload_key) or {},
        metadata=d.get("metadata"),
    )


def events(loaded: LoadedJourney) -> JourneyEventsOut:
    header = {
        k: v for k, v in dataclasses.asdict(loaded.header).items() if v is not None
    }
    return JourneyEventsOut(
        journey_id=loaded.result.journey_id,
        header=_jsonable(header),
        events=[_event_out(e) for e in sorted(loaded.events, key=lambda e: e.seq)],
    )


def preview_rows(result: FoldResult, fmt: PreviewFormat) -> List[Dict[str, Any]]:
    """The rows one journey adds to a training file of ``fmt``.

    The same gate every exporter applies: an incomplete journey adds no SFT or
    DPO rows. A Trajectory row is still produced, flagged by its diagnostics,
    because that format exists to carry incomplete journeys honestly.
    """
    if fmt == "trajectory":
        return [_jsonable(trajectory_row(result))]
    if not result.trainable:
        return []
    if fmt == "sft":
        return [_jsonable(r) for r in sft_examples(result)]
    return [_jsonable(r) for r in dpo_pairs(result)]


def raw_event_lines(loaded: LoadedJourney) -> Iterator[str]:
    """The journey's events as they sit on disk, one JSON object per line.
    Each event carries its own ``journey_id``, so concatenated journeys stay
    separable."""
    for event in sorted(loaded.events, key=lambda e: e.seq):
        yield encode_event(event)
