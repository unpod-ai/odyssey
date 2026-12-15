"""odyssey-schemas — pydantic DTOs for `services/api` (item 8.1).

Every model here is a stable, narrowed wire shape for data that already has
one real source of truth elsewhere in the monorepo (a dataclass in
`odyssey.primitives`, or a `registry.yaml` entry written by
`odyssey_dataprep.datasets` / `odyssey_training.models_registry` /
`odyssey_eval.eval_datasets`). This package adds no new data and no
business logic — only the response/request shapes `services/api`'s
routers return, and the input `openapi.json` generation (item 8.3) needs.
"""

from __future__ import annotations

from typing import Any, Dict, List, Literal, Optional

from pydantic import BaseModel

from odyssey_schemas.metrics import METRICS, MetricDef

__all__ = [
    "METRICS",
    "MetricDef",
    "WhoAmIOut",
    "ToolCallOut",
    "ToolResultOut",
    "TokenUsageOut",
    "MessageOut",
    "SignalOut",
    "VoiceEventOut",
    "RewardComponentOut",
    "RewardOut",
    "TrainabilityOut",
    "TokensOut",
    "JourneyEventOut",
    "JourneyEventsOut",
    "JourneyPreviewOut",
    "MetricValueOut",
    "OverviewOut",
    "CountByKeyOut",
    "FacetsOut",
    "TrainabilityDayOut",
    "TrainabilityGroupOut",
    "TrainabilityReportOut",
    "TokenDayOut",
    "TokenGroupOut",
    "TokenReportOut",
    "HealthOut",
    "StepOut",
    "JourneyMetricsOut",
    "JourneyProvenanceOut",
    "JourneySummaryOut",
    "JourneyDetailOut",
    "JourneyPageOut",
    "DatasetVersionOut",
    "DatasetOut",
    "ModelVersionOut",
    "ModelOut",
    "EvalRunOut",
    "EvalRunPageOut",
    "ExportArtifactOut",
    "ExportPageOut",
    "MetricsSnapshotOut",
    "MetricsPageOut",
    "ProductOut",
    "ProductCountOut",
    "ProjectCountOut",
    "DateCountOut",
    "CountsOut",
]


class HealthOut(BaseModel):
    status: str


class WhoAmIOut(BaseModel):
    """Who the presented key is. ``open`` means the API has no admin key and
    no read keys configured, so every caller is admitted -- a dev setup, and
    the UI says so."""

    mode: Literal["open", "admin", "product"]
    product_slug: Optional[str] = None
    name: Optional[str] = None


class StepOut(BaseModel):
    index: int
    trainable_status: str
    message_count: int
    # The step is ``messages[message_start:message_end]`` of the journey's
    # flat message list, and its training example is ``messages[:message_end]``
    # -- steps are cumulative, so they are given as ranges, never as copies.
    message_start: int = 0
    message_end: int = 0
    # The rule that labelled the step's last turn -- see `MessageOut`.
    trainable_reason: Optional[str] = None
    # Schema 2.1, off the step's own assistant turn: who served it and what the
    # caller waited for. `None` for a step recorded before 2.1, or by an
    # integration that cannot time its provider (see `latency_ms` in
    # `docs/journey-schema.md`).
    provider: Optional[str] = None
    latency_ms: Optional[float] = None
    ttft_ms: Optional[float] = None


class JourneyMetricsOut(BaseModel):
    steps: Optional[int] = None
    aggregated_reward: Optional[float] = None
    num_tool_calls: Optional[int] = None
    num_tool_failures: Optional[int] = None
    tool_error_rate: Optional[float] = None


class JourneyProvenanceOut(BaseModel):
    """Schema 2.1: what recorded a journey, what served it, how long it took.

    Averages rather than totals — a journey's turns are a conversation, and the
    number a deployment tunes against is what one reply costs.
    """

    framework: Optional[str] = None
    parent_journey_id: Optional[str] = None
    providers: List[str] = []
    avg_latency_ms: Optional[float] = None
    avg_ttft_ms: Optional[float] = None


class ToolCallOut(BaseModel):
    id: Optional[str] = None
    name: str
    arguments: Dict[str, Any] = {}


class ToolResultOut(BaseModel):
    id: str
    name: str
    arguments: Dict[str, Any] = {}
    response: Any = None
    error: Optional[str] = None


class TokenUsageOut(BaseModel):
    """One turn's usage, with each provider's key names mapped onto four."""

    input_tokens: Optional[int] = None
    output_tokens: Optional[int] = None
    cache_read_tokens: Optional[int] = None
    reasoning_tokens: Optional[int] = None


class SignalOut(BaseModel):
    signal: str
    target_seq: int
    # Position of the targeted turn in `JourneyDetailOut.messages`, or None
    # when the signal targets an event that is not a message.
    target_index: Optional[int] = None
    regen_order: Optional[int] = None
    edited_output: Optional[str] = None


