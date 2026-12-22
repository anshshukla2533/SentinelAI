import type { ServiceSummary } from '../../types';
import { formatPercent, fullTime, relativeTime } from '../../format';
import { StatusBadge } from '../common';

function Usage({ value }: { value?: number | null }) {
  if (value === undefined || value === null) return <span className="text-muted">No data</span>;
  const tone = value >= 90 ? 'bg-crit' : value >= 75 ? 'bg-warn' : 'bg-series-1';
  return (
    <span className="flex items-center gap-2">
      <span className="w-9 text-right">{formatPercent(value)}</span>
      <span className="h-1.5 w-16 overflow-hidden rounded-full bg-sunken"><span className={`block h-full ${tone}`} style={{ width: `${Math.min(100, value)}%` }} /></span>
    </span>
  );
}

export function ServiceTable({ services }: { services: ServiceSummary[] }) {
  return (
    <table className="data-table">
      <thead><tr><th>Service</th><th>Status</th><th>CPU</th><th>Memory</th><th>Disk</th><th>Active incidents</th><th>Last seen</th></tr></thead>
      <tbody>
        {services.map((service) => (
          <tr key={service.id}>
            <td className="whitespace-nowrap"><span className="font-semibold">{service.name}</span><span className="block text-muted">{service.machine_name ?? service.hostname}</span></td>
            {/* The last known health means nothing once the machine is silent. */}
            <td><StatusBadge status={['offline', 'revoked'].includes(service.machine_connection ?? '') ? service.machine_connection! : service.status} /></td>
            <td><Usage value={service.latest_metric?.cpu} /></td>
            <td><Usage value={service.latest_metric?.memory} /></td>
            <td><Usage value={service.latest_metric?.disk} /></td>
            <td>{service.open_incidents_count}</td>
            <td className="whitespace-nowrap text-muted" title={fullTime(service.last_seen_at)}>{relativeTime(service.last_seen_at)}</td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}
