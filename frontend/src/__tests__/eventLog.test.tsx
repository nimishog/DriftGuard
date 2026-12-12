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
    expect(rows[0]).toHaveTextContent("[GATE]"); // newest first
    expect(rows[1]).toHaveTextContent("[DRIFT]");
    expect(rows[1].querySelector("[data-tag]")).toHaveAttribute("data-tag", "DRIFT");
    expect(rows[0].querySelector("time")).not.toBeNull();
  });

  it("shows the newest entry at the top and keeps it in view", () => {
    const older = fx.event({ id: "1-0", message: "older" });
    const { rerender } = render(<EventLog events={[older]} />);
    const log = screen.getByTestId("event-log");
    log.scrollTop = 500; // user had scrolled down
    rerender(<EventLog events={[older, fx.event({ id: "2-0", message: "newer" })]} />);
    expect(screen.getAllByTestId("event-row")[0]).toHaveTextContent("newer");
    expect(log.scrollTop).toBe(0);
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
