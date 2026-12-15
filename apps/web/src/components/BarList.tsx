/** A ranked list of labelled bars — a breakdown that reads at a glance
 * without a chart library. Values share one scale. */
export function BarList({
  items,
  format = (n) => n.toLocaleString("en-US"),
  tone = "accent",
}: {
  items: { key: string; label: React.ReactNode; value: number; sub?: React.ReactNode; href?: string }[];
  format?: (n: number) => string;
  tone?: "accent" | "success" | "danger" | "warning" | "neutral";
}) {
  if (!items.length) return <p className="empty-inline">No data.</p>;
  const max = Math.max(1, ...items.map((i) => i.value));
  return (
    <ul className="barlist">
      {items.map((i) => {
        const label = i.href ? (
          <a href={i.href} className="link-subtle">
            {i.label}
          </a>
        ) : (
          i.label
        );
        return (
          <li key={i.key} className="barlist-row">
            <div className="barlist-label">
              {label}
              {i.sub ? <span className="barlist-sub">{i.sub}</span> : null}
            </div>
            <div className="barlist-track">
              <div className={`barlist-bar barlist-${tone}`} style={{ width: `${(i.value / max) * 100}%` }} />
            </div>
            <div className="barlist-value">{format(i.value)}</div>
          </li>
        );
      })}
    </ul>
  );
}
