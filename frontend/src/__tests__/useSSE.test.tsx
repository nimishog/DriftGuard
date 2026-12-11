import { act, renderHook } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { useSSE } from "../lib/useSSE";
import * as fx from "../test/fixtures";
import { FakeEventSource } from "../test/sse";

describe("useSSE", () => {
  beforeEach(() => {
    vi.useFakeTimers();
    FakeEventSource.reset();
    vi.stubGlobal("EventSource", FakeEventSource);
  });
  afterEach(() => vi.useRealTimers());

  it("delivers parsed pipeline events and tracks connection", () => {
    const onEvent = vi.fn();
    const { result } = renderHook(() => useSSE("http://api/events/stream", onEvent));
    const es = FakeEventSource.latest();
    act(() => es.open());
    expect(result.current.connected).toBe(true);
    act(() => es.emit(fx.event({ type: "model_reloaded" })));
    expect(onEvent).toHaveBeenCalledWith(expect.objectContaining({ type: "model_reloaded" }));
  });

  it("reconnects with exponential backoff", () => {
    renderHook(() => useSSE("http://api/events/stream", vi.fn(), { baseDelay: 1000, maxDelay: 8000 }));
    expect(FakeEventSource.instances).toHaveLength(1);
    act(() => FakeEventSource.latest().fail());
    expect(FakeEventSource.instances[0].closed).toBe(true);
    act(() => vi.advanceTimersByTime(999));
    expect(FakeEventSource.instances).toHaveLength(1);
    act(() => vi.advanceTimersByTime(1));
    expect(FakeEventSource.instances).toHaveLength(2);
    act(() => FakeEventSource.latest().fail());
    act(() => vi.advanceTimersByTime(1999));
    expect(FakeEventSource.instances).toHaveLength(2);
    act(() => vi.advanceTimersByTime(1));
    expect(FakeEventSource.instances).toHaveLength(3);
  });

  it("closes the stream on unmount", () => {
    const { unmount } = renderHook(() => useSSE("http://api/events/stream", vi.fn()));
    unmount();
    expect(FakeEventSource.latest().closed).toBe(true);
  });
});
