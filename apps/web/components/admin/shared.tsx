import type { Breakdown } from "@/lib/admin-types";

export const dateFormat = new Intl.DateTimeFormat("en", { month: "short", day: "numeric", timeZone: "UTC" });
export const dateTimeFormat = new Intl.DateTimeFormat("en", {
  month: "short", day: "numeric", hour: "numeric", minute: "2-digit", timeZone: "UTC",
});

export function label(value: string): string {
  return value.replaceAll("_", " ").replace(/\b\w/g, (letter) => letter.toUpperCase());
}

export function Pagination({ total, limit, offset, onPage, name }: {
  total: number;
  limit: number;
  offset: number;
  onPage: (offset: number) => void;
  name: string;
}) {
  if (total <= limit) return null;
  const page = Math.floor(offset / limit) + 1;
  const pages = Math.ceil(total / limit);
  return (
    <nav className="dash-pagination" aria-label={`${name} pages`}>
      <button type="button" onClick={() => onPage(Math.max(0, offset - limit))} disabled={offset === 0}>Previous</button>
      <span>Page {page} of {pages}</span>
      <button type="button" onClick={() => onPage(offset + limit)} disabled={offset + limit >= total}>Next</button>
    </nav>
  );
}

export function BreakdownList({ title, items }: { title: string; items: Breakdown[] }) {
  const maximum = Math.max(1, ...items.map((item) => item.jobs));
  return (
    <section className="breakdown-panel">
      <h3>{title}</h3>
      {items.length === 0 ? <p className="dash-empty">No activity in this period.</p> : (
        <ul>
          {items.map((item) => (
            <li key={item.label}>
              <div><strong>{label(item.label)}</strong><span>{item.jobs} jobs · {item.credits} credits</span></div>
              <div className="breakdown-track" aria-hidden="true"><span style={{ width: `${item.jobs / maximum * 100}%` }} /></div>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
