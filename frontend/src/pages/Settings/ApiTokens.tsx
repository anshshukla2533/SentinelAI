import { useState, type FormEvent } from 'react';
import { Link } from 'react-router-dom';
import { API_BASE_URL } from '../../api';
import { CodeBlock, ConfirmButton, Field, Notice, Panel, SelectField, Skeleton } from '../../components/common';
import { parseDate, relativeTime } from '../../format';
import { useAction } from '../../hooks/useAction';
import { useApi } from '../../hooks/useApi';
import { createToken, revokeToken } from '../../services/tokens';
import type { ApiTokenRecord } from '../../types';

const LIFETIMES = [['30', '30 days'], ['90', '90 days'], ['365', '1 year'], ['', 'Never']] as const;

/** For admins only. */
export function ApiTokens() {
  const { data, error, refresh, updatedAt } = useApi<ApiTokenRecord[]>('/api-tokens');
  const { busy, feedback, run } = useAction();
  const [name, setName] = useState('');
  const [days, setDays] = useState('90');
  const [created, setCreated] = useState('');

  const create = (event: FormEvent) => {
    event.preventDefault();
    void run(async (token) => {
      setCreated((await createToken(name.trim(), days ? Number(days) : null, token)).token);
      setName('');
      refresh();
      return null;
    });
  };
  const ended = (item: ApiTokenRecord) => item.expires_at !== null && updatedAt !== null && parseDate(item.expires_at).getTime() <= updatedAt;

  return (
    <Panel title="API tokens" description="For scripts that read this workspace: machines, services, metrics, logs, incidents, and reports. Tokens cannot change anything.">
      {feedback ? <Notice tone={feedback.tone}>{feedback.text}</Notice> : null}
      {error ? <Notice tone="error">{error}</Notice> : null}
      {created ? (
        <div className="mb-5">
          <Notice tone="success">Token created. Copy it now, because it is not shown again.</Notice>
          <CodeBlock label="Token" code={created} />
          <div className="mt-3"><CodeBlock label="Try it" code={`curl -H "Authorization: Bearer ${created}" ${API_BASE_URL}/incidents`} /></div>
          <button type="button" className="btn btn-small mt-3" onClick={() => setCreated('')}>I copied it</button>
        </div>
      ) : null}
      {!data ? (error ? null : <Skeleton rows={2} />) : data.length ? (
        <ul className="mb-5 divide-y divide-line">
          {data.map((item) => (
            <li key={item.id} className="flex flex-wrap items-center justify-between gap-x-6 gap-y-2 py-3">
              <div className="min-w-0">
                <p className="break-words font-semibold">{item.name} <code className="font-normal text-muted">{item.prefix}…</code></p>
                <p className="break-words text-sm text-muted">
                  {ended(item) ? 'Expired' : item.expires_at ? `Works until ${parseDate(item.expires_at).toLocaleDateString()}` : 'Never expires'} · {item.last_used_at ? `used ${relativeTime(item.last_used_at)}` : 'never used'} · by {item.created_by}
                </p>
              </div>
              <ConfirmButton label="Revoke" confirmLabel="Revoke token" disabled={busy} onConfirm={() => void run(async (token) => { await revokeToken(item.id, token); setCreated(''); refresh(); return null; })} />
            </li>
          ))}
        </ul>
      ) : null}
      <form onSubmit={create}>
        <div className="grid gap-4 sm:grid-cols-2">
          <Field label="Token name" value={name} onChange={(event) => setName(event.target.value)} maxLength={120} required placeholder="Weekly report script" />
          <SelectField label="Expires after" value={days} onChange={(event) => setDays(event.target.value)}>
            {LIFETIMES.map(([value, label]) => <option key={value} value={value}>{label}</option>)}
          </SelectField>
        </div>
        <button type="submit" className="btn mt-4" disabled={busy || !name.trim()}>Create token</button>
      </form>
      <p className="mt-4 text-sm text-muted">A token stops working when the person who created it leaves. See the <Link to="/docs#api" className="link">API reference</Link>.</p>
    </Panel>
  );
}
