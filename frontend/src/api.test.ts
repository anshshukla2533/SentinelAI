import { afterEach, describe, expect, it, vi } from 'vitest';
import { apiRequest, setActiveWorkspace } from './api';

function answer(body: unknown, status = 200) {
  const fetchMock = vi.fn<(url: string, init: RequestInit) => Promise<Response>>(
    async () => (typeof body === 'string' ? new Response(body, { status }) : Response.json(body, { status })),
  );
  vi.stubGlobal('fetch', fetchMock);
  return fetchMock;
}

afterEach(() => setActiveWorkspace(''));

describe('apiRequest', () => {
  it('shows the message the API sent', async () => {
    answer({ detail: 'Only workspace admins can do this' }, 403);
    await expect(apiRequest('/x')).rejects.toThrow('Only workspace admins can do this');
  });

  it('turns validation errors into readable text', async () => {
    answer({ detail: [{ msg: 'Value error, Enter a valid email address' }, { msg: 'Field required' }] }, 422);
    await expect(apiRequest('/x')).rejects.toThrow('Enter a valid email address. Field required');
  });

  it('handles errors that are not JSON, and an unreachable API', async () => {
    answer('<html>Bad gateway</html>', 502);
    await expect(apiRequest('/x')).rejects.toThrow('Request failed with status 502');
    vi.stubGlobal('fetch', async () => { throw new TypeError('failed'); });
    await expect(apiRequest('/x')).rejects.toThrow('Cannot reach the Sentinel API');
  });

  it('names the open workspace, except for personal requests', async () => {
    const fetchMock = answer({});
    setActiveWorkspace('w1');
    await apiRequest('/machines', { authToken: 'abc' });
    await apiRequest('/me', { anyWorkspace: true });
    const [first, second] = fetchMock.mock.calls.map(([, init]) => init.headers as Headers);
    expect(first.get('X-Workspace-Id')).toBe('w1');
    expect(first.get('Authorization')).toBe('Bearer abc');
    expect(second.get('X-Workspace-Id')).toBeNull();
  });
});
