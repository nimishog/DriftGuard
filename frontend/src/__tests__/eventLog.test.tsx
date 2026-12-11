import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { EventLog } from "../components/app/EventLog";
import { MAX_EVENTS, eventsReducer } from "../lib/store";
import * as fx from "../test/fixtures";

describe("EventLog", () => {
  it("renders timestamped, tag-coloured rows", () => {
    render(
      <EventLog
        events={[
          fx.event({ tag: "DRIFT", message: "KS breach" }),
          fx.event({ tag: "GATE", type: "challenger_promoted", message: "v2 promoted" }),
        ]}
      />,
    );
    const rows = screen.getAllByTestId("event-row");
    expect(rows).toHaveLength(2);
    expect(rows[0]).toHaveTextContent("[DRIFT]");
    expect(rows[1]).toHaveTextContent("[GATE]");
    expect(rows[0].querySelector("[data-tag]")).toHaveAttribute("data-tag", "DRIFT");
    expect(rows[0].querySelector("time")).not.toBeNull();
  });

  it("auto-scrolls to the newest entry", () => {
    const { rerender } = render(<EventLog events={[fx.event()]} />);
    const log = screen.getByTestId("event-log");
    Object.defineProperty(log, "scrollHeight", { configurable: true, value: 1234 });
    rerender(<EventLog events={[fx.event(), fx.event({ message: "newer" })]} />);
    expect(log.scrollTop).toBe(1234);
  });

  it("shows an empty state", () => {
    render(<EventLog events={[]} />);
    expect(screen.getByText(/waiting for pipeline events/i)).toBeInTheDocument();
  });
});

describe("eventsReducer", () => {
  it("appends and caps at the last 500 events", () => {
    let s = [] as ReturnType<typeof eventsReducer>;
    for (let i = 0; i < MAX_EVENTS + 25; i++) s = eventsReducer(s, { type: "add", event: fx.event({ message: `e${i}` }) });
    expect(MAX_EVENTS).toBe(500);
    expect(s).toHaveLength(500);
    expect(s[0].message).toBe("e25");
    expect(s[499].message).toBe("e524");
  });

  it("deduplicates by stream id", () => {
    const e = fx.event({ id: "1-0" });
    expect(eventsReducer(eventsReducer([], { type: "add", event: e }), { type: "add", event: e })).toHaveLength(1);
  });
});
