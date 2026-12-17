import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import { DriftCharts } from "../components/app/DriftCharts";
import { COMPACT_ROWS, EventLog } from "../components/app/EventLog";
import { RegistryPanel } from "../components/app/RegistryPanel";
import { StatusBanner, TIPS } from "../components/app/StatusBanner";
import * as fx from "../test/fixtures";

describe("metric tooltips", () => {
  it("explain a banner metric on hover and hide on leave", async () => {
    const user = userEvent.setup();
    render(<StatusBanner status={fx.status()} />);
    expect(screen.queryByRole("tooltip")).not.toBeInTheDocument();
    await user.hover(screen.getByText("Live F1"));
    expect(screen.getByRole("tooltip")).toHaveTextContent(TIPS.liveF1);
    await user.unhover(screen.getByText("Live F1"));
    expect(screen.queryByRole("tooltip")).not.toBeInTheDocument();
  });

  it("open on keyboard focus too", async () => {
    const user = userEvent.setup();
    render(<StatusBanner status={fx.status()} />);
    await user.tab();
    expect(screen.getByRole("tooltip")).toBeInTheDocument();
  });

  it("explain every banner metric", async () => {
    const user = userEvent.setup();
    render(<StatusBanner status={fx.status()} />);
    for (const label of ["Validation F1", "Live acc", "p50 latency", "p95 latency", "Retrain lock"]) {
      await user.hover(screen.getByText(label));
      expect(screen.getByRole("tooltip").textContent!.length).toBeGreaterThan(30);
      await user.unhover(screen.getByText(label));
    }
  });

  it("explain drift statistics", async () => {
    const user = userEvent.setup();
    render(<DriftCharts />);
    await user.hover(await screen.findByText("Baseline vs live distribution"));
    expect(screen.getByRole("tooltip")).toHaveTextContent(/reference/i);
  });

  it("explain the champion-challenger gate", async () => {
    const user = userEvent.setup();
    render(<RegistryPanel data={fx.models("v2")} />);
    await user.hover(screen.getByText("ΔF1"));
    expect(screen.getByRole("tooltip")).toHaveTextContent(/0\.03/);
  });
});

describe("event log dropdown", () => {
  const many = Array.from({ length: 20 }, (_, i) => fx.event({ id: `${i}-0`, message: `event ${i}` }));

  it("collapses long logs to the latest rows with a toggle", async () => {
    const user = userEvent.setup();
    render(<EventLog events={many} />);
    const rows = screen.getAllByTestId("event-row");
    expect(rows).toHaveLength(COMPACT_ROWS);
    expect(rows[0]).toHaveTextContent("event 19"); // newest on top
    expect(rows[COMPACT_ROWS - 1]).toHaveTextContent("event 12");
    expect(screen.getByTestId("event-log")).not.toHaveTextContent("event 0 ");
    const toggle = screen.getByTestId("event-log-toggle");
    expect(toggle).toHaveAttribute("aria-expanded", "false");
    expect(toggle).toHaveTextContent("Show all 20 events");

    await user.click(toggle);
    const all = screen.getAllByTestId("event-row");
    expect(all).toHaveLength(20);
    expect(all[0]).toHaveTextContent("event 19");
    expect(all[19]).toHaveTextContent("event 0");
    expect(toggle).toHaveAttribute("aria-expanded", "true");

    await user.click(toggle);
    // hidden rows animate out (AnimatePresence) before leaving the DOM
    await waitFor(() => expect(screen.getAllByTestId("event-row")).toHaveLength(COMPACT_ROWS));
  });

  it("has no toggle when the log is short", () => {
    render(<EventLog events={many.slice(0, 3)} />);
    expect(screen.queryByTestId("event-log-toggle")).not.toBeInTheDocument();
  });
});
