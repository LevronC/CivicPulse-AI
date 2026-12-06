"use client";

import type { EventSummary } from "../../../lib/types";

/** Compatibility API: the dashboard now refreshes through useEvents every 60s. */
export function useEventStream(): { updates: EventSummary[]; connected: boolean } {
  return { updates: [], connected: false };
}
