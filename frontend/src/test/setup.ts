import "@testing-library/jest-dom/vitest";
import { cleanup } from "@testing-library/react";
import { afterAll, afterEach, beforeAll, vi } from "vitest";
import React from "react";
import { server } from "./server";

// --- browser APIs missing in jsdom ---------------------------------------
class RO {
  observe() {}
  unobserve() {}
  disconnect() {}
}
class IO {
  constructor(private cb: IntersectionObserverCallback) {}
  observe(el: Element) {
    this.cb([{ isIntersecting: true, target: el, intersectionRatio: 1 } as IntersectionObserverEntry], this as unknown as IntersectionObserver);
  }
  unobserve() {}
  disconnect() {}
  takeRecords() {
    return [];
  }
}
vi.stubGlobal("ResizeObserver", RO);
vi.stubGlobal("IntersectionObserver", IO);
Object.defineProperty(window, "matchMedia", {
  writable: true,
  value: (q: string) => ({
    matches: q.includes("reduce"), // tests run with reduced motion
    media: q,
    addEventListener() {},
    removeEventListener() {},
    addListener() {},
    removeListener() {},
    onchange: null,
    dispatchEvent: () => false,
  }),
});
window.HTMLElement.prototype.scrollIntoView = function () {};

// Recharts' ResponsiveContainer measures 0x0 in jsdom; give charts a fixed size.
vi.mock("recharts", async (orig) => {
  const mod = await orig<typeof import("recharts")>();
  return {
    ...mod,
    ResponsiveContainer: ({ children }: { children: React.ReactElement }) =>
      React.createElement("div", { style: { width: 800, height: 300 } }, React.cloneElement(children, { width: 800, height: 300 })),
  };
});

// --- network ----------------------------------------------------------------
beforeAll(() => server.listen({ onUnhandledRequest: "error" }));
afterEach(() => {
  server.resetHandlers();
  cleanup();
});
afterAll(() => server.close());
