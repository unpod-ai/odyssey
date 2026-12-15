import Link from "next/link";
import type { FacetsOut, JourneySummaryOut } from "@odyssey/sdk";
import { PageHeader } from "@/components/PageHeader";
import { Badge } from "@/components/Badge";
import { Pagination } from "@/components/Pagination";
import { JourneyFilterBar } from "@/components/journeys/JourneyFilterBar";
import { ExportMenu } from "@/components/journeys/ExportMenu";
import { TrainableBar } from "@/components/journeys/TrainableBar";
import { sessionClient } from "@/lib/session";
import { formatCompact, formatMs } from "@/lib/format";
import {
  activeLens,
  LENSES,
  lensHref,
  listHref,
  parseFilters,
  parseSort,
  type SortKey,
  toApiOptions,
} from "@/lib/journeyQuery";

const PAGE_SIZE = 50;

type Col = { label: string; sort?: SortKey; className?: string };

const COLUMNS: Col[] = [
  { label: "Journey", sort: "date" },
  { label: "Status" },
  { label: "Turns", sort: "messages", className: "num" },
  { label: "Trainable", sort: "trainable" },
  { label: "Signals", sort: "signals", className: "num" },
  { label: "Tokens", sort: "tokens", className: "num" },
  { label: "Served by" },
  { label: "Latency", sort: "latency", className: "num" },
];

function StatusCell({ j }: { j: JourneySummaryOut }) {
  if (j.complete) {
    return <Badge variant="success">complete</Badge>;
  }
  return (
    <Badge variant="danger" title={j.incomplete_reason ?? undefined}>
      incomplete
    </Badge>
  );
}

export default async function JourneysPage({ searchParams }: PageProps<"/journeys">) {
  const sp = await searchParams;
  const filters = parseFilters(sp);
  const sort = parseSort(sp);
  const cursor = typeof sp.cursor === "string" ? sp.cursor : undefined;
  const lens = activeLens(filters);

  let journeys: JourneySummaryOut[] = [];
  let total = 0;
  let hasMore = false;
  let nextCursor: string | null | undefined = null;
  let facets: FacetsOut | null = null;
  let error: string | null = null;
  try {
    const client = await sessionClient();
    const [page, f] = await Promise.all([
      client.journeys.list({
        ...(toApiOptions(filters) as Parameters<typeof client.journeys.list>[0]),
        sort: sort.sort,
        order: sort.order,
        cursor,
        limit: PAGE_SIZE,
      }),
      client.journeys.facets(),
    ]);
    journeys = page.items;
    total = page.total;
    hasMore = page.has_more;
    nextCursor = page.next_cursor;
    facets = f;
  } catch (err) {
    error = (err as Error).message;
  }

  // One product in view (a filter, or a product-scoped key): the chip
  // would repeat the same name on every row.
  const showProduct = !filters.product && (facets?.product?.length ?? 0) > 1;

  const sortHref = (key: SortKey) =>
    listHref(filters, {
      sort: key,
      order: sort.sort === key && sort.order === "desc" ? "asc" : "desc",
    });

  return (
    <div>
      <PageHeader
        title="Journeys"
        description="Every captured conversation. Filter to the slice you want, open one to read it, export the rest."
      />
      <div className="toolbar">
        <nav className="lens-tabs" aria-label="Views">
          {LENSES.map((l) => (
            <Link
              key={l.key}
              href={lensHref(filters, sort, l.key)}
              className={`lens-tab${lens === l.key ? " active" : ""}`}
              title={l.hint}
              aria-current={lens === l.key ? "page" : undefined}
            >
              {l.label}
            </Link>
          ))}
        </nav>
        <ExportMenu filters={filters} sort={sort} total={total} />
      </div>
      <JourneyFilterBar filters={filters} sort={sort} facets={facets} />

      {error ? <p className="error">Failed to load journeys: {error}</p> : null}
      {!error && journeys.length === 0 ? (
        <div className="card empty-state">
          <p className="empty-state-title">No journeys match this view</p>
          <p className="muted">
            {Object.keys(filters).length ? (
              <Link href="/journeys" className="link-subtle">
                Clear the filters
              </Link>
            ) : (
              "Instrument an app with odyssey.init() and run a conversation."
            )}
          </p>
        </div>
      ) : null}
      {journeys.length ? (
        <div className="card table-card">
          <div className="table-scroll">
            <table className="journey-table">
              <thead>
                <tr>
                  {COLUMNS.map((c) => (
                    <th key={c.label} className={c.className}>
                      {c.sort ? (
                        <Link
                          href={sortHref(c.sort)}
                          className={`th-link${sort.sort === c.sort ? " active" : ""}`}
                        >
                          {c.label}
                          {sort.sort === c.sort ? (sort.order === "desc" ? " ↓" : " ↑") : ""}
                        </Link>
                      ) : (
                        c.label
                      )}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {journeys.map((j) => {
                  const href = `/journeys/${encodeURIComponent(j.journey_id)}`;
                  const tokens = (j.input_tokens ?? 0) + (j.output_tokens ?? 0);
                  return (
                    <tr key={j.journey_id}>
                      <td>
                        <Link href={href} className="journey-id mono">
                          {j.journey_id}
                        </Link>
                        <div className="cell-sub">
                          {j.date}
                          {j.product_slug && showProduct ? <span className="chip">{j.product_slug}</span> : null}
                          {j.has_voice ? <span className="chip chip-accent">voice</span> : null}
                          {j.data_source && j.data_source !== "production" ? (
                            <span className="chip">{j.data_source}</span>
                          ) : null}
                        </div>
                      </td>
                      <td>
                        <StatusCell j={j} />
                      </td>
                      <td className="num">{j.num_messages ?? "—"}</td>
                      <td>
                        <TrainableBar
                          trainable={j.trainable_steps ?? 0}
                          superseded={j.superseded_steps ?? 0}
                          excluded={j.not_trainable_steps ?? 0}
                        />
                      </td>
                      <td className="num">
                        {j.num_signals ?? 0}
                        {j.dpo_pairs ? <div className="cell-sub">{j.dpo_pairs} DPO</div> : null}
                      </td>
                      <td className="num">{tokens ? formatCompact(tokens) : <span className="muted">—</span>}</td>
                      <td className="served">
                        <div>{j.provenance?.providers?.join(", ") || "—"}</div>
                        <div className="cell-sub" title={[j.provenance?.framework, ...(j.models ?? [])].filter(Boolean).join(" · ")}>
                          {[j.provenance?.framework, ...(j.models ?? [])].filter(Boolean).join(" · ")}
                        </div>
                      </td>
                      <td className="num">{formatMs(j.provenance?.avg_latency_ms)}</td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        </div>
      ) : null}
      <Pagination total={total} shown={journeys.length} hasMore={hasMore} nextCursor={nextCursor} />
    </div>
  );
}
