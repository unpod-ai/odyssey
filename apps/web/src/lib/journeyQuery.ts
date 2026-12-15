/**
 * The journey list's URL state: filters, lens, sort and paging, parsed from
 * search params and turned back into API query options and links. Kept in
 * the URL so every view is shareable and an export downloads exactly the
 * rows on screen.
 */

export type SearchParams = Record<string, string | string[] | undefined>;

export const FILTER_KEYS = [
  "product",
  "date_from",
  "date_to",
  "framework",
  "provider",
  "model",
  "data_source",
  "q",
  "complete",
  "has_signals",
  "trainable",
  "has_voice",
] as const;

export type FilterKey = (typeof FILTER_KEYS)[number];
export type Filters = Partial<Record<FilterKey, string>>;

const BOOL_KEYS = new Set<FilterKey>(["complete", "has_signals", "trainable", "has_voice"]);

export const SORTS = [
  { key: "date", label: "Date" },
  { key: "messages", label: "Messages" },
  { key: "tokens", label: "Tokens" },
  { key: "trainable", label: "Trainable turns" },
  { key: "signals", label: "Signals" },
  { key: "latency", label: "Latency" },
  { key: "reward", label: "Reward" },
] as const;

export type SortKey = (typeof SORTS)[number]["key"];

/** Saved views over the corpus, LangWatch-style: each is just a filter. */
export const LENSES: { key: string; label: string; filter: Filters; hint: string }[] = [
  { key: "all", label: "All", filter: {}, hint: "Every captured journey" },
  {
    key: "trainable",
    label: "Trainable",
    filter: { trainable: "true" },
    hint: "Complete journeys with at least one trainable turn",
  },
  {
    key: "signals",
    label: "Has signals",
    filter: { has_signals: "true" },
    hint: "A human thumbs, regeneration or edit — the source of DPO pairs",
  },
  {
    key: "incomplete",
    label: "Incomplete",
    filter: { complete: "false" },
    hint: "A gap, no terminal event or two writers: never exported",
  },
];

function first(v: string | string[] | undefined): string | undefined {
  const s = Array.isArray(v) ? v[0] : v;
  return s ? s : undefined;
}

export function parseFilters(sp: SearchParams): Filters {
  const out: Filters = {};
  for (const key of FILTER_KEYS) {
    const v = first(sp[key]);
    if (v === undefined) continue;
    if (BOOL_KEYS.has(key) && v !== "true" && v !== "false") continue;
    out[key] = v;
  }
  return out;
}

export function parseSort(sp: SearchParams): { sort: SortKey; order: "asc" | "desc" } {
  const s = first(sp.sort);
  const sort = (SORTS.find((x) => x.key === s)?.key ?? "date") as SortKey;
  const order = first(sp.order) === "asc" ? "asc" : "desc";
  return { sort, order };
}

/** Which lens the current filters amount to, if any. */
export function activeLens(filters: Filters): string {
  const keys = Object.keys(filters).filter((k) => BOOL_KEYS.has(k as FilterKey));
  for (const lens of LENSES) {
    const lensKeys = Object.keys(lens.filter);
    if (
      lensKeys.length === keys.length &&
      lensKeys.every((k) => filters[k as FilterKey] === lens.filter[k as FilterKey])
    ) {
      return lens.key;
    }
  }
  return "";
}

/** The filters as the SDK's typed options (booleans as booleans). */
export function toApiOptions(filters: Filters): Record<string, string | boolean> {
  const out: Record<string, string | boolean> = {};
  for (const [k, v] of Object.entries(filters)) {
    if (v === undefined) continue;
    out[k] = BOOL_KEYS.has(k as FilterKey) ? v === "true" : v;
  }
  return out;
}

export function toQuery(params: Record<string, string | undefined>): string {
  const qs = new URLSearchParams();
  for (const [k, v] of Object.entries(params)) {
    if (v !== undefined && v !== "") qs.set(k, v);
  }
  const s = qs.toString();
  return s ? `?${s}` : "";
}

/** A link to the list with ``patch`` applied; paging always resets. */
export function listHref(
  filters: Filters,
  sort: { sort: SortKey; order: "asc" | "desc" },
  patch: Record<string, string | undefined> = {},
): string {
  return (
    "/journeys" +
    toQuery({
      ...filters,
      sort: sort.sort === "date" ? undefined : sort.sort,
      order: sort.order === "desc" ? undefined : sort.order,
      ...patch,
    })
  );
}

/** The lens's filter replaces the boolean filters; the rest are kept. */
export function lensHref(
  filters: Filters,
  sort: { sort: SortKey; order: "asc" | "desc" },
  lensKey: string,
): string {
  const lens = LENSES.find((l) => l.key === lensKey) ?? LENSES[0];
  const kept: Filters = {};
  for (const [k, v] of Object.entries(filters)) {
    if (!BOOL_KEYS.has(k as FilterKey)) kept[k as FilterKey] = v;
  }
  return listHref({ ...kept, ...lens.filter }, sort);
}

export const EXPORT_FORMATS = [
  { key: "csv", label: "CSV summary", hint: "One row per journey" },
  { key: "sft", label: "SFT (JSONL)", hint: "One example per trainable turn" },
  { key: "dpo", label: "DPO pairs (JSONL)", hint: "prompt / chosen / rejected" },
  { key: "trajectory", label: "Trajectory (JSONL)", hint: "One journey per line, with diagnostics" },
  { key: "jsonl", label: "Raw events (JSONL)", hint: "Exactly what the collector stored" },
] as const;

export function exportHref(
  filters: Filters,
  sort: { sort: SortKey; order: "asc" | "desc" },
  format: string,
): string {
  return "/api/export" + toQuery({ ...filters, sort: sort.sort, order: sort.order, format });
}
