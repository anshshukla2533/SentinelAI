import { Link } from 'react-router-dom';
import type { RelatedService } from '../../types';
import { StatusBadge } from '../common';

export function RelatedList({ services }: { services: RelatedService[] }) {
  return (
    <ul className="divide-y divide-line">
      {services.map((item) => (
        <li key={item.id} className="flex flex-wrap items-center justify-between gap-x-4 gap-y-1 py-2 text-sm">
          <span className="min-w-0 break-words"><Link to={`/dashboard/services/${item.id}`} className="link font-semibold">{item.name}</Link> <span className="text-muted">on {item.machine_name}{item.direct ? '' : ', through another service'}</span></span>
          <StatusBadge status={item.status} />
        </li>
      ))}
    </ul>
  );
}
