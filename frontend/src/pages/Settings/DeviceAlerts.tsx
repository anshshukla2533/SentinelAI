import { useEffect, useState } from 'react';
import { ConfirmButton, Notice, Panel, SelectField, Skeleton } from '../../components/common';
import { relativeTime } from '../../format';
import { useAction } from '../../hooks/useAction';
import { useApi } from '../../hooks/useApi';
import { currentEndpoint, pushSupported, removeDevice, testDevice, turnOnPush } from '../../services/push';
import type { DeviceRecord } from '../../types';

export function DeviceAlerts() {
  const { data, error, refresh } = useApi<{ public_key: string | null; devices: DeviceRecord[] }>('/push');
  const { busy, feedback, run } = useAction();
  const [severity, setSeverity] = useState<DeviceRecord['min_severity']>('critical');
  const [endpoint, setEndpoint] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    currentEndpoint().then((value) => { if (active) setEndpoint(value); }).catch(() => undefined);
    return () => { active = false; };
  }, []);

  const turnOn = () => void run(async (token) => {
    const device = await turnOnPush(data!.public_key!, severity, token);
    setEndpoint(device.endpoint);
    refresh();
    return { tone: 'success', text: 'This device now gets alerts. Send a test to confirm that they arrive.' };
  });
  const test = (device: DeviceRecord) => void run(async (token) => {
    const result = await testDevice(device.id, token);
    refresh();
    return result.state === 'sent' ? { tone: 'success', text: `Test sent to ${device.label}.` } : { tone: 'error', text: result.error ?? 'The test failed.' };
  });
  const here = data?.devices.some((device) => device.endpoint === endpoint);

  return (
    <Panel title="Alerts on your devices" description="Only for you. They arrive even when Sentinel is closed. On an iPhone or iPad, first add this site to the Home Screen and open it from there.">
      {feedback ? <Notice tone={feedback.tone}>{feedback.text}</Notice> : null}
      {error ? <Notice tone="error">{error}</Notice> : null}
      {!data ? (error ? null : <Skeleton rows={2} />) : (
        <>
          {data.devices.length ? (
            <ul className="mb-4 divide-y divide-line">
              {data.devices.map((device) => (
                <li key={device.id} className="flex flex-wrap items-center justify-between gap-x-6 gap-y-2 py-3">
                  <div className="min-w-0"><p className="break-words font-semibold">{device.label}{device.endpoint === endpoint ? <span className="font-normal text-muted"> (this device)</span> : null}</p><p className="text-sm text-muted">{device.min_severity === 'critical' ? 'Critical only' : 'Warning and critical'} · added {relativeTime(device.created_at)}</p></div>
                  <div className="flex flex-wrap gap-2">
                    <button type="button" className="btn btn-small" disabled={busy} onClick={() => test(device)}>Send test</button>
                    <ConfirmButton label="Remove" confirmLabel="Remove device" disabled={busy} onConfirm={() => void run(async (token) => { await removeDevice(device.id, token); refresh(); return null; })} />
                  </div>
                </li>
              ))}
            </ul>
          ) : null}
          {!data.public_key ? <p className="text-sm text-muted">Not set up on this server. Whoever runs it can turn this on with <code>SENTINEL_VAPID_PRIVATE_KEY</code>.</p>
            : !pushSupported() ? <p className="text-sm text-muted">This browser cannot receive alerts. They need a current browser and an https:// address.</p>
              : here ? null : (
                <div className="flex flex-wrap items-end gap-3">
                  <SelectField label="Alert me about" value={severity} onChange={(event) => setSeverity(event.target.value as DeviceRecord['min_severity'])}>
                    <option value="critical">Critical incidents only</option>
                    <option value="warning">Warnings and critical incidents</option>
                  </SelectField>
                  <button type="button" className="btn" disabled={busy} onClick={turnOn}>Turn on for this device</button>
                </div>
              )}
        </>
      )}
    </Panel>
  );
}
