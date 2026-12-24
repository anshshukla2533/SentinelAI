import { useState } from 'react';

/** State kept in this browser. Storage can be blocked or hold something old, and the page must still work. */
export function useStored<T>(key: string, fallback: T) {
  const [value, setValue] = useState<T>(() => {
    try {
      return (JSON.parse(localStorage.getItem(key) ?? 'null') as T | null) ?? fallback;
    } catch {
      return fallback;
    }
  });
  const store = (next: T) => {
    setValue(next);
    try {
      localStorage.setItem(key, JSON.stringify(next));
    } catch {
      // It still applies until the page closes.
    }
  };
  return [value, store] as const;
}
