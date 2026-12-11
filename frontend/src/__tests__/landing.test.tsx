import { render, screen, within } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { describe, expect, it } from "vitest";
import Landing from "../pages/Landing";

const renderLanding = () =>
  render(
    <MemoryRouter>
      <Landing />
    </MemoryRouter>,
  );

describe("Landing page", () => {
  it("shows the hero tagline, sub-line and CTAs", () => {
    renderLanding();
    expect(screen.getByRole("heading", { level: 1 })).toHaveTextContent("Models that heal themselves.");
    expect(screen.getByText(/zero-downtime hot-swaps/i)).toBeInTheDocument();
    const cta = screen.getAllByTestId("cta-launch")[0];
    expect(cta).toHaveAttribute("href", "/app");
    expect(screen.getByRole("link", { name: /github/i })).toBeInTheDocument();
  });

  it("presents one feature card per core mechanism", () => {
    renderLanding();
    const cards = screen.getAllByTestId("feature-card");
    expect(cards).toHaveLength(6);
    const text = cards.map((c) => c.textContent ?? "").join(" ");
    for (const title of [
      "Zero-Downtime Hot-Swap",
      "KS + PSI Drift Detection",
      "Docker-out-of-Docker Trainer",
      "Champion-Challenger Gate",
      "One-Click Rollback",
      "Near-$0 Cloud Mode",
    ]) {
      expect(text).toContain(title);
    }
  });

  it("explains the dual-plane architecture and the three execution paths", () => {
    renderLanding();
    const arch = screen.getByTestId("architecture");
    expect(within(arch).getByText(/hot serving path/i)).toBeInTheDocument();
    expect(within(arch).getByText(/control plane/i)).toBeInTheDocument();
    const how = screen.getByTestId("how-it-works");
    for (const p of ["Path A", "Path B", "Path C"]) expect(within(how).getByText(new RegExp(p))).toBeInTheDocument();
  });

  it("highlights benchmark results", () => {
    renderLanding();
    const strip = screen.getByTestId("benchmark-strip");
    expect(within(strip).getAllByTestId("benchmark-stat").length).toBeGreaterThanOrEqual(4);
    expect(strip).toHaveTextContent(/failed requests/i);
    expect(strip).toHaveTextContent(/MTTR/i);
  });
});
