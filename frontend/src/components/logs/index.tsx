import { Link } from 'react-router-dom';
import { fullTime, relativeTime } from '../../format';
import type { LogRecord } from '../../types';
import { StatusBadge } from '../common';

export function LogTable({ logs }: { logs: LogRecord[] }) {
  return (
    <table className="data-table">
      <thead><tr><th>Time</th><th>Level</th><th>Service</th><th className="w-full">Message</th></tr></thead>
      <tbody>
        {logs.map((log) => (
          <tr key={log.id} className="[&>td]:align-top">
            <td className="whitespace-nowrap text-muted" title={fullTime(log.created_at)}>{relativeTime(log.created_at)}</td>
            <td><StatusBadge status={log.level} /></td>
            <td className="whitespace-nowrap">{log.service_name}</td>
            <td className="min-w-[16rem] break-words font-mono text-[0.8125rem] leading-5">{log.message}{log.incident_id ? <Link to={`/dashboard/alerts?id=${log.incident_id}`} className="link mt-1 block w-fit font-sans">Open the incident</Link> : null}</td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}
