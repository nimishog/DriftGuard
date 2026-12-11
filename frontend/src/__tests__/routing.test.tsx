import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { AppRoutes } from "../App";
import { FakeEventSource } from "../test/sse";

const renderAt = (path: string) =>
  render(
    <MemoryRouter initialEntries={[path]}>
      <AppRoutes />
    </MemoryRouter>,
  );

describe("routing", () => {
  beforeEach(() => {
    FakeEventSource.reset();
    vi.stubGlobal("EventSource", FakeEventSource);
  });

  it("renders the landing page at /", () => {
    renderAt("/");
    expect(screen.getByRole("heading", { level: 1 })).toHaveTextContent(/models that heal themselves/i);
  });

  it("renders Mission Control at /app", async () => {
    renderAt("/app");
    expect(await screen.findByTestId("status-banner")).toBeInTheDocument();
  });

  it("navigates landing -> app via the CTA and back via the nav", async () => {
    const user = userEvent.setup();
    renderAt("/");
    await user.click(screen.getAllByTestId("cta-launch")[0]);
    expect(await screen.findByTestId("status-banner")).toBeInTheDocument();
    await user.click(screen.getByTestId("nav-home"));
    expect(screen.getByRole("heading", { level: 1 })).toHaveTextContent(/models that heal themselves/i);
  });
});
