import type { JourneyDetailOut, MessageOut, SignalOut } from "@odyssey/sdk";
import { Badge } from "@/components/Badge";
import { formatMs, formatNumber } from "@/lib/format";
import { reasonDetail, reasonLabel, statusTone } from "@/lib/trainability";

const ROLE_LABEL: Record<string, string> = {
  system: "System",
  user: "User",
  assistant: "Agent",
  tool: "Tool",
};

const SIGNAL_LABEL: Record<string, string> = {
  thumbs_up: "👍 Thumbs up",
  thumbs_down: "👎 Thumbs down",
  regenerated: "↻ Regenerated",
  user_edit: "✎ Edited by user",
};

function json(value: unknown): string {
  if (typeof value === "string") return value;
  return JSON.stringify(value, null, 2);
}

function TrainBadge({ m }: { m: MessageOut }) {
  if (m.role !== "assistant" && m.trainable_reason === "context_role") {
    return null; // context turns: the default, nothing to say
  }
  const tone = statusTone(m.trainable_status);
  return (
    <Badge variant={tone} title={reasonDetail(m.trainable_reason)}>
      {m.trainable_status.replace("_", " ")}
      {m.trainable_reason &&
      m.trainable_reason !== "assistant_default" &&
      m.trainable_reason !== m.trainable_status
        ? ` · ${reasonLabel(m.trainable_reason)}`
        : ""}
    </Badge>
  );
}

function Meta({ m }: { m: MessageOut }) {
  const bits: string[] = [];
  if (m.model_id) bits.push(m.model_id);
  else if (m.provider) bits.push(m.provider);
  if (m.latency_ms != null) bits.push(formatMs(m.latency_ms));
  if (m.ttft_ms != null) bits.push(`TTFT ${formatMs(m.ttft_ms)}`);
  if (m.usage) {
    bits.push(
      `${formatNumber(m.usage.input_tokens)} in · ${formatNumber(m.usage.output_tokens)} out` +
        (m.usage.cache_read_tokens ? ` · ${formatNumber(m.usage.cache_read_tokens)} cached` : ""),
    );
  } else if (m.role === "assistant") {
    bits.push("no usage reported");
  }
  if (m.finish_reason && m.finish_reason !== "stop") bits.push(m.finish_reason);
  if (!bits.length) return null;
  return <div className="msg-meta">{bits.join(" · ")}</div>;
}

function Signals({ signals }: { signals: SignalOut[] }) {
  if (!signals.length) return null;
  return (
    <div className="msg-signals">
      {signals.map((s, i) => (
        <div key={i} className={`signal signal-${s.signal}`}>
          <span>{SIGNAL_LABEL[s.signal] ?? s.signal}</span>
          {s.edited_output ? <span className="signal-edit">“{s.edited_output}”</span> : null}
        </div>
      ))}
    </div>
  );
}

function Message({ m, signals }: { m: MessageOut; signals: SignalOut[] }) {
  const dim = m.trainable_status === "superseded" || m.trainable_reason === "thumbs_down";
  return (
    <div className={`msg msg-${m.role}${dim ? " msg-dim" : ""}`} id={`m${m.index}`}>
      <div className="msg-head">
        <span className={`role role-${m.role}`}>{ROLE_LABEL[m.role] ?? m.role}</span>
        <TrainBadge m={m} />
        <span className="msg-index">#{m.index}</span>
      </div>
      {m.reasoning ? (
        <details className="msg-reasoning">
          <summary>Reasoning</summary>
          <p>{m.reasoning}</p>
        </details>
      ) : null}
      {m.content ? <div className="msg-content">{m.content}</div> : null}
      {m.tool_calls?.map((c, i) => (
        <div key={c.id ?? i} className="tool-block">
          <div className="tool-head">
            <span className="tool-kind">call</span>
            <span className="mono">{c.name}</span>
            {c.id ? <span className="tool-id mono">{c.id}</span> : null}
          </div>
          <pre className="code">{json(c.arguments)}</pre>
        </div>
      ))}
      {m.tool_result ? (
        <div className={`tool-block${m.tool_result.error ? " tool-error" : ""}`}>
          <div className="tool-head">
            <span className="tool-kind">result</span>
            <span className="mono">{m.tool_result.name}</span>
            {m.tool_result.error ? <Badge variant="danger">{m.tool_result.error}</Badge> : null}
          </div>
          {m.tool_result.response !== null && m.tool_result.response !== undefined ? (
            <pre className="code">{json(m.tool_result.response)}</pre>
          ) : (
            <p className="muted small">No response returned.</p>
          )}
        </div>
      ) : null}
      {m.role === "system" ? null : <Meta m={m} />}
      <Signals signals={signals} />
    </div>
  );
}

/** The conversation, once, in order, with each turn's trainability and the
 * human signals that changed it shown where they landed. Step boundaries
 * mark where each training example ends. */
export function Conversation({ journey }: { journey: JourneyDetailOut }) {
  const messages = journey.messages ?? [];
  if (!messages.length) {
    return <p className="empty">This journey has no messages.</p>;
  }
  const signalsAt = new Map<number, SignalOut[]>();
  for (const s of journey.signals ?? []) {
    if (s.target_index == null) continue;
    signalsAt.set(s.target_index, [...(signalsAt.get(s.target_index) ?? []), s]);
  }
  const stepEndingAt = new Map<number, (typeof journey.steps)[number]>();
  for (const s of journey.steps) {
    if (s.message_end) stepEndingAt.set(s.message_end - 1, s);
  }

  const [first, ...rest] = messages;
  const system = first.role === "system" ? first : null;
  const body = system ? rest : messages;

  return (
    <div className="conversation">
      {system ? (
        <details className="system-prompt">
          <summary>
            <span className="role role-system">System prompt</span>
            <span className="muted small">{system.content?.slice(0, 120)}</span>
          </summary>
          <div className="msg-content">{system.content}</div>
        </details>
      ) : null}
      {body.map((m) => {
        const step = stepEndingAt.get(m.index);
        return (
          <div key={m.index}>
            <Message m={m} signals={signalsAt.get(m.index) ?? []} />
            {step ? (
              <div className={`step-divider step-${step.trainable_status}`}>
                <span>
                  End of turn {step.index + 1} ·{" "}
                  {step.trainable_status === "trainable"
                    ? "one SFT example"
                    : step.trainable_status === "superseded"
                      ? "rejected side of a DPO pair"
                      : `not trained on (${reasonLabel(step.trainable_reason)})`}
                </span>
              </div>
            ) : null}
          </div>
        );
      })}
    </div>
  );
}
