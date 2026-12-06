"use client";

import { useCallback, useEffect, useState } from "react";
import { api, ApiError } from "../../../lib/api-client";
import type { EventFilters, EventSummary } from "../../../lib/types";

export function useEvents(filters: EventFilters = {}) {
  const [events, setEvents] = useState<EventSummary[]>([]);
  const [total, setTotal] = useState(0);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [revision, setRevision] = useState(0);
  const refetch = useCallback(() => setRevision((value) => value + 1), []);

  useEffect(() => {
    let active = true;
    let pending = false;
    setLoading(true);
    setError(null);
    const refresh = async () => {
      if (pending) return;
      pending = true;
      try {
        const data = await api.events.list(filters, { limit: 50 });
        if (active) {
          setEvents(data.items);
          setTotal(data.total);
          setError(null);
        }
      } catch (err) {
        if (active) setError(err instanceof ApiError ? `${err.code}: ${err.message}` : "Unable to refresh events. Retrying every 60s.");
      } finally {
        pending = false;
        if (active) setLoading(false);
      }
    };
    void refresh();
    const timer = setInterval(() => void refresh(), 60_000);
    return () => { active = false; clearInterval(timer); };
    // Depend on filter values, not the caller's object identity.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [filters.topic, filters.sentiment, filters.min_impact, revision]);

  return { events, total, loading, error, refetch };
}
