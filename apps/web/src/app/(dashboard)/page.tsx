import Link from "next/link";
import type { JourneySummaryOut, OverviewOut, TrainabilityReportOut } from "@odyssey/sdk";
import { PageHeader } from "@/components/PageHeader";
import { MetricTile } from "@/components/MetricTile";
import { Badge } from "@/components/Badge";
import { sessionClient } from "@/lib/session";
import { formatNumber, formatPercent } from "@/lib/format";
import { INCOMPLETE } from "@/lib/trainability";

// Where a tile leads: the journeys it counts.
const TILE_LINKS: Record<string, string> = {
  journeys: "/journeys",
  complete_rate: "/journeys?complete=false",
  exportable_steps: "/journeys?trainable=true",
  dpo_pairs: "/journeys?has_signals=true&sort=signals",
  signal_coverage: "/journeys?has_signals=true",
  captured_tokens: "/reports#tokens",
  trainable_tokens: "/reports#tokens",
  trainable_yield: "/reports#trainability",
};

function Funnel({ report }: { report: TrainabilityReportOut }) {
  const stages = [
    { label: "Turns captured", value: report.steps, hint: "Every step the collector recorded" },
    { label: "Trainable", value: report.trainable_steps, hint: "Labelled trainable by the fold" },
    {
      label: "Exportable",
      value: report.exportable_steps,
      hint: "Trainable and inside a complete journey",
    },
  ];
  const max = Math.max(1, ...stages.map((s) => s.value));
  return (
    <div className="funnel">
      {stages.map((s, i) => (
        <div key={s.label} className="funnel-row">
          <div className="funnel-label">
            <span>{s.label}</span>
            <span className="funnel-hint">{s.hint}</span>
          </div>
          <div className="funnel-track">
            <div className="funnel-bar" style={{ width: `${(s.value / max) * 100}%` }} />
          </div>
          <div className="funnel-value">
            {formatNumber(s.value)}
            {i > 0 && stages[i - 1].value ? (
              <span className="funnel-pct">{formatPercent(s.value / stages[i - 1].value)}</span>
            ) : null}
          </div>
        </div>
      ))}
    </div>
  );
}

export default async function OverviewPage() {
  let overview: OverviewOut | null = null;
  let report: TrainabilityReportOut | null = null;
  let attention: JourneySummaryOut[] = [];
  let error: string | null = null;
  try {
    const client = await sessionClient();
    [overview, report, attention] = await Promise.all([
      client.reports.overview(),
      client.reports.trainability(),
      client.journeys.list({ complete: false, limit: 6 }).then((p) => p.items),
    ]);
  } catch (err) {
    error = (err as Error).message;
  }

  return (
    <div>
      <PageHeader
        title="Overview"
        description="How much of what you capture is ready to train on — and what is holding the rest back."
      />
      {error ? <p className="error">Failed to load the overview: {error}</p> : null}
      {overview ? (
        <div className="metric-grid">
          {overview.metrics.map((m) => (
            <MetricTile key={m.key} metric={m} href={TILE_LINKS[m.key]} />
          ))}
        </div>
      ) : null}

      {report ? (
        <div className="two-col">
          <section className="card card-padded">
            <div className="section-title-row">
              <h2 className="section-title">From capture to training file</h2>
              <Link href="/reports" className="link-subtle">
                Full report →
              </Link>
            </div>
            <Funnel report={report} />
          </section>
          <section className="card card-padded">
            <div className="section-title-row">
              <h2 className="section-title">Needs attention</h2>
              <Link href="/journeys?complete=false" className="link-subtle">
                All incomplete →
              </Link>
            </div>
            {report.incomplete.length ? (
              <ul className="reason-list">
                {report.incomplete.map((r) => (
                  <li key={r.key}>
                    <span>{INCOMPLETE[r.key] ?? r.key}</span>
                    <Badge variant="danger">{r.count}</Badge>
                  </li>
                ))}
              </ul>
            ) : (
              <p className="empty-inline">Every journey is complete.</p>
            )}
            {attention.length ? (
              <ul className="mini-list">
                {attention.map((j) => (
                  <li key={j.journey_id}>
                    <Link href={`/journeys/${encodeURIComponent(j.journey_id)}`} className="mono">
                      {j.journey_id}
                    </Link>
                    <span className="mini-list-meta">{j.incomplete_reason}</span>
                  </li>
                ))}
              </ul>
            ) : null}
          </section>
        </div>
      ) : null}
    </div>
  );
}
