import { render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { act } from "react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { StatusBanner } from "../components/app/StatusBanner";
import MissionControl from "../pages/MissionControl";
import { API_URL } from "../lib/api";
import * as fx from "../test/fixtures";
import { HttpResponse, http, server } from "../test/server";
import { FakeEventSource } from "../test/sse";

describe("StatusBanner", () => {
  it("renders version, metrics, state and lock", () => {
    render(<StatusBanner status={fx.status({ lock: { held: true, holder: "job-1", ttl: 540 } })} />);
    expect(screen.getByTestId("model-badge")).toHaveTextContent("v1");
    expect(screen.getByTestId("live-f1")).toHaveTextContent("0.88");
    expect(screen.getByTestId("latency-p50")).toHaveTextContent("1.4");
    expect(screen.getByTestId("latency-p95")).toHaveTextContent("3.2");
    expect(screen.getByTestId("lock-status")).toHaveTextContent(/locked/i);
    expect(screen.getByTestId("state-pill")).toHaveTextContent("Healthy");
  });

  it.each([
    ["Healthy", "healthy"],
    ["Drift Detected", "drift"],
    ["Retraining", "retrain"],
    ["Hot-Swapping", "swap"],
  ] as const)("colour-codes the %s state", (state, tone) => {
    render(<StatusBanner status={fx.status({ pipeline_state: state })} />);
    expect(screen.getByTestId("state-pill")).toHaveAttribute("data-tone", tone);
  });

  it("shows a skeleton while loading", () => {
    render(<StatusBanner status={null} />);
    expect(screen.getByTestId("status-banner")).toHaveAttribute("aria-busy", "true");
  });
});

describe("Mission Control live updates", () => {
  beforeEach(() => {
    FakeEventSource.reset();
    vi.stubGlobal("EventSource", FakeEventSource);
  });

  it("refreshes the banner when an SSE hot-swap event arrives", async () => {
    let version = "v1";
    server.use(http.get(`${API_URL}/health/status`, () => HttpResponse.json(fx.status({ model_version: version }))));
    render(
      <MemoryRouter>
        <MissionControl />
      </MemoryRouter>,
    );
    await waitFor(() => expect(screen.getByTestId("model-badge")).toHaveTextContent("v1"));
    version = "v2";
    act(() => FakeEventSource.latest().emit(fx.event({ tag: "SERVE", type: "model_reloaded", message: "v2 live" })));
    await waitFor(() => expect(screen.getByTestId("model-badge")).toHaveTextContent("v2"));
    expect(screen.getByTestId("event-log")).toHaveTextContent("v2 live");
  });
});
