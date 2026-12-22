import { useState, type FormEvent } from 'react';
import { Link } from 'react-router-dom';
import { API_BASE_URL } from '../../api';
import { useAuth } from '../../auth';
import { errorMessage } from '../../format';
import { useWorkspaceData } from '../../hooks/useWorkspaceData';
import { createMachine } from '../../services/machines';
import type { MachineRecord } from '../../types';
import { CodeBlock, Field, Notice, Segmented } from '../common';

const bashQuote = (value: string) => `'${value.replace(/'/g, `'\\''`)}'`;
const psQuote = (value: string) => `'${value.replace(/'/g, "''")}'`;

const PLATFORMS = [
  { value: 'windows', label: 'Windows' },
  { value: 'unix', label: 'Linux / macOS' },
] as const;

function commands(platform: 'windows' | 'unix', machine: MachineRecord, apiKey: string) {
  const files = `${API_BASE_URL}/downloads/agent`;
  if (platform === 'windows') {
    return [
      `Invoke-WebRequest ${files}/agent.py -OutFile agent.py`,
      `Invoke-WebRequest ${files}/requirements.txt -OutFile requirements.txt`,
      'python -m pip install -r requirements.txt',
      `$env:SENTINEL_API_BASE_URL=${psQuote(API_BASE_URL)}`,
      `$env:SENTINEL_MACHINE_CODE=${psQuote(apiKey)}`,
      `$env:SENTINEL_SERVICE_NAME=${psQuote(machine.hostname)}`,
      'python agent.py --check',
      'python agent.py',
    ].join('\n');
  }
  return [
    `curl -fsSLO ${files}/agent.py`,
    `curl -fsSLO ${files}/requirements.txt`,
    'python3 -m pip install -r requirements.txt',
    `export SENTINEL_API_BASE_URL=${bashQuote(API_BASE_URL)}`,
    `export SENTINEL_MACHINE_CODE=${bashQuote(apiKey)}`,
    `export SENTINEL_SERVICE_NAME=${bashQuote(machine.hostname)}`,
    'python3 agent.py --check',
    'python3 agent.py',
  ].join('\n');
}

/** Shows a new machine code once, with the commands that use it, and waits for the agent. */
export function MachineSetup({ machine, apiKey }: { machine: MachineRecord; apiKey: string }) {
  const { machines } = useWorkspaceData();
  const [platform, setPlatform] = useState<'windows' | 'unix'>(() => (navigator.userAgent.includes('Windows') ? 'windows' : 'unix'));
  const current = machines.find((item) => item.id === machine.id);
  const connected = current?.connection_status === 'online' && current.last_seen_at !== machine.last_seen_at;

  return (
    <div className="space-y-4">
      <Notice tone="warning">
        <strong>Copy the machine code now.</strong> It is shown only once. If you lose it, issue a new one from Machines.
      </Notice>
      <CodeBlock label={`Machine code for ${machine.name}`} code={apiKey} />
      <div className="flex flex-wrap items-center justify-between gap-3">
        <p className="text-sm text-muted">Run these commands on {machine.hostname}. Python 3 is required.</p>
        <Segmented label="Operating system" options={PLATFORMS} value={platform} onChange={setPlatform} />
      </div>
      <CodeBlock label={platform === 'windows' ? 'PowerShell' : 'Shell'} code={commands(platform, machine, apiKey)} />
      <div role="status" className={`rounded-md border px-4 py-3 text-sm ${connected ? 'border-ok/40 bg-ok/10' : 'border-line bg-sunken/60'}`}>
        {connected ? (
          <><strong>{machine.name} is reporting.</strong> <Link to="/dashboard" className="link">Open the overview</Link></>
        ) : (
          <><strong>Waiting for telemetry from {machine.name}.</strong> This updates by itself. If nothing arrives after a minute, check the output of <code>--check</code>.</>
        )}
      </div>
    </div>
  );
}

export function MachineRegistrationPanel() {
  const { getToken } = useAuth();
  const { refresh } = useWorkspaceData();
  const [name, setName] = useState('');
  const [hostname, setHostname] = useState('');
  const [created, setCreated] = useState<{ machine: MachineRecord; apiKey: string } | null>(null);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState('');

  const handleCreate = async (event: FormEvent) => {
    event.preventDefault();
    setSaving(true);
    setError('');
    try {
      const response = await createMachine({ name, hostname }, await getToken());
      setCreated({ machine: response.machine, apiKey: response.machine_api_key });
      refresh();
    } catch (requestError) {
      const message = errorMessage(requestError, 'Unable to register the machine');
      setError(message === 'Machine already exists' ? 'A machine with this name and hostname already exists. Issue a new code for it from Machines.' : message);
    } finally {
      setSaving(false);
    }
  };

  if (created) {
    return (
      <div className="space-y-4">
        <MachineSetup machine={created.machine} apiKey={created.apiKey} />
        <button type="button" className="btn" onClick={() => { setCreated(null); setName(''); setHostname(''); }}>Register another machine</button>
      </div>
    );
  }

  return (
    <form onSubmit={(event) => void handleCreate(event)}>
      {error ? <Notice tone="error">{error}</Notice> : null}
      <div className="grid gap-4 sm:grid-cols-2">
        <Field label="Name" value={name} onChange={(event) => setName(event.target.value)} maxLength={120} required placeholder="Web server" hint="How it appears in this workspace." />
        <Field label="Hostname" value={hostname} onChange={(event) => setHostname(event.target.value)} maxLength={255} required placeholder="web-01" hint="Run hostname on the machine to find it." />
      </div>
      <button type="submit" disabled={saving || !name.trim() || !hostname.trim()} className="btn btn-primary mt-4">{saving ? 'Registering…' : 'Register machine'}</button>
    </form>
  );
}
