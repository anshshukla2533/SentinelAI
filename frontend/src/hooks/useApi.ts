import { useCallback, useEffect, useState } from 'react';
import { apiRequest } from '../api';
import { useAuth } from '../auth';
import { errorMessage } from '../format';

type ApiState<T> = { path: string | null; data: T | null; error: string; updatedAt: number | null };

/**
 * Load a path and optionally poll it while the tab is visible.
 * The previous data stays available while a new path loads; check `loading`.
 */
export function useApi<T>(path: string | null, pollMs = 0) {
  const { getToken } = useAuth();
  const [state, setState] = useState<ApiState<T>>({ path: null, data: null, error: '', updatedAt: null });
  const [refreshKey, setRefreshKey] = useState(0);
  const refresh = useCallback(() => setRefreshKey((value) => value + 1), []);

  useEffect(() => {
    if (!path) return;
    let active = true;

    const load = async () => {
      try {
        const data = await apiRequest<T>(path, { authToken: await getToken() });
        if (active) setState({ path, data, error: '', updatedAt: Date.now() });
      } catch (error) {
        if (active) setState((current) => ({ ...current, path, error: errorMessage(error, 'Unable to load data') }));
      }
    };

    void load();
    if (!pollMs) {
      return () => {
        active = false;
      };
    }

    const loadIfVisible = () => {
      if (!document.hidden) void load();
    };
    const intervalId = window.setInterval(loadIfVisible, pollMs);
    document.addEventListener('visibilitychange', loadIfVisible);
    return () => {
      active = false;
      window.clearInterval(intervalId);
      document.removeEventListener('visibilitychange', loadIfVisible);
    };
  }, [path, pollMs, getToken, refreshKey]);

  return { ...state, loading: path !== null && state.path !== path, refresh };
}
