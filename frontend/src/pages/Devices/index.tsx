import { useState } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import { useAuth } from '../../auth';
import { ConfirmButton, EmptyState, Notice, PageHeader, Panel, Skeleton, StatusBadge } from '../../components/common';
import { ServiceTable } from '../../components/device';
import { MachineSetup } from '../../components/device/MachineRegistrationPanel';
import { ReportingStrip, StripLegend } from '../../components/monitoring';
import { errorMessage, fullTime, relativeTime } from '../../format';
import { Runbook } from '../../components/common/Runbook';
import { useApi } from '../../hooks/useApi';
import { useWorkspaceData } from '../../hooks/useWorkspaceData';
import { reactivateMachine, revokeMachine, rotateMachineKey, saveMachineRunbook } from '../../services/machines';
import type { MachineCreateResponse, MachineRecord } from '../../types';
import { useWorkspace } from '../../workspace';
import { useWorkspaceFilter } from '../../workspaceFilter';

function MachineRunbook({ machine, onClose }: { machine: MachineRecord; onClose: () => void }) {
  const { data, error, refresh } = useApi<{ runbook: string | null }>(`/machines/${machine.id}/runbook`);
  const done = <button type="button" className="btn btn-small" onClick={onClose}>Close</button>;
  if (!data) return <Panel title={`Runbook for ${machine.name}`} action={done}>{error ? <Notice tone="error">{error}</Notice> : <Skeleton rows={2} />}</Panel>;
  return (
    <Runbook
      title={`Runbook for ${machine.name}`}
      description="What to do when this machine stops reporting. Services without their own runbook use it too."
      text={data.runbook}
      action={done}
      onSave={async (text, token) => {
        await saveMachineRunbook(machine.id, text, token);
        refresh();
      }}
    />
  );
}

export function DevicesPage() {
  const { getToken } = useAuth();
  const { canManage } = useWorkspace();
  const { selectedMachineId } = useWorkspaceFilter();
  const { machines, services, activity, loading, refresh } = useWorkspaceData();
  const [issued, setIssued] = useState<MachineCreateResponse | null>(null);
  const [runbookId, setRunbookId] = useState('');
  const [busyId, setBusyId] = useState('');
  const [error, setError] = useState('');
  const [params, setParams] = useSearchParams();
  const tags = [...new Set(services.flatMap((service) => service.tags))].sort();
  // A tag that is gone would hide everything.
  const tag = tags.find((item) => item === params.get('tag')) ?? '';
  const setTag = (value: string) => setParams((current) => {
    const next = new URLSearchParams(current);
    if (value) next.set('tag', value);
    else next.delete('tag');
    return next;
  }, { replace: true });
  const runbookOf = machines.find((machine) => machine.id === runbookId);
  const visible = machines.filter((machine) => !selectedMachineId || machine.id === selectedMachineId);

  const run = async (machine: MachineRecord, action: () => Promise<void>) => {
    setBusyId(machine.id);
    setError('');
    try {
      await action();
      refresh();
    } catch (requestError) {
      setError(errorMessage(requestError, 'Unable to update the machine'));
    } finally {
      setBusyId('');
    }
  };

  const issue = (machine: MachineRecord, request: typeof rotateMachineKey) =>
    void run(machine, async () => {
      setIssued(await request(machine.id, await getToken()));
      window.scrollTo({ top: 0 });
    });

  const revoke = (machine: MachineRecord) =>
    void run(machine, async () => {
      await revokeMachine(machine.id, await getToken());
      if (issued?.machine.id === machine.id) setIssued(null);
    });

  return (
    <div className="space-y-6">
      <PageHeader title="Machines" description="Everything registered in this workspace, and the services each machine reports." />
      {error ? <Notice tone="error">{error}</Notice> : null}

      {issued ? (
        <Panel title={`New code for ${issued.machine.name}`} description="The previous code no longer works." action={<button type="button" className="btn btn-small" onClick={() => setIssued(null)}>Done</button>}>
          <MachineSetup key={issued.machine_api_key} machine={issued.machine} apiKey={issued.machine_api_key} />
        </Panel>
      ) : null}

      {runbookOf ? <MachineRunbook key={runbookOf.id} machine={runbookOf} onClose={() => setRunbookId('')} /> : null}

      <section className="panel">
        {loading && !machines.length ? <Skeleton /> : null}
        {!loading && !machines.length ? <EmptyState title="No machines registered" action={canManage ? <Link to="/dashboard/add-system" className="btn btn-primary">Add machine</Link> : undefined} /> : null}
        {visible.length ? (
          <>
            <ul className="divide-y divide-line">
              {visible.map((machine) => (
                <li key={machine.id} className="grid items-center gap-x-6 gap-y-3 px-4 py-4 lg:grid-cols-[minmax(0,14rem)_10rem_minmax(11rem,1fr)_auto]">
                  <div className="min-w-0"><p className="truncate font-semibold">{machine.name}</p><p className="truncate text-sm text-muted">{machine.hostname}</p>
                    {machine.agent_version || machine.agent_outdated ? <p className="text-[0.8125rem] text-muted">Agent {machine.agent_version ?? 'version unknown'}{machine.agent_outdated ? <> · <Link to="/docs#agent" className="link">update available</Link></> : null}</p> : null}
                  </div>
                  <div><StatusBadge status={machine.connection_status} /><p className="text-[0.8125rem] text-muted" title={fullTime(machine.last_seen_at)}>Seen {relativeTime(machine.last_seen_at)}</p></div>
                  <ReportingStrip slots={activity?.machines[machine.id]} name={machine.name} />
                  <div className="flex flex-wrap gap-2 lg:justify-end">
                    <button type="button" className="btn btn-small" aria-label={`Runbook for ${machine.name}`} onClick={() => { setRunbookId(machine.id); window.scrollTo({ top: 0 }); }}>Runbook</button>
                    {!canManage ? null : machine.status === 'revoked' ? (
                      <button type="button" className="btn btn-small" disabled={busyId === machine.id} onClick={() => issue(machine, reactivateMachine)}>Reactivate</button>
                    ) : (
                      <>
                        <ConfirmButton label="New code" confirmLabel="Replace current code" disabled={busyId === machine.id} onConfirm={() => issue(machine, rotateMachineKey)} />
                        <ConfirmButton label="Revoke" confirmLabel="Revoke access now" disabled={busyId === machine.id} onConfirm={() => revoke(machine)} />
                      </>
                    )}
                  </div>
                </li>
              ))}
            </ul>
            <div className="border-t border-line px-4 py-3"><StripLegend /></div>
          </>
        ) : null}
      </section>

      <Panel title="Services" flush action={tags.length ? (
        <select aria-label="Tag" className="input w-auto" value={tag} onChange={(event) => setTag(event.target.value)}>
          <option value="">All tags</option>
          {tags.map((item) => <option key={item} value={item}>{item}</option>)}
        </select>
      ) : undefined}>
        {services.length ? <ServiceTable services={services.filter((service) => !tag || service.tags.includes(tag))} /> : <EmptyState title="No services reported yet" text="Set SENTINEL_WATCH_PROCESSES or SENTINEL_WATCH_CONTAINERS on the agent to track more than the machine itself." />}
      </Panel>
    </div>
  );
}
