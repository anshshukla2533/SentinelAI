import { useState, type FormEvent } from 'react';
import { Download } from 'lucide-react';
import { useSearchParams } from 'react-router-dom';
import { EmptyState, Field, Notice, PageHeader, SelectField, Skeleton } from '../../components/common';
import { SavedViews } from '../../components/common/SavedViews';
import { LogTable } from '../../components/logs';
import { downloadText, plural } from '../../format';
import { useApi } from '../../hooks/useApi';
import type { LogRecord } from '../../types';
import { useWorkspaceFilter } from '../../workspaceFilter';

const LEVELS = ['debug', 'info', 'warning', 'error', 'critical'];
const RANGES = [['1h', 'Last hour', 1], ['24h', 'Last 24 hours', 24], ['7d', 'Last 7 days', 168]] as const;
const PAGE = 100;
const MAX_ROWS = 500;

function csvCell(value: unknown) {
  const text = String(value ?? '');
  // A leading =, +, -, or @ would run as a formula in spreadsheet apps.
  return `"${(/^[=+\-@\t\r]/.test(text) ? `'${text}` : text).replace(/"/g, '""')}"`;
}

function downloadCsv(logs: LogRecord[]) {
  const rows = logs.map((log) => [log.created_at, log.level, log.machine_name, log.service_name, log.message].map(csvCell).join(','));
  downloadText('sentinel-logs.csv', ['time,level,machine,service,message', ...rows].join('\r\n'), 'text/csv');
}

/** A range is relative, so its start is worked out when the filter is applied. */
function setRange(params: URLSearchParams, range: string | null) {
  const hours = RANGES.find(([value]) => value === range)?.[2];
  if (!hours) return;
  params.set('range', range!);
  params.set('since', new Date(Date.now() - hours * 3600000).toISOString());
}

function LogSearch() {
  const { selectedMachineId } = useWorkspaceFilter();
  const [params, setParams] = useSearchParams();
  const [text, setText] = useState(params.get('q') ?? '');
  const [service, setService] = useState(params.get('service') ?? '');
  const [limit, setLimit] = useState(PAGE);
  const level = params.get('level') ?? '';
  const range = params.get('range') ?? '';

  const query = new URLSearchParams({ limit: String(limit) });
  if (params.get('q')) query.set('q', params.get('q')!);
  if (params.get('service')) query.set('service_name', params.get('service')!);
  if (level) query.set('level', level);
  if (params.get('since')) query.set('since', params.get('since')!);
  if (selectedMachineId) query.set('machine_id', selectedMachineId);
  const { data, error, loading } = useApi<LogRecord[]>(`/logs?${query}`, 15000);
  const logs = data ?? [];
  const filtered = Boolean(params.get('q') || params.get('service') || level || range);

  const apply = (nextLevel: string, nextRange: string) => {
    const next = new URLSearchParams();
    if (text.trim()) next.set('q', text.trim());
    if (service.trim()) next.set('service', service.trim());
    if (nextLevel) next.set('level', nextLevel);
    setRange(next, nextRange);
    setLimit(PAGE);
    setParams(next);
  };

  return (
    <>
      <PageHeader title="Logs" description="Newest first, refreshed every 15 seconds.">
        <button type="button" className="btn" disabled={!logs.length} onClick={() => downloadCsv(logs)}><Download className="h-4 w-4" /> Export CSV</button>
      </PageHeader>
      <form onSubmit={(event: FormEvent) => { event.preventDefault(); apply(level, range); }} className="mb-4 grid items-end gap-3 sm:grid-cols-2 lg:grid-cols-[1fr_11rem_10rem_10rem_auto]">
        <Field label="Message contains" type="search" value={text} onChange={(event) => setText(event.target.value)} maxLength={200} />
        <Field label="Service" value={service} onChange={(event) => setService(event.target.value)} maxLength={120} placeholder="Exact name" />
        <SelectField label="Level" value={level} onChange={(event) => apply(event.target.value, range)}>
          <option value="">All levels</option>
          {LEVELS.map((item) => <option key={item} value={item}>{item[0].toUpperCase() + item.slice(1)}</option>)}
        </SelectField>
        <SelectField label="Time" value={range} onChange={(event) => apply(level, event.target.value)}>
          <option value="">Any time</option>
          {RANGES.map(([value, label]) => <option key={value} value={value}>{label}</option>)}
        </SelectField>
        <button type="submit" className="btn btn-primary">Search</button>
      </form>
      <SavedViews prepare={(view) => setRange(view, view.get('range'))} />
      {error ? <Notice tone="error">{error}</Notice> : null}
      <section aria-label="Log entries" className={`panel overflow-x-auto transition-opacity ${loading && data ? 'opacity-60' : ''}`}>
        {!data && loading ? <Skeleton rows={7} /> : logs.length ? <LogTable logs={logs} /> : (
          <EmptyState title={filtered ? 'No logs match these filters' : 'No logs received yet'} text={filtered ? 'Try fewer words, another level, or a longer time.' : 'The agent sends its own activity log as soon as it starts.'} />
        )}
      </section>
      {logs.length ? (
        <div className="mt-3 flex flex-wrap items-center justify-between gap-3 text-sm text-muted">
          <span>Showing {plural(logs.length, 'entry').replace('entrys', 'entries')}.{logs.length >= MAX_ROWS ? ' Narrow the search to see older ones.' : ''}</span>
          {logs.length >= limit && limit < MAX_ROWS ? <button type="button" className="btn" disabled={loading} onClick={() => setLimit(limit + PAGE)}>Load more</button> : null}
        </div>
      ) : null}
    </>
  );
}

/** The top bar and saved views change the URL, so remount to pick up the new text. */
export function LogsPage() {
  const [params] = useSearchParams();
  return <LogSearch key={`${params.get('q') ?? ''}|${params.get('service') ?? ''}`} />;
}
