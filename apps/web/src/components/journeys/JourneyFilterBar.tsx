"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";
import type { FacetsOut } from "@odyssey/sdk";
import { type Filters, listHref, type SortKey } from "@/lib/journeyQuery";

type Facet = keyof Pick<FacetsOut, "product" | "framework" | "provider" | "model" | "data_source">;

const SELECTS: { key: Facet; label: string }[] = [
  { key: "product", label: "Product" },
  { key: "framework", label: "Framework" },
  { key: "provider", label: "Provider" },
  { key: "model", label: "Model" },
  { key: "data_source", label: "Origin" },
];

/** Search plus facet dropdowns. Every change is a navigation, so the URL is
 * the state: shareable, refresh-safe, and exactly what the export uses. */
export function JourneyFilterBar({
  filters,
  sort,
  facets,
}: {
  filters: Filters;
  sort: { sort: SortKey; order: "asc" | "desc" };
  facets: FacetsOut | null;
}) {
  const router = useRouter();
  const [q, setQ] = useState(filters.q ?? "");

  const go = (patch: Record<string, string | undefined>) =>
    router.push(listHref({ ...filters, ...patch } as Filters, sort));

  const active = Object.entries(filters).filter(([k]) => k !== "q");

  return (
    <div className="filter-panel">
      <form
        className="search-row"
        onSubmit={(e) => {
          e.preventDefault();
          go({ q: q.trim() || undefined });
        }}
      >
        <input
          className="input search-input"
          type="search"
          placeholder="Search journey id…"
          value={q}
          onChange={(e) => setQ(e.target.value)}
          aria-label="Search journey id"
        />
        <input
          className="input date-input"
          type="date"
          aria-label="From date"
          value={filters.date_from ?? ""}
          onChange={(e) => go({ date_from: e.target.value || undefined })}
        />
        <span className="range-sep">→</span>
        <input
          className="input date-input"
          type="date"
          aria-label="To date"
          value={filters.date_to ?? ""}
          onChange={(e) => go({ date_to: e.target.value || undefined })}
        />
      </form>
      <div className="facet-row">
        {SELECTS.map(({ key, label }) => {
          const options = facets?.[key] ?? [];
          if (options.length === 0) return null;
          return (
            <select
              key={key}
              className="filter-select"
              aria-label={label}
              value={filters[key] ?? ""}
              onChange={(e) => go({ [key]: e.target.value || undefined })}
            >
              <option value="">{`Any ${label.toLowerCase()}`}</option>
              {options.map((o) => (
                <option key={o.key} value={o.key}>
                  {`${o.key} (${o.count})`}
                </option>
              ))}
            </select>
          );
        })}
        <select
          className="filter-select"
          aria-label="Voice"
          value={filters.has_voice ?? ""}
          onChange={(e) => go({ has_voice: e.target.value || undefined })}
        >
          <option value="">Voice or text</option>
          <option value="true">Voice only</option>
          <option value="false">Text only</option>
        </select>
        {active.length || filters.q ? (
          <button type="button" className="btn btn-ghost" onClick={() => router.push("/journeys")}>
            Clear filters
          </button>
        ) : null}
      </div>
    </div>
  );
}
