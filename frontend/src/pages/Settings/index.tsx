import { useState, type FormEvent } from 'react';
import { useAuth } from '../../auth';
import { ConfirmButton, EmptyState, Field, Notice, PageHeader, Panel, SelectField, Skeleton, StatusBadge } from '../../components/common';
import { errorMessage, fullTime, relativeTime } from '../../format';
import { useApi } from '../../hooks/useApi';
import { useWorkspaceData } from '../../hooks/useWorkspaceData';
import { createMaintenanceWindow, endMaintenanceWindow } from '../../services/maintenance';
import { createChannel, deleteChannel, setChannelEnabled, testChannel, type ChannelInput } from '../../services/notifications';
import { renameOrganization } from '../../services/organizations';
import type { ChannelRecord, MaintenanceRecord, OrganizationRecord } from '../../types';

type Feedback = { tone: 'error' | 'success'; text: string } | null;

/** Runs a mutation with one busy flag and one feedback message per section. */
function useAction() {
  const { getToken } = useAuth();
  const [busy, setBusy] = useState(false);
  const [feedback, setFeedback] = useState<Feedback>(null);
  const run = async (action: (token: string | null) => Promise<Feedback>) => {
    setBusy(true);
    setFeedback(null);
    try {
      setFeedback(await action(await getToken()));
    } catch (error) {
      setFeedback({ tone: 'error', text: errorMessage(error, 'Something went wrong. Try again.') });
    } finally {
      setBusy(false);
    }
  };
  return { busy, feedback, run };
}

const CHANNEL_TYPES: Record<ChannelInput['type'], { label: string; field: string; placeholder: string }> = {
  email: { label: 'Email', field: 'Email address', placeholder: 'ops@example.com' },
  slack: { label: 'Slack', field: 'Incoming webhook URL', placeholder: 'https://hooks.slack.com/services/…' },
  discord: { label: 'Discord', field: 'Webhook URL', placeholder: 'https://discord.com/api/webhooks/…' },
  webhook: { label: 'Webhook', field: 'URL that accepts JSON', placeholder: 'https://example.com/hooks/sentinel' },
};
const EVENTS = [['opened', 'Opened'], ['escalated', 'Severity increased'], ['acknowledged', 'Investigating'], ['resolved', 'Resolved']];
const NEW_CHANNEL: ChannelInput = { type: 'email', name: '', destination: '', min_severity: 'warning', events: ['opened', 'escalated', 'resolved'] };