class MessageOut(BaseModel):
    """One turn of the conversation, exactly once.

    ``trainable_reason`` names the rule that set ``trainable_status``:
    ``assistant_default``, ``thumbs_up``, ``thumbs_down``, ``superseded``,
    ``interrupted``, ``summarization_boundary`` or ``context_role`` (system,
    user and tool turns are context, not targets).
    """

    index: int
    seq: Optional[int] = None
    role: str
    content: Optional[str] = None
    reasoning: Optional[str] = None
    tool_calls: List[ToolCallOut] = []
    tool_result: Optional[ToolResultOut] = None
    usage: Optional[TokenUsageOut] = None
    finish_reason: Optional[str] = None
    model_id: Optional[str] = None
    provider: Optional[str] = None
    latency_ms: Optional[float] = None
    ttft_ms: Optional[float] = None
    trainable_status: str
    trainable_reason: Optional[str] = None
    metadata: Optional[Dict[str, Any]] = None


class VoiceEventOut(BaseModel):
    voice_kind: str
    text: Optional[str] = None
    confidence: Optional[float] = None
    latency_ms: Optional[float] = None
    metadata: Optional[Dict[str, Any]] = None


class RewardComponentOut(BaseModel):
    name: str
    value: float
    scaled_value: Optional[float] = None
    explanation: Optional[str] = None
    weight: float = 1.0


class RewardOut(BaseModel):
    aggregated_value: Optional[float] = None
    aggregation_method: Optional[str] = None
    components: List[RewardComponentOut] = []


class TrainabilityOut(BaseModel):
    """Whether, and how much of, a journey reaches a training file.

    ``exportable`` is the journey-level gate (complete: no gap, a terminal
    event, one writer); a trainable turn in a journey that fails it is still
    never exported, and ``blocked_reason`` says why.
    """

    exportable: bool
    blocked_reason: Optional[str] = None
    trainable_steps: int = 0
    superseded_steps: int = 0
    not_trainable_steps: int = 0
    step_reasons: Dict[str, int] = {}
    sft_examples: int = 0
    dpo_pairs: int = 0


class TokensOut(BaseModel):
    """Token totals over a journey's assistant turns.

    ``metered_turns`` of ``assistant_turns`` reported usage at all; when it is
    lower, every total here is a lower bound, not the real figure.
    """

    input_tokens: int = 0
    output_tokens: int = 0
    cache_read_tokens: int = 0
    reasoning_tokens: int = 0
    trainable_output_tokens: int = 0
    metered_turns: int = 0
    assistant_turns: int = 0


class JourneySummaryOut(BaseModel):
    journey_id: str
    date: str
    complete: bool
    provenance: JourneyProvenanceOut = JourneyProvenanceOut()
    product_slug: Optional[str] = None
    project: Optional[str] = None
    data_source: Optional[str] = None
    models: List[str] = []
    incomplete_reason: Optional[str] = None
    num_messages: Optional[int] = None
    num_signals: Optional[int] = None
    has_voice: bool = False
    aggregated_reward: Optional[float] = None
    trainable_steps: Optional[int] = None
    superseded_steps: Optional[int] = None
    not_trainable_steps: Optional[int] = None
    dpo_pairs: Optional[int] = None
    input_tokens: Optional[int] = None
    output_tokens: Optional[int] = None
    trainable_output_tokens: Optional[int] = None


class JourneyDetailOut(BaseModel):
    journey_id: str
    complete: bool
    incomplete_reason: Optional[str] = None
    metrics: JourneyMetricsOut
    provenance: JourneyProvenanceOut = JourneyProvenanceOut()
    steps: List[StepOut]
    product_slug: Optional[str] = None
    date: Optional[str] = None
    data_source: Optional[str] = None
    started_at: Optional[str] = None
    journey_metadata: Optional[Dict[str, Any]] = None
    models: List[str] = []
    messages: List[MessageOut] = []
    signals: List[SignalOut] = []
    voice_events: List[VoiceEventOut] = []
    reward: Optional[RewardOut] = None
    trainability: Optional[TrainabilityOut] = None
    tokens: Optional[TokensOut] = None
    missing_seqs: List[int] = []
    duplicates_dropped: int = 0
    rejected_after_terminal: int = 0
    writers: List[str] = []


class JourneyEventOut(BaseModel):
    """One `JourneyEvent` as written on disk, payload left as JSON."""

    seq: int
    kind: str
    ts: Optional[str] = None
    event_id: str
    model_id: Optional[str] = None
    payload: Dict[str, Any] = {}
    metadata: Optional[Dict[str, Any]] = None


class JourneyEventsOut(BaseModel):
    journey_id: str
    header: Dict[str, Any] = {}
    events: List[JourneyEventOut]


class JourneyPreviewOut(BaseModel):
    """The rows this one journey would add to a training file."""

    journey_id: str
    format: Literal["sft", "dpo", "trajectory"]
    exportable: bool
    blocked_reason: Optional[str] = None
    rows: List[Dict[str, Any]]


class MetricValueOut(BaseModel):
    """A metric's value with its definition, so no screen needs its own copy
    of what a number means.

    ``state`` keeps a missing measurement apart from a zero: ``no_data``
    means there was nothing to measure (``value`` is None, never 0);
    ``partial`` means it was measured over only part of the data (tokens
    when some turns reported no usage) and ``value`` is a lower bound.
    """

    key: str
    label: str
    unit: str
    direction: Literal["up", "down", "neutral"]
    description: str
    value: Optional[float] = None
    state: Literal["complete", "partial", "no_data"]
    numerator: Optional[float] = None
    denominator: Optional[float] = None


