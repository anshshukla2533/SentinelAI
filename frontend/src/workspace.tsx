import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from 'react';
import { apiRequest, setActiveWorkspace } from './api';
import { useAuth } from './auth';
import { LoadingScreen, Notice } from './components/common';
import { errorMessage } from './format';
import type { OrganizationRecord } from './types';

const STORAGE_KEY = 'sentinel-workspace';
const RECHECK_MS = 60000;

type WorkspaceValue = {
  workspace: OrganizationRecord;
  workspaces: OrganizationRecord[];
  /** Owners and admins manage machines, channels, maintenance, and invitations. */
  canManage: boolean;
  /** Everyone except viewers can work on incidents. */
  canEdit: boolean;
  isOwner: boolean;
  refreshWorkspaces: () => void;
};

const WorkspaceContext = createContext<WorkspaceValue | null>(null);

/** Reloading guarantees that nothing from the previous workspace stays on screen. */
export function openWorkspace(workspaceId: string) {
  try {
    localStorage.setItem(STORAGE_KEY, workspaceId);
  } catch {
    // Storage can be blocked. The person's own workspace opens instead.
  }
  window.location.assign('/dashboard');
}

/** A shared link names its workspace. Otherwise reopen the last one used on this device. */
function preferredWorkspaceId() {
  const linked = new URLSearchParams(window.location.search).get('workspace');
  if (linked) return linked;
  try {
    return localStorage.getItem(STORAGE_KEY);
  } catch {
    return null;
  }
}

export function WorkspaceProvider({ children }: { children: ReactNode }) {
  const { getToken } = useAuth();
  const [workspaces, setWorkspaces] = useState<OrganizationRecord[]>([]);
  const [currentId, setCurrentId] = useState('');
  const [error, setError] = useState('');
  const [refreshKey, setRefreshKey] = useState(0);

  useEffect(() => {
    let active = true;
    const load = async () => {
      try {
        const list = await apiRequest<OrganizationRecord[]>('/organizations', { authToken: await getToken(), anyWorkspace: true });
        if (!active || !list.length) return;
        if (currentId && !list.some((item) => item.id === currentId)) {
          // Access to the open workspace was removed.
          openWorkspace(list[0].id);
          return;
        }
        const next = list.find((item) => item.id === (currentId || preferredWorkspaceId())) ?? list[0];
        // Must be set before any page inside the workspace sends a request.
        setActiveWorkspace(next.id);
        setWorkspaces(list);
        setCurrentId(next.id);
        setError('');
      } catch (requestError) {
        if (active) setError(errorMessage(requestError, 'Unable to load your workspaces'));
      }
    };
    void load();
    const intervalId = window.setInterval(() => {
      if (!document.hidden) void load();
    }, RECHECK_MS);
    return () => {
      active = false;
      window.clearInterval(intervalId);
    };
  }, [getToken, currentId, refreshKey]);

  const refreshWorkspaces = useCallback(() => setRefreshKey((value) => value + 1), []);
  const workspace = workspaces.find((item) => item.id === currentId);
  const value = useMemo<WorkspaceValue | null>(() => workspace ? {
    workspace,
    workspaces,
    canManage: workspace.role === 'owner' || workspace.role === 'admin',
    canEdit: workspace.role !== 'viewer',
    isOwner: workspace.role === 'owner',
    refreshWorkspaces,
  } : null, [workspace, workspaces, refreshWorkspaces]);

  if (!value) {
    if (!error) return <LoadingScreen label="Opening your workspace…" />;
    return (
      <main className="mx-auto max-w-lg px-6 py-24">
        <Notice tone="error">{error}</Notice>
        <button type="button" className="btn" onClick={refreshWorkspaces}>Try again</button>
      </main>
    );
  }
  return <WorkspaceContext.Provider value={value}>{children}</WorkspaceContext.Provider>;
}

export function useWorkspace() {
  const context = useContext(WorkspaceContext);
  if (!context) throw new Error('useWorkspace must be used inside WorkspaceProvider');
  return context;
}