function NotificationSettings() {
  const { data, error, refresh } = useApi<ChannelRecord[]>('/notification-channels', 30000);
  const { busy, feedback, run } = useAction();
  const [form, setForm] = useState<ChannelInput | null>(null);

  const add = (event: FormEvent) => {
    event.preventDefault();
    if (!form) return;
    void run(async (token) => {
      const channel = await createChannel(form, token);
      setForm(null);
      refresh();
      return { tone: 'success', text: `${channel.name} added. Send a test to confirm that it works.` };
    });
  };

  const test = (channel: ChannelRecord) => void run(async (token) => {
    const delivery = await testChannel(channel.id, token);
    refresh();
    return delivery.state === 'sent'
      ? { tone: 'success', text: `Test sent to ${channel.name}.` }
      : { tone: 'error', text: `Test to ${channel.name} failed: ${delivery.error ?? 'unknown error'}` };
  });

  return (
    <Panel title="Notifications" description="Each incident sends one message when it opens, gets worse, or resolves. Failed messages are retried." action={form ? undefined : <button type="button" className="btn" onClick={() => setForm(NEW_CHANNEL)}>Add channel</button>}>
      {feedback ? <Notice tone={feedback.tone}>{feedback.text}</Notice> : null}
      {error ? <Notice tone="error">{error}</Notice> : null}
      {form ? (
        <form onSubmit={add} className="mb-5 rounded-md bg-sunken/60 p-4">
          <div className="grid gap-4 sm:grid-cols-2">
            <SelectField label="Type" value={form.type} onChange={(event) => setForm({ ...form, type: event.target.value as ChannelInput['type'], destination: '' })}>
              {Object.entries(CHANNEL_TYPES).map(([value, item]) => <option key={value} value={value}>{item.label}</option>)}
            </SelectField>
            <Field label="Name" value={form.name} onChange={(event) => setForm({ ...form, name: event.target.value })} required maxLength={120} placeholder="On-call" />
            <Field label={CHANNEL_TYPES[form.type].field} type={form.type === 'email' ? 'email' : 'url'} value={form.destination} onChange={(event) => setForm({ ...form, destination: event.target.value })} required placeholder={CHANNEL_TYPES[form.type].placeholder} hint={form.type === 'email' ? 'The backend needs SMTP settings to send email.' : 'Stored on the server and never shown again.'} />
            <SelectField label="Notify for" value={form.min_severity} onChange={(event) => setForm({ ...form, min_severity: event.target.value as ChannelInput['min_severity'] })}>
              <option value="warning">Warning and critical</option>
              <option value="critical">Critical only</option>
            </SelectField>
          </div>
          <fieldset className="mt-4">
            <legend className="text-sm font-semibold">When an incident is</legend>
            <div className="mt-1 flex flex-wrap gap-x-5">
              {EVENTS.map(([value, label]) => (
                <label key={value} className="inline-flex min-h-[2.5rem] items-center gap-2 text-sm">
                  <input type="checkbox" className="h-4 w-4 accent-[rgb(var(--accent))]" checked={form.events.includes(value)} onChange={(event) => setForm({ ...form, events: event.target.checked ? [...form.events, value] : form.events.filter((item) => item !== value) })} />
                  {label}
                </label>
              ))}
            </div>
          </fieldset>
          <div className="mt-3 flex gap-2">
            <button type="submit" className="btn btn-primary" disabled={busy || !form.events.length}>Save channel</button>
            <button type="button" className="btn" onClick={() => setForm(null)}>Cancel</button>
          </div>
        </form>
      ) : null}
      {!data ? (error ? null : <Skeleton rows={2} />) : data.length ? (
        <ul className="divide-y divide-line">
          {data.map((channel) => (
            <li key={channel.id} className="flex flex-wrap items-center justify-between gap-x-6 gap-y-3 py-3">
              <div className="min-w-0">
                <p className="font-semibold">{channel.name}{channel.enabled ? '' : <span className="font-normal text-muted"> (off)</span>}</p>
                <p className="break-all text-sm text-muted">{CHANNEL_TYPES[channel.type].label} · {channel.destination}</p>
                {channel.last_delivery ? (
                  <p className="mt-1 flex flex-wrap items-center gap-x-2 text-sm text-muted"><StatusBadge status={channel.last_delivery.state === 'sending' ? 'pending' : channel.last_delivery.state} /> {relativeTime(channel.last_delivery.created_at)}{channel.last_delivery.error ? `: ${channel.last_delivery.error}` : ''}</p>
                ) : null}
              </div>
              <div className="flex flex-wrap gap-2">
                <button type="button" className="btn btn-small" disabled={busy} onClick={() => test(channel)}>Send test</button>
                <button type="button" className="btn btn-small" disabled={busy} onClick={() => void run(async (token) => { await setChannelEnabled(channel.id, !channel.enabled, token); refresh(); return null; })}>{channel.enabled ? 'Turn off' : 'Turn on'}</button>
                <ConfirmButton label="Delete" confirmLabel="Delete channel" disabled={busy} onConfirm={() => void run(async (token) => { await deleteChannel(channel.id, token); refresh(); return null; })} />
              </div>
            </li>
          ))}
        </ul>
      ) : form ? null : <EmptyState title="No channels yet" text="Until you add one, incidents only appear in this workspace." />}
    </Panel>
  );
}

const LENGTHS = [[30, '30 minutes'], [60, '1 hour'], [120, '2 hours'], [240, '4 hours'], [480, '8 hours'], [1440, '1 day']] as const;

