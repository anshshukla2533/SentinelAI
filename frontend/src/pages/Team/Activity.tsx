import { EmptyState, Notice, Panel, Skeleton } from '../../components/common';
import { fullTime, relativeTime } from '../../format';
import { useApi } from '../../hooks/useApi';
import type { AuditRecord } from '../../types';

export function Activity() {
  const { data, error } = useApi<AuditRecord[]>('/organizations/current/audit', 30000);
  return (
    <Panel title="Activity" description="The latest changes to people, machines, channels, and limits. Incidents keep their own timeline.">
      {error ? <Notice tone="error">{error}</Notice> : null}
      {!data ? (error ? null : <Skeleton rows={3} />) : data.length ? (
        <ol className="max-h-96 divide-y divide-line overflow-y-auto" tabIndex={0} aria-label="Workspace activity">
          {data.map((item) => (
            <li key={item.id} className="grid gap-x-4 py-2.5 text-sm sm:grid-cols-[6.5rem_1fr]">
              <time className="text-muted" title={fullTime(item.created_at)}>{relativeTime(item.created_at)}</time>
              <div className="min-w-0 break-words"><p>{item.message}</p><p className="text-muted">By {item.actor}</p></div>
            </li>
          ))}
        </ol>
      ) : <EmptyState title="Nothing recorded yet" />}
    </Panel>
  );
}
