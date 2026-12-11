import type { PipelineEvent } from "./api";

export const MAX_EVENTS = 500;
export type EventsAction = { type: "add"; event: PipelineEvent } | { type: "reset" };

export function eventsReducer(_state: PipelineEvent[], _action: EventsAction): PipelineEvent[] {
  throw new Error("not implemented");
}
