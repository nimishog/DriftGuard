import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import { SimulatorPanel } from "../components/app/SimulatorPanel";
import { DriftVisual } from "../components/landing/DriftVisual";
import { status } from "../test/fixtures";

describe("Operator controls", () => {
  it("keeps advanced tools accessible and preserves custom settings between views", async () => {
    const user = userEvent.setup();
    render(<SimulatorPanel />);
    const custom = screen.getByTestId("slider-mean-shift");
    expect(custom).not.toBeVisible();
    await user.click(screen.getByRole("button", { name: "Custom" }));
    expect(custom).toBeVisible();
    await user.click(screen.getByRole("checkbox"));
    await user.click(screen.getByRole("button", { name: "Predict" }));
    expect(screen.getByTestId("predict-submit")).toBeVisible();
    await user.click(screen.getByRole("button", { name: "Custom" }));
    expect(screen.getByRole("checkbox")).toBeChecked();
  });
  it("prevents competing batches during retraining", () => {
    render(<SimulatorPanel status={status({ pipeline_state: "Retraining" })} />);
    expect(screen.getByTestId("btn-severe")).toBeDisabled();
    expect(screen.getByRole("status")).toHaveTextContent("Retraining");
  });
  it("can inspect stages even with reduced motion enabled", async () => {
    render(<DriftVisual />);
    await userEvent.click(screen.getByRole("button", { name: "Retrain" }));
    expect(screen.getByText("Retraining")).toBeVisible();
    await userEvent.click(screen.getByRole("button", { name: "Healed" }));
    expect(screen.getByText("Healthy")).toBeVisible();
  });
});
