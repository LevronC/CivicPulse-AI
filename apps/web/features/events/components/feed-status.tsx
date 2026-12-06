import type { EventSummary } from "../../../lib/types";

export function FeedStatus({ events }: { events: EventSummary[] }) {
  const timestamps = events.map((event) => Date.parse(event.updated_at)).filter(Number.isFinite);
  const latest = timestamps.length ? new Date(Math.max(...timestamps)) : null;
  return (
    <p className="text-xs text-gray-500" role="status">
      Auto-refresh every 60s
      {latest && <> · Last updated <time dateTime={latest.toISOString()} title="Newest event in the loaded feed">{latest.toISOString().replace("T", " ").replace(/\.\d{3}Z$/, " UTC")}</time></>}
    </p>
  );
}

export function FeedEmptyState({ filtered = false }: { filtered?: boolean }) {
  return <p role="status">{filtered ? "No events match your filters or search." : "No events yet. The pipeline refreshes every 6 hours."}</p>;
}
