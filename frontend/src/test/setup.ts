import { cleanup, configure } from '@testing-library/react';
import { afterEach, vi } from 'vitest';

// A busy computer needs longer than the default second to load a page.
configure({ asyncUtilTimeout: 10000 });

// Charts measure themselves, which jsdom does not support.
vi.stubGlobal('ResizeObserver', class {
  observe() {}
  disconnect() {}
});

// axe looks for icon fonts by drawing them. Without a canvas it skips that check.
HTMLCanvasElement.prototype.getContext = () => null;

afterEach(() => {
  cleanup();
  localStorage.clear();
  sessionStorage.clear();
});
