import Link from "next/link";
import type { FacetsOut, TokenReportOut, TrainabilityReportOut } from "@odyssey/sdk";
import { PageHeader } from "@/components/PageHeader";
import { StatCard } from "@/components/Card";
import { BarList } from "@/components/BarList";
import { DailyBars } from "@/components/DailyBars";
import { sessionClient } from "@/lib/session";
import { formatCompact, formatNumber, formatPercent } from "@/lib/format";
import { parseFilters, toApiOptions, toQuery } from "@/lib/journeyQuery";
import { INCOMPLETE, REASONS } from "@/lib/trainability";

export default async function ReportsPage({ searchParams }: PageProps<"/reports">) {
  const sp = await searchParams;
  const filters = parseFilters(sp);
  const opts = toApiOptions(filters);
  let tr: TrainabilityReportOut | null = null;
  let tk: TokenReportOut | null = null;
  let facets: FacetsOut | null = null;
  let error: string | null = null;
  try {
    const client = await sessionClient();
    [tr, tk, facets] = await Promise.all([
      client.reports.trainability(opts as Parameters<typeof client.reports.trainability>[0]),
      client.reports.tokens(opts as Parameters<typeof client.reports.tokens>[0]),
      client.journeys.facets(),
    ]);
  } catch (err) {
    error = (err as Error).message;
  }

  const product = filters.product ?? "";
  const productHref = (p: string) => `/reports${toQuery({ ...filters, product: p || undefined })}`;
  const journeysHref = (extra: Record<string, string>) => `/journeys${toQuery({ ...filters, ...extra })}`;

  return (
    <div>
      <PageHeader
        title="Reports"
        description="Where captured turns go on the way to a training file, and what the corpus costs in tokens."
      />
      {facets?.product && facets.product.length > 1 ? (
        <nav className="lens-tabs report-scope" aria-label="Product">
          <Link href={productHref("")} className={`lens-tab${product === "" ? " active" : ""}`}>
            All products
          </Link>
          {facets.product.map((p) => (
            <Link key={p.key} href={productHref(p.key)} className={`lens-tab${product === p.key ? " active" : ""}`}>
              {p.key}
            </Link>
          ))}
        </nav>
      ) : null}
      {error ? <p className="error">Failed to load reports: {error}</p> : null}

      {tr ? (
        <section id="trainability" className="report-section">
          <h2 className="report-title">Trainability yield</h2>
          <p className="report-lede">
            Of {formatNumber(tr.steps)} captured turns, {formatNumber(tr.exportable_steps)} (
            {formatPercent(tr.steps ? tr.exportable_steps / tr.steps : null, 1)}) would be written to an SFT
            file today, plus {formatNumber(tr.dpo_pairs)} DPO pairs.
          </p>
          <div className="stat-grid stat-grid-compact">
            <StatCard label="Journeys" value={formatNumber(tr.journeys)} sub={`${formatNumber(tr.complete_journeys)} complete`} />
            <StatCard
              label="Complete"
              value={formatPercent(tr.journeys ? tr.complete_journeys / tr.journeys : null, 1)}
              sub="only complete journeys export"
            />
            <StatCard
              label="Trainable turns"
              value={formatNumber(tr.trainable_steps)}
              sub={formatPercent(tr.steps ? tr.trainable_steps / tr.steps : null, 1) + " of captured"}
            />
            <StatCard label="Exportable" value={formatNumber(tr.exportable_steps)} sub="SFT examples" />
            <StatCard label="Superseded" value={formatNumber(tr.superseded_steps)} sub="DPO rejected side" />
            <StatCard label="DPO pairs" value={formatNumber(tr.dpo_pairs)} sub="in complete journeys" />
          </div>
          <div className="two-col">
            <section className="card card-padded">
              <h3 className="section-title">Why turns were labelled the way they were</h3>
              <BarList
                items={tr.step_reasons.map((r) => ({
                  key: r.key,
                  label: REASONS[r.key]?.label ?? r.key,
                  sub: REASONS[r.key]?.detail,
                  value: r.count,
                }))}
              />
            </section>
            <section className="card card-padded">
              <h3 className="section-title">Why journeys were not exported</h3>
              <BarList
                tone="danger"
                items={tr.incomplete.map((r) => ({
                  key: r.key,
                  label: INCOMPLETE[r.key] ?? r.key,
                  value: r.count,
                  href: journeysHref({ complete: "false" }),
                }))}
              />
            </section>
          </div>
          <section className="card card-padded">
            <h3 className="section-title">Turns per day</h3>
            <DailyBars
              series={[
                { label: "Exportable", color: "var(--series-3)" },
                { label: "Trainable, journey incomplete", color: "var(--series-4)" },
                { label: "Not trainable", color: "var(--series-2)" },
              ]}
              days={tr.by_date.map((d) => ({
                date: d.date,
                values: [d.exportable_steps, d.trainable_steps - d.exportable_steps, d.steps - d.trainable_steps],
              }))}
            />
          </section>
          <div className="two-col">
            {[
              { title: "Yield by framework", rows: tr.by_framework, key: "framework" },
              { title: "Yield by product", rows: tr.by_product, key: "product" },
            ].map((g) => (
              <section key={g.title} className="card card-padded">
                <h3 className="section-title">{g.title}</h3>
                <BarList
                  tone="success"
                  format={(n) => formatPercent(n / 1000, 1)}
                  items={g.rows.map((r) => ({
                    key: r.key,
                    label: r.key,
                    sub: `${formatNumber(r.exportable_steps)} exportable of ${formatNumber(r.steps)} turns · ${r.journeys} journeys`,
                    value: Math.round((r.yield_rate ?? 0) * 1000),
                    href: r.key !== "unknown" ? journeysHref({ [g.key]: r.key }) : undefined,
                  }))}
                />
              </section>
            ))}
          </div>
        </section>
      ) : null}

      {tk ? (
        <section id="tokens" className="report-section">
          <h2 className="report-title">Tokens</h2>
          <p className="report-lede">
            {tk.state === "partial" ? (
              <>
                <strong>Lower bounds:</strong> {formatNumber(tk.metered_turns)} of {formatNumber(tk.assistant_turns)}{" "}
                agent turns reported usage; the rest are not counted.{" "}
              </>
            ) : null}
            {tk.state === "no_data" ? "No turn has reported token usage yet." : null}
            Trainable output tokens are what a fine-tune learns to write; captured tokens are what the traffic cost.
          </p>
          <div className="stat-grid stat-grid-compact">
            <StatCard label="Input" value={formatCompact(tk.input_tokens)} sub={`${formatCompact(tk.cache_read_tokens)} from cache`} />
            <StatCard label="Output" value={formatCompact(tk.output_tokens)} sub={tk.reasoning_tokens ? `${formatCompact(tk.reasoning_tokens)} reasoning` : undefined} />
            <StatCard
              label="Trainable output"
              value={formatCompact(tk.trainable_output_tokens)}
              sub={formatPercent(tk.output_tokens ? tk.trainable_output_tokens / tk.output_tokens : null, 1) + " of output"}
            />
            <StatCard label="Exportable output" value={formatCompact(tk.exportable_output_tokens)} sub="in complete journeys" />
            <StatCard
              label="Metered turns"
              value={`${formatNumber(tk.metered_turns)} / ${formatNumber(tk.assistant_turns)}`}
              sub={formatPercent(tk.assistant_turns ? tk.metered_turns / tk.assistant_turns : null, 1)}
            />
          </div>
          <section className="card card-padded">
            <h3 className="section-title">Tokens per day</h3>
            <DailyBars
              series={[
                { label: "Input", color: "var(--series-1)" },
                { label: "Output", color: "var(--series-5)" },
              ]}
              days={tk.by_date.map((d) => ({ date: d.date, values: [d.input_tokens, d.output_tokens] }))}
            />
          </section>
          <div className="two-col">
            <section className="card card-padded">
              <h3 className="section-title">By model</h3>
              <BarList
                format={formatCompact}
                items={tk.by_model.map((m) => ({
                  key: m.key,
                  label: m.key,
                  sub: `${formatCompact(m.input_tokens)} in · ${formatCompact(m.output_tokens)} out · ${formatNumber(m.turns)} turns`,
                  value: m.input_tokens + m.output_tokens,
                  href: m.key !== "unknown" ? journeysHref({ model: m.key }) : undefined,
                }))}
              />
            </section>
            <section className="card card-padded">
              <h3 className="section-title">By product</h3>
              <BarList
                format={formatCompact}
                items={tk.by_product.map((m) => ({
                  key: m.key,
                  label: m.key,
                  sub: `${formatCompact(m.input_tokens)} in · ${formatCompact(m.output_tokens)} out`,
                  value: m.input_tokens + m.output_tokens,
                }))}
              />
            </section>
          </div>
        </section>
      ) : null}
    </div>
  );
}
