import { createContext, useContext, useMemo, useState, type ReactNode } from 'react';

type WorkspaceFilterValue = {
  selectedMachineId: string;
  setSelectedMachineId: (machineId: string) => void;
};

const WorkspaceFilterContext = createContext<WorkspaceFilterValue | null>(null);

export function WorkspaceFilterProvider({ children }: { children: ReactNode }) {
  const [selectedMachineId, setSelectedMachineId] = useState('');

  const value = useMemo<WorkspaceFilterValue>(
    () => ({ selectedMachineId, setSelectedMachineId }),
    [selectedMachineId],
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
