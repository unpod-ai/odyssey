export type BadgeVariant = "success" | "danger" | "neutral" | "warning" | "accent";

export function Badge({
  children,
  variant = "neutral",
  title,
}: {
  children: React.ReactNode;
  variant?: BadgeVariant;
  /** Shown on hover: the reason behind a status, for instance. */
  title?: string;
}) {
  return (
    <span className={`badge badge-${variant}`} title={title}>
      {children}
    </span>
  );
}
