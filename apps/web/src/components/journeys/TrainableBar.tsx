/** Trainable / superseded / excluded steps as one stacked bar. */
export function TrainableBar({
  trainable,
  superseded,
  excluded,
}: {
  trainable: number;
  superseded: number;
  excluded: number;
}) {
  const total = trainable + superseded + excluded;
  if (!total) return <span className="muted">—</span>;
  const pct = (n: number) => `${(n / total) * 100}%`;
  return (
    <span
      className="tbar"
      title={`${trainable} trainable · ${superseded} superseded · ${excluded} excluded`}
    >
      <span className="tbar-track">
        <span className="tbar-seg tbar-ok" style={{ width: pct(trainable) }} />
        <span className="tbar-seg tbar-sup" style={{ width: pct(superseded) }} />
        <span className="tbar-seg tbar-no" style={{ width: pct(excluded) }} />
      </span>
      <span className="tbar-label">
        {trainable}/{total}
      </span>
    </span>
  );
}
