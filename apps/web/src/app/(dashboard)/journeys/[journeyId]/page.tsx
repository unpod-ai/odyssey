import Link from "next/link";
import { notFound } from "next/navigation";
import type { JourneyDetailOut, JourneyEventsOut, JourneyPreviewOut } from "@odyssey/sdk";
import { OdysseyAPINotFoundError } from "@/lib/api";
import { sessionClient } from "@/lib/session";
import { Badge } from "@/components/Badge";
import { StatCard } from "@/components/Card";
import { Conversation } from "@/components/journeys/Conversation";
import { JourneyTabs, type TabKey } from "@/components/journeys/JourneyTabs";
import { formatCompact, formatMs, formatNumber, formatPercent } from "@/lib/format";
import { REASONS, reasonDetail, reasonLabel, statusTone } from "@/lib/trainability";

const TABS: TabKey[] = ["conversation", "trainability", "preview", "voice", "raw"];
const FORMATS = ["sft", "dpo", "trajectory"] as const;

async function load(journeyId: string): Promise<JourneyDetailOut> {
  try {
    return await (await sessionClient()).journeys.get(encodeURIComponent(journeyId));
  } catch (err) {
    if (err instanceof OdysseyAPINotFoundError) notFound();
    throw err;
  }
}

function Trainability({ j }: { j: JourneyDetailOut }) {
  const t = j.trainability;
  if (!t) return null;
  const reasons = Object.entries(t.step_reasons ?? {}).sort((a, b) => b[1] - a[1]);
  return (
    <div className="stack">
      <div className={`callout ${t.exportable ? "callout-success" : "callout-danger"}`}>
        <strong>{t.exportable ? "Exportable." : "Not exportable."}</strong>{" "}
        {t.exportable
          ? `This journey adds ${t.sft_examples} SFT example${t.sft_examples === 1 ? "" : "s"} and ${t.dpo_pairs} DPO pair${t.dpo_pairs === 1 ? "" : "s"} to an export.`
          : `${t.blocked_reason}. An incomplete journey has a known hole in it, so none of its turns are exported, trainable or not.`}
      </div>
      {j.missing_seqs?.length || (j.writers?.length ?? 0) > 1 || j.duplicates_dropped || j.rejected_after_terminal ? (
        <dl className="kv">
          {j.missing_seqs?.length ? (
            <>
              <dt>Missing seq</dt>
              <dd className="mono">{j.missing_seqs.join(", ")}</dd>
            </>
          ) : null}
          {(j.writers?.length ?? 0) > 1 ? (
            <>
              <dt>Writers</dt>
              <dd className="mono">{(j.writers ?? []).join(", ")}</dd>
            </>
          ) : null}
          {j.duplicates_dropped ? (
            <>
              <dt>Duplicates dropped</dt>
              <dd>{j.duplicates_dropped}</dd>
            </>
          ) : null}
          {j.rejected_after_terminal ? (
            <>
              <dt>Events after the end</dt>
              <dd>{j.rejected_after_terminal}</dd>
            </>
          ) : null}
        </dl>
      ) : null}
      <div className="card table-card">
        <div className="table-card-header">
          <span>Turns</span>
          <span className="table-card-count">{j.steps.length}</span>
        </div>
        <div className="table-scroll">
          <table className="journey-table">
            <thead>
              <tr>
                <th>#</th>
                <th>Status</th>
                <th>Why</th>
                <th className="num">Messages</th>
                <th>Served by</th>
                <th className="num">Latency</th>
                <th className="num">TTFT</th>
              </tr>
            </thead>
            <tbody>
              {j.steps.map((s) => (
                <tr key={s.index}>
                  <td>
                    <a href={`#m${(s.message_end ?? 1) - 1}`} className="link-subtle">
                      {s.index + 1}
                    </a>
                  </td>
                  <td>
                    <Badge variant={statusTone(s.trainable_status)}>{s.trainable_status.replace("_", " ")}</Badge>
                  </td>
                  <td title={reasonDetail(s.trainable_reason)}>{reasonLabel(s.trainable_reason)}</td>
                  <td className="num">
                    #{s.message_start}–#{(s.message_end ?? 1) - 1}
                  </td>
                  <td>{s.provider ?? "—"}</td>
                  <td className="num">{formatMs(s.latency_ms)}</td>
                  <td className="num">{formatMs(s.ttft_ms)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
      <section className="card card-padded">
        <h2 className="section-title">Why turns ended up where they did</h2>
        <ul className="reason-list">
          {reasons.map(([code, n]) => (
            <li key={code}>
              <span>
                <strong>{reasonLabel(code)}</strong>
                <span className="muted small"> — {REASONS[code]?.detail ?? code}</span>
              </span>
              <Badge variant={REASONS[code]?.tone ?? "neutral"}>{n}</Badge>
            </li>
          ))}
        </ul>
      </section>
    </div>
  );
}

function Preview({ base, preview, format }: { base: string; preview: JourneyPreviewOut; format: string }) {
  return (
    <div className="stack">
      <div className="segmented">
        {FORMATS.map((f) => (
          <Link
            key={f}
            href={`${base}?tab=preview&format=${f}`}
            className={`segmented-item${format === f ? " active" : ""}`}
          >
            {f.toUpperCase()}
          </Link>
        ))}
      </div>
      <p className="muted">
        {preview.rows.length
          ? `${preview.rows.length} row${preview.rows.length === 1 ? "" : "s"} — exactly what a ${format.toUpperCase()} export writes for this journey (the same exporter as the Export menu).`
          : preview.exportable
            ? `This journey adds no ${format.toUpperCase()} rows.${format === "dpo" ? " A pair needs a regenerated or edited turn followed by a winning one." : ""}`
            : `Nothing: ${preview.blocked_reason}.`}
      </p>
      {preview.rows.map((row, i) => (
        <pre key={i} className="code code-block">
          {JSON.stringify(row, null, 2)}
        </pre>
      ))}
    </div>
  );
}

function Raw({ events }: { events: JourneyEventsOut }) {
  return (
    <div className="stack">
      <details className="card card-padded">
        <summary className="section-title">Header</summary>
        <pre className="code">{JSON.stringify(events.header, null, 2)}</pre>
      </details>
      <div className="card table-card">
        <div className="table-scroll">
          <table className="journey-table events-table">
            <thead>
              <tr>
                <th className="num">seq</th>
                <th>kind</th>
                <th>time</th>
                <th>model</th>
                <th>payload</th>
              </tr>
            </thead>
            <tbody>
              {events.events.map((e) => (
                <tr key={e.event_id}>
                  <td className="num mono">{e.seq}</td>
                  <td>
                    <span className={`chip chip-kind-${e.kind}`}>{e.kind}</span>
                  </td>
                  <td className="mono small">{e.ts?.slice(11, 23)}</td>
                  <td className="small">{e.model_id ?? ""}</td>
                  <td>
                    <details>
                      <summary className="mono small payload-summary">
                        {JSON.stringify(e.payload).slice(0, 110)}
                      </summary>
                      <pre className="code">{JSON.stringify({ ...e.payload, metadata: e.metadata ?? undefined }, null, 2)}</pre>
                    </details>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}

function Voice({ j }: { j: JourneyDetailOut }) {
  const events = j.voice_events ?? [];
  if (!events.length) return <p className="empty">No voice events in this journey.</p>;
  return (
    <div className="card table-card">
      <div className="table-scroll">
        <table className="journey-table">
          <thead>
            <tr>
              <th>#</th>
              <th>Event</th>
              <th>Text</th>
              <th className="num">Confidence</th>
              <th className="num">Latency</th>
            </tr>
          </thead>
          <tbody>
            {events.map((v, i) => (
              <tr key={i}>
                <td>{i + 1}</td>
                <td>
                  <span className={`chip chip-voice-${v.voice_kind}`}>{v.voice_kind.replace("_", " ")}</span>
                </td>
                <td>{v.text ?? <span className="muted">—</span>}</td>
                <td className="num">{v.confidence != null ? formatPercent(v.confidence) : "—"}</td>
                <td className="num">{formatMs(v.latency_ms)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}

export default async function JourneyDetailPage({
  params,
  searchParams,
}: PageProps<"/journeys/[journeyId]">) {
  const { journeyId } = await params;
  const sp = await searchParams;
  const tab = (TABS.find((t) => t === sp.tab) ?? "conversation") as TabKey;
  const format = FORMATS.find((f) => f === sp.format) ?? "sft";
  const j = await load(journeyId);
  const base = `/journeys/${encodeURIComponent(j.journey_id)}`;
  const client = await sessionClient();
  const [events, preview] = await Promise.all([
    tab === "raw" ? client.journeys.events(encodeURIComponent(j.journey_id)) : null,
    tab === "preview" ? client.journeys.preview(encodeURIComponent(j.journey_id), { format }) : null,
  ]);

  const t = j.trainability;
  const tokens = j.tokens;
  const steps = j.steps.length;
  const tokensPartial = !!tokens && (tokens.metered_turns ?? 0) < (tokens.assistant_turns ?? 0);

  return (
    <div>
      <div className="crumbs">
        <Link href="/journeys" className="link-subtle">
          Journeys
        </Link>
        <span>/</span>
        <span className="mono">{j.journey_id}</span>
      </div>
      <header className="detail-header">
        <h1 className="mono detail-title">{j.journey_id}</h1>
        <div className="badge-list">
          {j.complete ? (
            <Badge variant="success">complete</Badge>
          ) : (
            <Badge variant="danger" title={j.incomplete_reason ?? undefined}>
              incomplete
            </Badge>
          )}
          {t?.exportable && t.sft_examples ? <Badge variant="accent">exportable</Badge> : null}
          {j.product_slug ? <span className="chip">{j.product_slug}</span> : null}
          {j.provenance?.framework ? <span className="chip">{j.provenance.framework}</span> : null}
          {j.data_source ? <span className="chip">{j.data_source}</span> : null}
          {j.voice_events?.length ? <span className="chip chip-accent">voice</span> : null}
          <span className="muted small">{j.started_at?.replace("T", " ").slice(0, 19) ?? j.date}</span>
        </div>
        {j.incomplete_reason ? <p className="detail-warn">Not exported: {j.incomplete_reason}</p> : null}
        {j.provenance?.parent_journey_id ? (
          <p className="muted">
            Provider calls from{" "}
            <Link href={`/journeys/${encodeURIComponent(j.provenance.parent_journey_id)}`} className="mono link-subtle">
              {j.provenance.parent_journey_id}
            </Link>
          </p>
        ) : null}
      </header>

      <div className="stat-grid stat-grid-compact">
        <StatCard label="Messages" value={formatNumber(j.messages?.length ?? 0)} sub={`${steps} turns`} />
        <StatCard
          label="Trainable turns"
          value={`${t?.trainable_steps ?? 0} / ${steps}`}
          sub={t?.superseded_steps ? `${t.superseded_steps} superseded` : undefined}
        />
        <StatCard label="DPO pairs" value={t?.dpo_pairs ?? 0} sub={`${j.signals?.length ?? 0} signals`} />
        <StatCard
          label="Tokens"
          value={
            tokens && tokens.metered_turns
              ? `${tokensPartial ? "≥ " : ""}${formatCompact((tokens.input_tokens ?? 0) + (tokens.output_tokens ?? 0))}`
              : "—"
          }
          sub={
            tokens && !tokens.metered_turns
              ? "No turn reported usage"
              : tokens
              ? `${formatCompact(tokens.trainable_output_tokens)} trainable out${tokensPartial ? ` · ${tokens.metered_turns}/${tokens.assistant_turns} turns metered` : ""}`
              : undefined
          }
        />
        <StatCard
          label="Avg latency"
          value={formatMs(j.provenance?.avg_latency_ms)}
          sub={j.provenance?.avg_ttft_ms != null ? `TTFT ${formatMs(j.provenance.avg_ttft_ms)}` : j.provenance?.providers?.join(", ")}
        />
        <StatCard
          label="Reward"
          value={j.reward?.aggregated_value != null ? j.reward.aggregated_value.toFixed(2) : "—"}
          sub={j.reward?.components?.map((c) => `${c.name} ${c.value}`).join(" · ")}
        />
      </div>

      <JourneyTabs
        base={base}
        active={tab}
        tabs={[
          { key: "conversation", label: "Conversation", count: j.messages?.length },
          { key: "trainability", label: "Trainability" },
          { key: "preview", label: "Training preview" },
          ...(j.voice_events?.length ? [{ key: "voice" as TabKey, label: "Voice", count: j.voice_events.length }] : []),
          { key: "raw", label: "Raw events" },
        ]}
      />
      <div className="tab-body">
        {tab === "conversation" ? <Conversation journey={j} /> : null}
        {tab === "trainability" ? <Trainability j={j} /> : null}
        {tab === "preview" && preview ? <Preview base={base} preview={preview} format={format} /> : null}
        {tab === "voice" ? <Voice j={j} /> : null}
        {tab === "raw" && events ? <Raw events={events} /> : null}
      </div>
    </div>
  );
}
