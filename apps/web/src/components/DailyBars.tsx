/** Stacked daily columns: one bar per day, segments per series. Pure CSS,
 * server-rendered; each column carries its totals in a tooltip. */
export function DailyBars({
  days,
  series,
}: {
  days: { date: string; values: number[] }[];
  series: { label: string; color: string }[];
}) {
  if (!days.length) return <p className="empty-inline">No data.</p>;
  const max = Math.max(1, ...days.map((d) => d.values.reduce((a, b) => a + b, 0)));
  return (
    <div className="daily">
      <div className="daily-legend">
        {series.map((s) => (
          <span key={s.label} className="daily-legend-item">
            <span className="daily-swatch" style={{ background: s.color }} />
            {s.label}
          </span>
        ))}
      </div>
      <div className="daily-plot">
        {days.map((d) => {
          const total = d.values.reduce((a, b) => a + b, 0);
          return (
            <div
              key={d.date}
              className="daily-col"
              title={`${d.date}\n${series.map((s, i) => `${s.label}: ${d.values[i].toLocaleString("en-US")}`).join("\n")}`}
            >
              <div className="daily-stack" style={{ height: `${(total / max) * 100}%` }}>
                {d.values.map((v, i) =>
                  v ? (
                    <div
                      key={i}
                      className="daily-seg"
                      style={{ flexGrow: v, background: series[i].color }}
                    />
                  ) : null,
                )}
              </div>
              <div className="daily-label">{d.date.slice(5)}</div>
            </div>
          );
        })}
      </div>
    </div>
  );
}
