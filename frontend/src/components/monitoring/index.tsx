import { useMemo } from 'react';
import { useSearchParams } from 'react-router-dom';
import { useApi } from '../../hooks/useApi';
import { formatPercent, formatRate, parseDate, plural } from '../../format';
import type { HistoryPoint, HistoryRecord } from '../../types';
import { LineChart, type ChartPoint } from '../charts';
import { Notice, Segmented } from '../common';

/** One tick per minute for the last hour. A missing tick is a minute without telemetry. */
export function ReportingStrip({ slots, name }: { slots?: (number | null)[]; name: string }) {
  const values = slots ?? Array<number | null>(60).fill(null);
  const received = values.filter((value) => value !== null).length;
  return (
    <div
      role="img"
      aria-label={`${name}: telemetry received in ${received} of the last ${plural(values.length, 'minute')}`}
      title={`Telemetry in ${received} of the last ${values.length} minutes`}
      className="flex h-7 w-full min-w-[11rem] items-end gap-px"
    >
      {values.map((value, index) => (
        <span
          key={index}
          className={`flex-1 rounded-[1px] ${value === null ? 'bg-line' : value >= 90 ? 'bg-crit' : value >= 75 ? 'bg-warn' : 'bg-series-1'}`}
          style={{ height: value === null ? '3px' : `${Math.max(22, value)}%` }}
        />
      ))}
    </div>
  );
}

export function StripLegend() {
  const items = [['bg-series-1', 'Normal'], ['bg-warn', '75% or more'], ['bg-crit', '90% or more'], ['bg-line', 'No telemetry']];
  return (
    <p className="flex flex-wrap gap-x-4 gap-y-1 text-[0.8125rem] text-muted">
      <span>Last 60 minutes, peak CPU or memory:</span>
      {items.map(([color, label]) => (
        <span key={label} className="inline-flex items-center gap-1.5"><span className={`h-2.5 w-1.5 rounded-[1px] ${color}`} />{label}</span>
      ))}
    </p>
  );
}

const RANGES = [
  { value: '15m', label: '15m' },
  { value: '1h', label: '1h' },
  { value: '6h', label: '6h' },
  { value: '24h', label: '24h' },
  { value: '7d', label: '7d' },
] as const;

type Range = (typeof RANGES)[number]['value'];

export function MetricHistory({ machineId, serviceName, compact }: { machineId?: string; serviceName?: string; compact?: boolean }) {
  const [params, setParams] = useSearchParams();
  const range = RANGES.find((item) => item.value === params.get('range'))?.value ?? '1h';
  const setRange = (value: Range) => setParams((current) => {
    const next = new URLSearchParams(current);
    if (value === '1h') next.delete('range');
    else next.set('range', value);
    return next;
  }, { replace: true });
  const scope = (machineId ? `&machine_id=${encodeURIComponent(machineId)}` : '') + (serviceName ? `&service_name=${encodeURIComponent(serviceName)}` : '');
  const { data, error, loading } = useApi<HistoryRecord>(`/metrics/history?range=${range}${scope}`, 30000);

  const charts = useMemo(() => {
    const pick = (...keys: (keyof HistoryPoint)[]): ChartPoint[] =>
      (data?.points ?? []).map((point) => ({
        time: parseDate(point.time).getTime(),
        values: keys.map((key) => point[key] as number | null),
      }));
    return { cpu: pick('cpu_avg', 'cpu_max'), memory: pick('memory_avg', 'memory_max'), disk: pick('disk_avg', 'disk_max'), network: pick('network_in', 'network_out') };
  }, [data]);

  const frame = data ? {
    start: parseDate(data.start).getTime(),
    end: parseDate(data.end).getTime(),
    bucketMs: data.bucket_seconds * 1000,
    dimmed: loading,
  } : null;
  const usage = ['Average', 'Peak'];

  return (
    <section aria-label="Metric history">
      <div className="mb-3 flex flex-wrap items-center justify-between gap-3">
        <h2 className="font-semibold">{compact ? 'CPU and memory' : 'History'}</h2>
        <Segmented label="Time range" options={RANGES} value={range} onChange={setRange} />
      </div>
      {error ? <Notice tone="error">{error}</Notice> : null}
      <div className="grid gap-4 lg:grid-cols-2">
        {frame ? (
          <>
            <LineChart title="CPU" series={usage} points={charts.cpu} format={formatPercent} percent {...frame} />
            <LineChart title="Memory" series={usage} points={charts.memory} format={formatPercent} percent {...frame} />
            {compact ? null : (
              <>
                <LineChart title="Disk" series={usage} points={charts.disk} format={formatPercent} percent {...frame} />
                <LineChart title="Network" series={['Received', 'Sent']} points={charts.network} format={formatRate} {...frame} />
              </>
            )}
          </>
        ) : error ? null : (
          Array.from({ length: compact ? 2 : 4 }, (_, index) => <div key={index} className="panel h-[17rem] animate-pulse" />)
        )}
      </div>
    </section>
  );
}
