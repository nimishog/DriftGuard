import type { PipelineEvent } from "./api";

export interface SSEOptions {
  baseDelay?: number;
  maxDelay?: number;
}

/** Subscribe to the pipeline SSE stream; reconnects with exponential backoff. */
export function useSSE(_url: string, _onEvent: (e: PipelineEvent) => void, _opts: SSEOptions = {}): { connected: boolean } {
  throw new Error("not implemented");
}
