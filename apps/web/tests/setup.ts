import "@testing-library/jest-dom/vitest";

// JSDOM does not implement layout observation used by Radix sliders.
globalThis.ResizeObserver ??= class ResizeObserver {
  observe() {}
  unobserve() {}
  disconnect() {}
};

// Radix Select scrolls the focused option into view. jsdom has no layout.
Element.prototype.scrollIntoView ??= () => {};
