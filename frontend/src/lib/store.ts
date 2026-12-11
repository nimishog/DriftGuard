import type { PipelineEvent } from "./api";

export const MAX_EVENTS = 500;
export type EventsAction = { type: "add"; event: PipelineEvent } | { type: "reset" };

/** Append-only event log capped at the newest MAX_EVENTS entries, de-duplicated by stream id. */
export function eventsReducer(state: PipelineEvent[], action: EventsAction): PipelineEvent[] {
  if (action.type === "reset") return [];
  const ev = action.event;
  if (ev.id && state.some((e) => e.id === ev.id)) return state;
  const next = [...state, ev];
  return next.length > MAX_EVENTS ? next.slice(next.length - MAX_EVENTS) : next;
}
