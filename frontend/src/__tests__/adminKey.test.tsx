import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it } from "vitest";
import { AdminKeyButton } from "../components/ui/AdminKey";
import { SimulatorPanel } from "../components/app/SimulatorPanel";
import { ADMIN_KEY_STORAGE, API_URL, adminKey } from "../lib/api";
import { HttpResponse, http, server } from "../test/server";

describe("admin key", () => {
  beforeEach(() => localStorage.clear());

  it("is saved from the header popover", async () => {
    const user = userEvent.setup();
    render(<AdminKeyButton />);
    await user.click(screen.getByTestId("admin-key-button"));
    await user.type(screen.getByTestId("admin-key-input"), "k3y");
    await user.click(screen.getByTestId("admin-key-save"));
    expect(localStorage.getItem(ADMIN_KEY_STORAGE)).toBe("k3y");
    expect(screen.queryByTestId("admin-key-input")).not.toBeInTheDocument();
  });

  it("is sent as X-DriftGuard-Key on API calls", async () => {
    adminKey.set("k3y");
    const seen: (string | null)[] = [];
    server.use(
      http.post(`${API_URL}/simulate/batch`, ({ request }) => {
        seen.push(request.headers.get("X-DriftGuard-Key"));
        return HttpResponse.json({ job_id: "j", mode: "normal", n: 200, mean_shift: 0, var_scale: 1, regime: "f1" }, { status: 202 });
      }),
    );
    render(<SimulatorPanel />);
    await userEvent.click(screen.getByTestId("btn-normal"));
    await waitFor(() => expect(seen).toEqual(["k3y"]));
  });

  it("explains a 401 instead of failing silently", async () => {
    server.use(http.post(`${API_URL}/simulate/batch`, () => HttpResponse.json({ detail: "admin key required" }, { status: 401 })));
    render(<SimulatorPanel />);
    await userEvent.click(screen.getByTestId("btn-severe"));
    expect(await screen.findByText(/admin key required — set it with the key icon/i)).toBeInTheDocument();
  });
});
