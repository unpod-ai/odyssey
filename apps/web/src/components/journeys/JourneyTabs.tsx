import Link from "next/link";

export type TabKey = "conversation" | "trainability" | "preview" | "voice" | "raw";

/** Tabs as links (`?tab=`), so each view is its own server render and a
 * shareable URL, with no client state to lose. */
export function JourneyTabs({
  base,
  active,
  tabs,
}: {
  base: string;
  active: TabKey;
  tabs: { key: TabKey; label: string; count?: number }[];
}) {
  return (
    <nav className="tabs" aria-label="Journey views">
      {tabs.map((t) => (
        <Link
          key={t.key}
          href={t.key === "conversation" ? base : `${base}?tab=${t.key}`}
          className={`tab${active === t.key ? " active" : ""}`}
          aria-current={active === t.key ? "page" : undefined}
        >
          {t.label}
          {t.count != null ? <span className="tab-count">{t.count}</span> : null}
        </Link>
      ))}
    </nav>
  );
}
