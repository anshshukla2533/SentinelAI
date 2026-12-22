import { useState, type FormEvent } from 'react';
import { X } from 'lucide-react';
import { useLocation, useNavigate } from 'react-router-dom';
import { useStored } from '../../hooks/useStored';
import { useWorkspace } from '../../workspace';

type View = { name: string; path: string; search: string };

// A selected row is not a filter, and a start time is worked out again when the view opens.
const NOT_SAVED = ['id', 'since'];

function filtersOf(search: string) {
  const params = new URLSearchParams(search);
  NOT_SAVED.forEach((key) => params.delete(key));
  params.sort();
  return params.toString();
}

/** Named filters for the current page, kept in this browser for this workspace. */
export function SavedViews({ prepare }: { prepare?: (params: URLSearchParams) => void }) {
  const { workspace } = useWorkspace();
  const { pathname, search } = useLocation();
  const navigate = useNavigate();
  const [views, setViews] = useStored<View[]>(`sentinel-views:${workspace.id}`, []);
  const [name, setName] = useState<string | null>(null);
  const current = filtersOf(search);
  const here = views.filter((view) => view.path === pathname);
  const known = here.some((view) => view.search === current);

  if (!here.length && !current) return null;

  const open = (view: View) => {
    const params = new URLSearchParams(view.search);
    prepare?.(params);
    navigate(`${view.path}?${params}`);
  };
  const save = (event: FormEvent) => {
    event.preventDefault();
    const label = name?.trim();
    if (!label) return;
    setViews([...views.filter((view) => view.path !== pathname || view.name !== label), { name: label, path: pathname, search: current }]);
    setName(null);
  };

  return (
    <section aria-label="Saved views" className="mb-4 flex flex-wrap items-center gap-2 text-sm">
      {here.map((view) => (
        <span key={view.name} className={`inline-flex max-w-full items-center rounded-md border ${view.search === current ? 'border-accent bg-accent/10' : 'border-line'}`}>
          <button type="button" aria-pressed={view.search === current} onClick={() => open(view)} className="min-h-[2.25rem] min-w-0 truncate pl-3 pr-1 font-semibold">{view.name}</button>
          <button type="button" aria-label={`Remove view ${view.name}`} onClick={() => setViews(views.filter((item) => item !== view))} className="inline-flex h-9 w-8 shrink-0 items-center justify-center text-muted hover:text-ink"><X className="h-3.5 w-3.5" aria-hidden="true" /></button>
        </span>
      ))}
      {!current || known ? null : name === null ? <button type="button" className="btn btn-small" onClick={() => setName('')}>Save this view</button> : (
        <form onSubmit={save} className="flex flex-wrap items-center gap-2">
          <input aria-label="View name" className="input w-44" value={name} onChange={(event) => setName(event.target.value)} maxLength={40} placeholder="Name" autoFocus required />
          <button type="submit" className="btn btn-small" disabled={!name.trim()}>Save</button>
          <button type="button" className="btn btn-small" onClick={() => setName(null)}>Cancel</button>
        </form>
      )}
    </section>
  );
}
