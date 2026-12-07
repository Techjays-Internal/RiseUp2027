import "@testing-library/jest-dom/vitest";
import { cleanup } from "@testing-library/react";
import { afterEach } from "vitest";

// jsdom lacks ResizeObserver (Recharts' ResponsiveContainer uses it).
class ResizeObserverStub {
  observe() {}
  unobserve() {}
  disconnect() {}
}
globalThis.ResizeObserver ??= ResizeObserverStub as unknown as typeof ResizeObserver;

afterEach(() => cleanup());

// jsdom does no layout, so every element is 0×0. Elements with an inline pixel size report it,
// which lets virtualised lists (TanStack Virtual reads the scroll container's client size)
// render their visible window in tests like they do in a browser.
for (const [prop, styleKey] of [
  ["clientHeight", "height"],
  ["clientWidth", "width"],
  ["offsetHeight", "height"],
  ["offsetWidth", "width"],
] as const) {
  Object.defineProperty(HTMLElement.prototype, prop, {
    configurable: true,
    get(this: HTMLElement) {
      return parseFloat(this.style[styleKey]) || 0;
    },
  });
}
