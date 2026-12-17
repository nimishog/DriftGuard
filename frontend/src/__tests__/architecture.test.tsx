import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { expect, it } from "vitest";
import { ArchitectureDiagram } from "../components/landing/ArchitectureDiagram";

it("inspects components with keyboard navigation and keeps all eight routes under reduced motion", async () => {
  const user = userEvent.setup();
  const { container } = render(<ArchitectureDiagram />);
  expect(container.querySelectorAll(".flow-dash")).toHaveLength(8);
  expect(container.querySelector("animateMotion")).toBeNull();
  const gate = screen.getByRole("button", { name: /promotion gate/i });
  gate.focus();
  await user.keyboard("{Enter}");
  expect(gate).toHaveAttribute("aria-pressed", "true");
  expect(screen.getByText(/same holdout data/)).toBeVisible();
  await user.click(screen.getByRole("button", { name: "Next component" }));
  expect(screen.getByText(/older versions/i)).toBeVisible();
  await user.click(screen.getByRole("button", { name: "Next component" }));
  expect(screen.getByText(/one set of features/i)).toBeVisible();
});
