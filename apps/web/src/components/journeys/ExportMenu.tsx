import { DownloadIcon } from "@/components/icons";
import { EXPORT_FORMATS, exportHref, type Filters, type SortKey } from "@/lib/journeyQuery";

/** Download the filtered list in any format. A `<details>` menu, so it
 * works without client JavaScript; links go through `/api/export`, which
 * adds the signed-in key server-side. */
export function ExportMenu({
  filters,
  sort,
  total,
}: {
  filters: Filters;
  sort: { sort: SortKey; order: "asc" | "desc" };
  total: number;
}) {
  return (
    <details className="menu">
      <summary className="btn">
        <DownloadIcon className="btn-icon" />
        Export {total ? `${total.toLocaleString("en-US")} journeys` : ""}
      </summary>
      <div className="menu-panel" role="menu">
        <div className="menu-caption">Exactly the journeys this view lists</div>
        {EXPORT_FORMATS.map((f) => (
          <a key={f.key} className="menu-item" role="menuitem" href={exportHref(filters, sort, f.key)} download>
            <span className="menu-item-title">{f.label}</span>
            <span className="menu-item-hint">{f.hint}</span>
          </a>
        ))}
      </div>
    </details>
  );
}
