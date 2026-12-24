import { Link } from 'react-router-dom';
import type { ServiceSummary } from '../../types';
import { formatPercent, fullTime, relativeTime } from '../../format';
import { StatusBadge } from '../common';

/** Colours follow the service's own limit. A limit of 100 means the check is off. */
function Usage({ value, limit }: { value?: number | null; limit: number }) {
  if (value === undefined || value === null) return <span className="text-muted">No data</span>;
  const tone = limit >= 100 ? 'bg-series-1' : value >= limit ? 'bg-crit' : value >= limit - 15 ? 'bg-warn' : 'bg-series-1';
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
            <td className="whitespace-nowrap"><Link to={`/dashboard/services/${service.id}`} className="link font-semibold">{service.name}</Link><span className="block text-muted">{service.machine_name ?? service.hostname}</span>{service.tags.length ? <span className="block text-[0.8125rem] text-muted">{service.tags.join(', ')}</span> : null}</td>
            {/* The last known health means nothing once the machine is silent. */}
            <td><StatusBadge status={['offline', 'revoked'].includes(service.machine_connection ?? '') ? service.machine_connection! : service.status} /></td>
            <td><Usage value={service.latest_metric?.cpu} limit={service.limits.cpu_limit} /></td>
            <td><Usage value={service.latest_metric?.memory} limit={service.limits.memory_limit} /></td>
            <td><Usage value={service.latest_metric?.disk} limit={service.limits.disk_limit} /></td>
            <td>{service.open_incidents_count}</td>
            <td className="whitespace-nowrap text-muted" title={fullTime(service.last_seen_at)}>{relativeTime(service.last_seen_at)}</td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}
