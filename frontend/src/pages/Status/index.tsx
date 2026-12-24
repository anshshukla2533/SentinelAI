import { useParams } from 'react-router-dom';
import { EmptyState, Notice, Skeleton, StatusBadge } from '../../components/common';
import { duration, fullTime, relativeTime } from '../../format';
import { useApi } from '../../hooks/useApi';
import { ThemeToggle } from '../../theme';
import type { PublicStatusRecord } from '../../types';

function headline(services: PublicStatusRecord['services']) {
  const down = services.filter((service) => service.status === 'outage').length;
  if (down) return down === services.length ? 'Everything is down' : `${down} of ${services.length} services ${down === 1 ? 'is' : 'are'} down`;
  if (services.some((service) => service.status === 'degraded')) return 'Some services have problems';
  if (services.some((service) => service.status === 'maintenance')) return 'Planned maintenance is in progress';
  if (services.some((service) => service.status === 'unknown')) return 'Some services have no recent data';
  return 'All services are working';
}

export function StatusPage() {
  const { slug = '' } = useParams();
  const { data, error } = useApi<PublicStatusRecord>(`/public/status/${encodeURIComponent(slug)}`, 30000);

  return (
    <main className="mx-auto max-w-3xl px-5 py-10">
      <div className="flex items-center justify-between gap-4">
        <p className="min-w-0 break-words text-lg font-bold">{data?.title ?? 'Status'}</p>
        <ThemeToggle />
      </div>
      {!data ? (
        <>
          <h1 className="mt-8 text-3xl font-bold tracking-tight">{error ? 'This page is not available' : 'Loading status…'}</h1>
          {error ? <p className="mt-3 text-muted">{error}</p> : <div className="panel mt-6"><Skeleton /></div>}
        </>
      ) : (
        <>
          <h1 className="mt-8 text-3xl font-bold tracking-tight">{headline(data.services)}</h1>
          <p className="mt-2 text-sm text-muted">Updated {relativeTime(data.updated_at)}</p>
          {error ? <div className="mt-4"><Notice tone="warning">New data could not be loaded. This is the last known status.</Notice></div> : null}

          <ul aria-label="Services" className="panel mt-6 divide-y divide-line">
            {data.services.map((service, index) => (
              <li key={index} className="flex flex-wrap items-center justify-between gap-x-6 gap-y-1 px-4 py-3">
                <span className="min-w-0 break-words font-semibold">{service.name}</span>
                <span className="flex items-center gap-4">
                  {service.uptime_7d === null ? null : <span className="text-sm text-muted">{service.uptime_7d}% in 7 days</span>}
                  <StatusBadge status={service.status} />
                </span>
              </li>
            ))}
          </ul>

          <h2 className="mt-10 text-xl font-bold tracking-tight">Last 7 days</h2>
          {data.incidents.length ? (
            <ul className="panel mt-4 divide-y divide-line">
              {data.incidents.map((incident, index) => (
                <li key={index} className="px-4 py-4">
                  <div className="flex flex-wrap items-center justify-between gap-x-6 gap-y-1">
                    <h3 className="font-semibold">{incident.service}: {incident.status === 'outage' ? 'outage' : 'reduced performance'}</h3>
                    <StatusBadge status={incident.resolved_at ? 'resolved' : incident.status} />
                  </div>
                  <p className="mt-0.5 text-sm text-muted">{fullTime(incident.started_at)}, {incident.resolved_at ? 'lasted' : 'ongoing for'} {duration(incident.started_at, incident.resolved_at)}</p>
                  {incident.updates.length ? (
                    <ol className="mt-3 space-y-2 text-sm">
                      {incident.updates.map((update) => <li key={update.time}><span className="text-muted">{fullTime(update.time)}</span><p className="whitespace-pre-wrap break-words">{update.message}</p></li>)}
                    </ol>
                  ) : null}
                </li>
              ))}
            </ul>
          ) : <div className="panel mt-4"><EmptyState title="No incidents" /></div>}
        </>
      )}
    </main>
  );
}
