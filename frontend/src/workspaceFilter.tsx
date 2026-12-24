import { createContext, useContext, useEffect, useMemo, useState, type ReactNode } from 'react';
import { useSearchParams } from 'react-router-dom';

type WorkspaceFilterValue = {
  selectedMachineId: string;
  setSelectedMachineId: (machineId: string) => void;
};

const WorkspaceFilterContext = createContext<WorkspaceFilterValue | null>(null);

export function WorkspaceFilterProvider({ children }: { children: ReactNode }) {
  const [params, setParams] = useSearchParams();
  const urlMachineId = params.get('machine') ?? '';
  const [selectedMachineId, setSelectedMachineId] = useState(urlMachineId);
  const [seenUrlMachineId, setSeenUrlMachineId] = useState(urlMachineId);

  // Opening a shared link or going back changes the URL, and the filter follows.
  if (urlMachineId !== seenUrlMachineId) {
    setSeenUrlMachineId(urlMachineId);
    if (urlMachineId) setSelectedMachineId(urlMachineId);
  }

  // Links inside the workspace do not carry the filter, so put it back in the URL.
  useEffect(() => {
    if (!selectedMachineId || urlMachineId === selectedMachineId) return;
    setParams((current) => {
      const next = new URLSearchParams(current);
      next.set('machine', selectedMachineId);
      return next;
    }, { replace: true });
  }, [selectedMachineId, urlMachineId, setParams]);

  const value = useMemo<WorkspaceFilterValue>(
    () => ({
      selectedMachineId,
      setSelectedMachineId: (machineId) => {
        setSelectedMachineId(machineId);
        setParams((current) => {
          const next = new URLSearchParams(current);
          if (machineId) next.set('machine', machineId);
          else next.delete('machine');
          return next;
        }, { replace: true });
      },
    }),
    [selectedMachineId, setParams],
  );

  return (
    <WorkspaceFilterContext.Provider value={value}>
      {children}
    </WorkspaceFilterContext.Provider>
  );
}

export function useWorkspaceFilter() {
  const context = useContext(WorkspaceFilterContext);
  if (!context) {
    throw new Error('useWorkspaceFilter must be used inside WorkspaceFilterProvider');
  }
  return context;
}
