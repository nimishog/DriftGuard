import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import { StrategyComparison, type StrategySet } from "../pages/Landing";

const row = (strategy: string, accuracy: number, retrains: number, promotions = retrains) => ({
  strategy, accuracy, ci95: [accuracy - 0.02, accuracy + 0.02] as [number, number], retrains, promotions,
});
const elec2: StrategySet = {
  dataset: "ELEC2", windows: 216,
  rows: [row("persistence", 0.853, 0), row("static", 0.673, 0), row("every-window", 0.773, 216), row("driftguard", 0.77, 108, 94)],
};
const synthetic: StrategySet = {
  dataset: "synthetic", windows: 65, seeds: 20,
  rows: [row("static", 0.763, 0), row("every-window", 0.922, 65), row("driftguard", 0.914, 6.3, 3)],
};

describe("StrategyComparison", () => {
  it("shows real-data results first, with training cost and promotions", () => {
    render(<StrategyComparison sets={{ elec2, synthetic }} />);
    const rows = within(screen.getByTestId("strategy-table")).getAllByTestId("strategy-row");
    expect(rows).toHaveLength(4);
    const dg = rows.find((r) => r.textContent?.includes("DriftGuard"))!;
    expect(dg).toHaveTextContent("77.0%");
    expect(dg).toHaveTextContent("108");
    expect(dg).toHaveTextContent("94 promoted");
    expect(screen.getByText(/Persistence exploits label autocorrelation/)).toBeInTheDocument();
  });

  it("switches to the synthetic stream", async () => {
    render(<StrategyComparison sets={{ elec2, synthetic }} />);
    await userEvent.click(screen.getByTestId("strategy-tab-synthetic"));
    expect(screen.getByTestId("strategy-tab-synthetic")).toHaveAttribute("aria-selected", "true");
    expect(within(screen.getByTestId("strategy-table")).getAllByTestId("strategy-row")).toHaveLength(3);
    expect(screen.getByText(/20 random seeds/)).toBeInTheDocument();
  });

  it("omits datasets that were not benchmarked", () => {
    render(<StrategyComparison sets={{ synthetic }} />);
    expect(screen.queryByTestId("strategy-tab-elec2")).not.toBeInTheDocument();
    expect(screen.getByTestId("strategy-tab-synthetic")).toBeInTheDocument();
  });
});
