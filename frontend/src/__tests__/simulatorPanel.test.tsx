import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { SimulatorPanel } from "../components/app/SimulatorPanel";
import { API_URL } from "../lib/api";
import { HttpResponse, http, server } from "../test/server";

function captureSimulate() {
  const bodies: unknown[] = [];
  server.use(
    http.post(`${API_URL}/simulate/batch`, async ({ request }) => {
      const b = (await request.json()) as Record<string, unknown>;
      bodies.push(b);
      return HttpResponse.json({ job_id: "j1", regime: "f1", ...b }, { status: 202 });
    }),
  );
  return bodies;
}

describe("SimulatorPanel", () => {
  it.each([
    ["btn-normal", { mode: "normal", n: 200 }],
    ["btn-moderate", { mode: "moderate", n: 400 }],
    ["btn-severe", { mode: "severe", n: 400 }],
  ])("%s posts the right payload", async (id, expected) => {
    const bodies = captureSimulate();
    const onSimulated = vi.fn();
    render(<SimulatorPanel onSimulated={onSimulated} />);
    await userEvent.click(screen.getByTestId(id));
    await waitFor(() => expect(bodies).toHaveLength(1));
    expect(bodies[0]).toMatchObject(expected);
    expect(onSimulated).toHaveBeenCalled();
  });

  it("sliders override mean shift and variance scaling", async () => {
    const bodies = captureSimulate();
    render(<SimulatorPanel />);
    fireEvent.change(screen.getByTestId("slider-mean-shift"), { target: { value: "2.5" } });
    fireEvent.change(screen.getByTestId("slider-var-scale"), { target: { value: "0.5" } });
    await userEvent.click(screen.getByTestId("btn-custom"));
    await waitFor(() => expect(bodies).toHaveLength(1));
    expect(bodies[0]).toMatchObject({ mean_shift: 2.5, var_scale: 0.5 });
  });

  it("single prediction form shows the result", async () => {
    server.use(
      http.post(`${API_URL}/predict`, () =>
        HttpResponse.json({ prediction: 1, probability: 0.87, model_version: "v2", request_id: "r", latency_ms: 1.9 }),
      ),
    );
    render(<SimulatorPanel />);
    await userEvent.click(screen.getByTestId("predict-submit"));
    const result = await screen.findByTestId("predict-result");
    expect(result).toHaveTextContent("0.87");
    expect(result).toHaveTextContent("v2");
  });
});
