import { FormEvent, useState } from 'react';
import { Card, EmptyStateMini, SectionCard } from '../../components/common';
import { DataTable } from '../../components/logs';
import { MetricTile } from '../../components/monitoring';
import { useWorkspaceData, type LogFilters } from '../../hooks/useWorkspaceData';
import { useWorkspaceFilter } from '../../workspaceFilter';

const LOG_LEVELS = ['debug', 'info', 'warning', 'error', 'critical'];

export function LogsPage() {
  const { selectedMachineId } = useWorkspaceFilter();
  const [serviceInput, setServiceInput] = useState('');
  const [levelInput, setLevelInput] = useState('');
  const [filters, setFilters] = useState<LogFilters>({});

  const data = useWorkspaceData(selectedMachineId, filters);
  const logs = data.logs;

  const handleApply = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const next: LogFilters = {};
    if (serviceInput.trim()) next.serviceName = serviceInput.trim();
    if (levelInput) next.level = levelInput;
    setFilters(next);
  };

  const handleClear = () => {
    setServiceInput('');
    setLevelInput('');
    setFilters({});
  };

  return (
    <div className="space-y-5">
      <SectionCard title="Logs" subtitle="View and analyze all system logs in real time">
        {data.error ? <div className="mb-4 rounded-2xl border border-amber-300/20 bg-amber-300/10 px-4 py-3 text-sm text-amber-100">{data.error}</div> : null}

        <div className="grid gap-4 xl:grid-cols-5">
          <MetricTile label="Total Logs" value={String(logs.length)} tone="violet" />
          <MetricTile label="Critical" value={String(logs.filter((item) => item.level === 'critical').length)} tone="red" />
          <MetricTile label="Warning" value={String(logs.filter((item) => item.level === 'warning').length)} tone="amber" />
          <MetricTile label="Info" value={String(logs.filter((item) => item.level === 'info').length)} tone="cyan" />
          <MetricTile label="Unique Devices" value={String(new Set(logs.map((item) => item.machine_id).filter(Boolean)).size)} tone="emerald" />
        </div>

        <div className="mt-5">
          <Card title="Filters" subtitle="Filter logs by service and level">
            <form className="grid gap-3 sm:grid-cols-[1.2fr_0.8fr_auto]" onSubmit={handleApply}>
              <label className="block text-sm text-white/70">
                Service name
                <input
                  value={serviceInput}
                  onChange={(event) => setServiceInput(event.target.value)}
                  placeholder="All services"
                  className="mt-2 w-full rounded-xl border border-white/10 bg-white/5 px-3 py-2 text-sm text-white outline-none placeholder:text-white/35 focus:border-violet-300/40"
                />
              </label>
              <label className="block text-sm text-white/70">
                Level
                <select
                  value={levelInput}
                  onChange={(event) => setLevelInput(event.target.value)}
                  className="mt-2 w-full rounded-xl border border-white/10 bg-[#0b1224] px-3 py-2 text-sm text-white outline-none focus:border-violet-300/40"
                >
                  <option value="">All levels</option>
                  {LOG_LEVELS.map((level) => (
                    <option key={level} value={level}>{level}</option>
                  ))}
                </select>
              </label>
              <div className="flex items-end gap-2">
                <button
                  type="submit"
                  className="h-10 rounded-xl bg-violet-500 px-4 text-sm font-semibold text-white transition hover:bg-violet-400"
                >
                  Apply filters
                </button>
                <button
                  type="button"
                  onClick={handleClear}
                  className="h-10 rounded-xl border border-white/10 bg-white/5 px-4 text-sm font-semibold text-white transition hover:bg-white/10"
                >
                  Clear
                </button>
              </div>
            </form>
          </Card>
        </div>

        <div className="mt-5 grid gap-5 xl:grid-cols-[1.4fr_0.95fr]">
          <Card title="Logs by severity" subtitle="Live log distribution">
            {logs.length ? <div className="space-y-3">{(['critical', 'warning', 'error', 'info', 'debug'] as const).map((level) => <div key={level} className="flex justify-between rounded-xl border border-white/10 bg-white/5 px-4 py-3"><span className="capitalize">{level}</span><span className="font-semibold">{logs.filter((item) => item.level === level).length}</span></div>)}</div> : <EmptyStateMini text="No log data received yet." />}
          </Card>
        </div>

        <div className="mt-5 grid gap-5 xl:grid-cols-[1.35fr_0.65fr]">
          <Card title="Recent logs" subtitle="Latest entries from the backend">
            {logs.length > 0 ? <DataTable rows={logs.slice(0, 20)} /> : <EmptyStateMini text="No logs match the current filters." />}
          </Card>
        </div>
      </SectionCard>
    </div>
  );
}