function MaintenanceSettings() {
  const { machines, machineName } = useWorkspaceData();
  const { data, error, refresh } = useApi<MaintenanceRecord[]>('/maintenance-windows', 30000);
  const { busy, feedback, run } = useAction();
  const [machineId, setMachineId] = useState('');
  const [reason, setReason] = useState('');
  const [startsAt, setStartsAt] = useState('');
  const [minutes, setMinutes] = useState(60);
  const choices = machines.filter((machine) => machine.status !== 'revoked');

  const schedule = (event: FormEvent) => {
    event.preventDefault();
    void run(async (token) => {
      const start = startsAt ? new Date(startsAt) : new Date();
      await createMaintenanceWindow({
        machine_id: machineId,
        reason,
        starts_at: startsAt ? start.toISOString() : null,
        ends_at: new Date(start.getTime() + minutes * 60000).toISOString(),
      }, token);
      setReason('');
      setStartsAt('');
      refresh();
      return { tone: 'success', text: 'Maintenance scheduled. New incidents on this machine are silenced during that time.' };
    });
  };

  return (
    <Panel title="Maintenance" description="Silence new incidents on a machine during planned work. Metrics and logs are still recorded.">
      {feedback ? <Notice tone={feedback.tone}>{feedback.text}</Notice> : null}
      {error ? <Notice tone="error">{error}</Notice> : null}
      {data?.length ? (
        <ul className="mb-5 divide-y divide-line border-b border-line">
          {data.map((item) => (
            <li key={item.id} className="flex flex-wrap items-center justify-between gap-3 py-3">
              <div><p className="font-semibold">{machineName(item.machine_id)}: {item.reason}</p><p className="text-sm text-muted">{fullTime(item.starts_at)} to {fullTime(item.ends_at)}</p></div>
              <ConfirmButton label="End" confirmLabel="End maintenance" disabled={busy} onConfirm={() => void run(async (token) => { await endMaintenanceWindow(item.id, token); refresh(); return null; })} />
            </li>
          ))}
        </ul>
      ) : null}
      {choices.length ? (
        <form onSubmit={schedule}>
          <div className="grid gap-4 sm:grid-cols-2">
            <SelectField label="Machine" value={machineId} onChange={(event) => setMachineId(event.target.value)} required>
              <option value="">Choose a machine</option>
              {choices.map((machine) => <option key={machine.id} value={machine.id}>{machine.name}</option>)}
            </SelectField>
            <Field label="Reason" value={reason} onChange={(event) => setReason(event.target.value)} required maxLength={255} placeholder="Database upgrade" />
            <Field label="Starts" type="datetime-local" value={startsAt} onChange={(event) => setStartsAt(event.target.value)} hint="Leave empty to start now." />
            <SelectField label="Lasts" value={minutes} onChange={(event) => setMinutes(Number(event.target.value))}>
              {LENGTHS.map(([value, label]) => <option key={value} value={value}>{label}</option>)}
            </SelectField>
          </div>
          <button type="submit" className="btn mt-4" disabled={busy || !machineId || !reason.trim()}>Schedule maintenance</button>
        </form>
      ) : <p className="text-sm text-muted">Add a machine first.</p>}
    </Panel>
  );
}

function OrganizationForm({ organization }: { organization: OrganizationRecord }) {
  const { user } = useAuth();
  const { busy, feedback, run } = useAction();
  const [name, setName] = useState(organization.name);
  const isOwner = organization.id === `user_${user?.id}`;
  return (
    <form onSubmit={(event) => { event.preventDefault(); void run(async (token) => { setName((await renameOrganization(name.trim(), token)).name); return { tone: 'success', text: 'Workspace name saved.' }; }); }}>
      {feedback ? <Notice tone={feedback.tone}>{feedback.text}</Notice> : null}
      <Field label="Name" value={name} onChange={(event) => setName(event.target.value)} maxLength={120} disabled={!isOwner || busy} hint={isOwner ? undefined : 'Only the owner can rename this workspace.'} />
      <button type="submit" className="btn mt-3" disabled={!isOwner || busy || !name.trim()}>Save name</button>
    </form>
  );
}

export function SettingsPage() {
  const { user } = useAuth();
  const organization = useApi<OrganizationRecord>('/organizations/current');
  return (
    <div className="max-w-4xl space-y-6">
      <PageHeader title="Settings" />
      <NotificationSettings />
      <MaintenanceSettings />
      <Panel title="Workspace">
        {organization.data ? <OrganizationForm organization={organization.data} /> : organization.error ? <Notice tone="error">{organization.error}</Notice> : <Skeleton rows={2} />}
      </Panel>
      <Panel title="Account">
        <p>Signed in as <strong className="break-all">{user?.email}</strong></p>
        <p className="mt-1 text-sm text-muted">Clerk manages your password and sign-in methods.</p>
      </Panel>
    </div>
  );
}
