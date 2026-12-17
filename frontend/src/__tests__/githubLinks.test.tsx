import { render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { describe, expect, it } from "vitest";
import Landing from "../pages/Landing";

describe("GitHub links", () => {
  it("open the repository in a new, isolated tab", () => {
    render(
      <MemoryRouter>
        <Landing />
      </MemoryRouter>,
    );
    const repoLinks = screen
      .getAllByRole("link")
      .filter((a) => /github\.com\/.+\/DriftGuard/i.test(a.getAttribute("href") ?? ""));
    expect(repoLinks.length).toBeGreaterThanOrEqual(2); // nav icon + hero button
    for (const a of repoLinks) {
      expect(a).toHaveAttribute("target", "_blank");
      expect(a.getAttribute("rel")).toMatch(/noopener/);
      expect(a.getAttribute("rel")).toMatch(/noreferrer/);
      expect(a).toHaveAccessibleName(/new tab/i);
    }
  });
});
