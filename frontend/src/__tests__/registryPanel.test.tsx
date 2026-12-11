import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { RegistryPanel } from "../components/app/RegistryPanel";
import { API_URL } from "../lib/api";
import * as fx from "../test/fixtures";
import { HttpResponse, http, server } from "../test/server";

describe("RegistryPanel", () => {
  it("lists versions with trigger cause, score and status", () => {
    render(<RegistryPanel data={fx.models("v2")} />);
    const table = screen.getByTestId("registry-table");
    const rows = within(table).getAllByRole("row").slice(1);
    expect(rows).toHaveLength(3);
    expect(rows[1]).toHaveTextContent("drift:amount,velocity");
    expect(rows[1]).toHaveTextContent("Active");
    expect(rows[2]).toHaveTextContent("Rejected");
  });

  it("compares champion vs challenger for the latest run", () => {
    render(<RegistryPanel data={fx.models("v2")} />);
    const cmp = screen.getByTestId("champion-challenger");
    expect(cmp).toHaveTextContent("0.90");
    expect(cmp).toHaveTextContent("0.86");
  });

  it("disables rollback on the active and rejected rows", () => {
    render(<RegistryPanel data={fx.models("v2")} />);
    expect(screen.getByTestId("rollback-v2")).toBeDisabled();
    expect(screen.getByTestId("rollback-v3")).toBeDisabled();
    expect(screen.getByTestId("rollback-v1")).toBeEnabled();
  });

  it("rollback calls the API then refreshes", async () => {
    const bodies: unknown[] = [];
    server.use(
      http.post(`${API_URL}/internal/rollback`, async ({ request }) => {
        bodies.push(await request.json());
        return HttpResponse.json({ version: "v1", previous_version: "v2", duration_ms: 3 });
      }),
    );
    const onChanged = vi.fn();
    render(<RegistryPanel data={fx.models("v2")} onChanged={onChanged} />);
    await userEvent.click(screen.getByTestId("rollback-v1"));
    await waitFor(() => expect(onChanged).toHaveBeenCalled());
    expect(bodies).toEqual([{ version: "v1" }]);
  });
});
