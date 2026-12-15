import type { MetricValueOut } from "@odyssey/sdk";
import { formatMetric, formatNumber } from "@/lib/format";

/** One registry metric (see `odyssey_schemas.metrics`): its value in its own
 * unit, and an honest note when the value is partial or there is no data —
 * a ratio over nothing shows "—", never 0%. */
export function MetricTile({ metric, href }: { metric: MetricValueOut; href?: string }) {
  const note =
    metric.state === "no_data"
      ? "No data yet"
      : metric.state === "partial"
        ? metric.denominator
          ? `Lower bound: ${formatNumber(metric.numerator)} of ${formatNumber(metric.denominator)} turns reported usage`
          : "Lower bound"
        : metric.unit === "ratio" && metric.denominator
          ? `${formatNumber(metric.numerator)} of ${formatNumber(metric.denominator)}`
          : null;
  const body = (
    <>
      <div className="metric-label" title={metric.description}>
        {metric.label}
      </div>
      <div className="metric-value">
        {formatMetric(metric.unit, metric.value)}
        {metric.state === "partial" ? <span className="metric-flag">≥</span> : null}
      </div>
      <div className={`metric-note${metric.state !== "complete" ? " metric-note-warn" : ""}`}>
        {note ?? metric.description}
      </div>
    </>
  );
  return href ? (
    <a href={href} className="card metric-tile metric-tile-link">
      {body}
    </a>
  ) : (
    <div className="card metric-tile">{body}</div>
  );
}