class OverviewOut(BaseModel):
    metrics: List[MetricValueOut]


class CountByKeyOut(BaseModel):
    key: str
    count: int


class FacetsOut(BaseModel):
    """The values each list filter can take, with how many journeys have it --
    what a filter dropdown offers, over the journeys the caller may see."""

    product: List[CountByKeyOut] = []
    framework: List[CountByKeyOut] = []
    provider: List[CountByKeyOut] = []
    model: List[CountByKeyOut] = []
    data_source: List[CountByKeyOut] = []
    date: List[CountByKeyOut] = []


class TrainabilityDayOut(BaseModel):
    date: str
    journeys: int
    complete: int
    steps: int
    trainable_steps: int
    exportable_steps: int


class TrainabilityGroupOut(BaseModel):
    key: str
    journeys: int
    steps: int
    trainable_steps: int
    exportable_steps: int
    yield_rate: Optional[float] = None


class TrainabilityReportOut(BaseModel):
    """Where captured turns go, and where they are lost on the way to a file.

    The funnel is journeys captured -> complete -> with a trainable turn, and
    steps captured -> trainable -> exportable (trainable *and* in a complete
    journey). ``step_reasons`` counts every step by the rule that labelled
    its last turn; ``incomplete`` counts incomplete journeys by cause.
    """

    journeys: int
    complete_journeys: int
    journeys_with_trainable: int
    steps: int
    trainable_steps: int
    exportable_steps: int
    superseded_steps: int
    not_trainable_steps: int
    dpo_pairs: int
    step_reasons: List[CountByKeyOut]
    incomplete: List[CountByKeyOut]
    by_date: List[TrainabilityDayOut]
    by_framework: List[TrainabilityGroupOut]
    by_product: List[TrainabilityGroupOut]


class TokenDayOut(BaseModel):
    date: str
    input_tokens: int
    output_tokens: int
    trainable_output_tokens: int


class TokenGroupOut(BaseModel):
    key: str
    input_tokens: int
    output_tokens: int
    cache_read_tokens: int = 0
    reasoning_tokens: int = 0
    turns: int = 0


class TokenReportOut(BaseModel):
    """Captured vs trainable tokens. When ``metered_turns`` is below
    ``assistant_turns`` every total is a lower bound (``state`` = partial)."""

    state: Literal["complete", "partial", "no_data"]
    input_tokens: int
    output_tokens: int
    cache_read_tokens: int
    reasoning_tokens: int
    trainable_output_tokens: int
    exportable_output_tokens: int
    metered_turns: int
    assistant_turns: int
    by_date: List[TokenDayOut]
    by_model: List[TokenGroupOut]
    by_product: List[TokenGroupOut]


class JourneyPageOut(BaseModel):
    items: List[JourneySummaryOut]
    next_cursor: Optional[str] = None
    has_more: bool
    total: int


class DatasetVersionOut(BaseModel):
    version: int
    manifest_sha256: str
    uri: str


class DatasetOut(BaseModel):
    name: str
    versions: List[DatasetVersionOut]


class ModelVersionOut(BaseModel):
    version: int
    sha256: str
    uri: str
    base_model: Optional[str] = None
    corpus_version: Optional[str] = None


class ModelOut(BaseModel):
    name: str
    versions: List[ModelVersionOut]


class EvalRunOut(BaseModel):
    benchmark_name: str
    metric_name: str
    mean_score: float
    report_path: str


class EvalRunPageOut(BaseModel):
    items: List[EvalRunOut]
    next_cursor: Optional[str] = None
    has_more: bool
    total: int


class ExportArtifactOut(BaseModel):
    name: str
    path: str
    rows: int
    sha256: str


class ExportPageOut(BaseModel):
    items: List[ExportArtifactOut]
    next_cursor: Optional[str] = None
    has_more: bool
    total: int


class MetricsSnapshotOut(BaseModel):
    ts: str
    hostname: str
    os: str
    cpu_count: Optional[int] = None
    memory_total_bytes: Optional[int] = None
    memory_available_bytes: Optional[int] = None
    disk_total_bytes: Optional[int] = None
    disk_free_bytes: Optional[int] = None
    project: Optional[str] = None
    public_ip: Optional[str] = None


class MetricsPageOut(BaseModel):
    items: List[MetricsSnapshotOut]
    next_cursor: Optional[str] = None
    has_more: bool
    total: int


class ProductOut(BaseModel):
    slug: str
    name: str


class ProductCountOut(BaseModel):
    product_slug: Optional[str] = None
    count: int


class ProjectCountOut(BaseModel):
    product_slug: Optional[str] = None
    project: Optional[str] = None
    count: int


class DateCountOut(BaseModel):
    date: str
    count: int


class CountsOut(BaseModel):
    by_product: List[ProductCountOut]
    by_project: List[ProjectCountOut]
    by_date: List[DateCountOut] = []
