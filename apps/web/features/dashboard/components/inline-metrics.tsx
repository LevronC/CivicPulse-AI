import type { EventSummary } from "../../../lib/types";

export function InlineMetrics({
  events,
  total,
}: {
  events: EventSummary[];
  total: number;
  connected: boolean;
}) {
  const avgImpact =
    events.length > 0
      ? events.reduce((sum, e) => sum + e.impact_score, 0) / events.length
      : 0;

  const negativeCount = events.filter((e) => e.sentiment === "negative").length;
  const riskPct =
    events.length > 0 ? Math.round((negativeCount / events.length) * 100) : 0;

  const items = [
    { label: "Events", value: total.toLocaleString() },
    { label: "Avg impact", value: avgImpact > 0 ? avgImpact.toFixed(1) : "—" },
    { label: "Risk", value: events.length > 0 ? `${riskPct}%` : "—" },
  ];

  return (
    <div className="hidden items-center gap-2 md:flex">
      {items.map((item) => (
        <div
          key={item.label}
          className="flex items-center gap-2 rounded-full border border-border bg-white px-3 py-1.5"
        >
          <span className="text-[11px] text-ink-faint">{item.label}</span>
          <span className="num text-[11px] font-medium text-ink">{item.value}</span>
        </div>
      ))}
    </div>
  );
}
