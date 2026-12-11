import { useEffect, useRef, useState } from "react";
import type { PipelineEvent } from "./api";

export interface SSEOptions {
  baseDelay?: number;
  maxDelay?: number;
}

/** Subscribe to the pipeline SSE stream; reconnects with exponential backoff and resumes from the last id. */
export function useSSE(url: string, onEvent: (e: PipelineEvent) => void, opts: SSEOptions = {}): { connected: boolean } {
  const { baseDelay = 1000, maxDelay = 15000 } = opts;
  const [connected, setConnected] = useState(false);
  const handler = useRef(onEvent);
  handler.current = onEvent;

  useEffect(() => {
    let es: EventSource | null = null;
    let timer: ReturnType<typeof setTimeout> | undefined;
    let attempt = 0;
    let lastId: string | undefined;
    let disposed = false;

    const connect = () => {
      const target = lastId ? `${url}${url.includes("?") ? "&" : "?"}last_id=${encodeURIComponent(lastId)}` : url;
      es = new EventSource(target);
      es.onopen = () => {
        attempt = 0;
        setConnected(true);
      };
      es.addEventListener("pipeline", (e: MessageEvent) => {
        try {
          const parsed = JSON.parse(e.data) as PipelineEvent;
          const id = e.lastEventId || parsed.id;
          if (id) lastId = id;
          handler.current({ ...parsed, id });
        } catch {
          /* malformed frame */
        }
      });
      es.onerror = () => {
        setConnected(false);
        es?.close();
        if (disposed) return;
        const delay = Math.min(baseDelay * 2 ** attempt, maxDelay);
        attempt += 1;
        timer = setTimeout(connect, delay);
      };
    };

    connect();
    return () => {
      disposed = true;
      if (timer) clearTimeout(timer);
      es?.close();
    };
  }, [url, baseDelay, maxDelay]);

  return { connected };
}
