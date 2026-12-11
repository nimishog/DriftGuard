import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import { DriftCharts } from "../components/app/DriftCharts";
import { API_URL } from "../lib/api";
import * as fx from "../test/fixtures";
import { HttpResponse, http, server } from "../test/server";

describe("DriftCharts", () => {
  it("renders overlaid baseline vs live histogram and a trend with a dashed threshold", async () => {
    const { container } = render(<DriftCharts />);
    await waitFor(() => expect(screen.getByTestId("drift-histogram").querySelectorAll(".recharts-bar").length).toBe(2));
    const trend = screen.getByTestId("drift-trend");
    expect(trend.querySelector(".recharts-line")).not.toBeNull();
    const ref = container.querySelector('[data-testid="drift-trend"] .recharts-reference-line line');
    expect(ref).not.toBeNull();
    expect(ref?.getAttribute("stroke-dasharray")).toBeTruthy();
    expect(screen.getByTestId("drift-method")).toHaveTextContent(/KS/);
  });

  it("feature selector switches the series", async () => {
    const seen: string[] = [];
    server.use(
      http.get(`${API_URL}/metrics/drift`, ({ request }) => {
        const f = new URL(request.url).searchParams.get("feature") ?? "amount";
        seen.push(f);
        return HttpResponse.json(fx.drift(f));
      }),
    );
    render(<DriftCharts />);
    const select = await screen.findByTestId("feature-select");
    await waitFor(() => expect(select.querySelectorAll("option").length).toBe(6));
    await userEvent.selectOptions(select, "channel");
    await waitFor(() => expect(seen).toContain("channel"));
    expect(await screen.findByTestId("drift-method")).toHaveTextContent(/PSI/);
  });

  it("shows an empty state before the first window", async () => {
    server.use(
      http.get(`${API_URL}/metrics/drift`, () =>
        HttpResponse.json({ ...fx.drift(), histogram: null, trend: [] }),
      ),
    );
    render(<DriftCharts />);
    expect(await screen.findByText(/waiting for the first window/i)).toBeInTheDocument();
  });
});
