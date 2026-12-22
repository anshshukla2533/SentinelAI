// A relative value such as /api means this site. Agent commands need the full address.
export const API_BASE_URL = new URL(import.meta.env.VITE_API_BASE_URL || 'http://127.0.0.1:8000', window.location.origin).href.replace(/\/$/, '');

let activeWorkspaceId = '';

/** Requests act in this workspace. Kept per tab, so switching in one tab cannot redirect another. */
export function setActiveWorkspace(workspaceId: string) {
  activeWorkspaceId = workspaceId;
}

type RequestOptions = RequestInit & {
  json?: unknown;
  authToken?: string | null;
  /** For requests about the person, not about the open workspace. */
  anyWorkspace?: boolean;
};

export async function apiRequest<T>(path: string, options: RequestOptions = {}): Promise<T> {
  const headers = new Headers(options.headers);
  headers.set('Accept', 'application/json');
  if (options.authToken) {
    headers.set('Authorization', `Bearer ${options.authToken}`);
  }

  if (activeWorkspaceId && !options.anyWorkspace) {
    headers.set('X-Workspace-Id', activeWorkspaceId);
  }

  let body = options.body;
  if (options.json !== undefined) {
    headers.set('Content-Type', 'application/json');
    body = JSON.stringify(options.json);
  }

  let response: Response;
  try {
    response = await fetch(`${API_BASE_URL}${path}`, {
      ...options,
      body,
      headers,
      credentials: 'include',
    });
  } catch {
    throw new Error(`Cannot reach the Sentinel API at ${API_BASE_URL}. Check that the backend is running.`);
  }

  if (!response.ok) {
    let detail = `Request failed with status ${response.status}`;

    try {
      const error = await response.json();
      if (Array.isArray(error.detail)) {
        // FastAPI validation errors arrive as a list of fields.
        detail = error.detail
          .map((item: { msg?: string }) => (item.msg ?? 'Invalid value').replace(/^Value error, /, ''))
          .join('. ');
      } else {
        detail = error.detail || error.message || detail;
      }
    } catch {
      // Ignore non-JSON error bodies.
    }

    throw new Error(detail);
  }

  if (response.status === 204) {
    return undefined as T;
  }

  return response.json() as Promise<T>;
}
