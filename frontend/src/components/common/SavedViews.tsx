import { useState, type FormEvent } from 'react';
import { Users, X } from 'lucide-react';
import { useLocation, useNavigate } from 'react-router-dom';
import { Notice } from '.';
import { useAction } from '../../hooks/useAction';
import { useSavedViews, type View } from '../../hooks/useSavedViews';
import { useWorkspace } from '../../workspace';

// A selected row is not a filter, and a start time is worked out again when the view opens.
const NOT_SAVED = ['id', 'since'];

function filtersOf(search: string) {
  const params = new URLSearchParams(search);
  NOT_SAVED.forEach((key) => params.delete(key));
  params.sort();
  return params.toString();
}

/** Named filters for the current page. */
export function SavedViews({ prepare }: { prepare?: (params: URLSearchParams) => void }) {
  const { canEdit } = useWorkspace();
  const { pathname, search } = useLocation();
  const navigate = useNavigate();
  const { views, error, save, remove } = useSavedViews(pathname);
  const { busy, feedback, run } = useAction();
  const [name, setName] = useState<string | null>(null);
  const [share, setShare] = useState(false);
  const [removing, setRemoving] = useState<number | null>(null);
  const current = filtersOf(search);

  if (!views.length && !current && !error) return null;

  const open = (view: View) => {
    const params = new URLSearchParams(view.search);
    prepare?.(params);
    navigate(`${view.path}?${params}`);
  };
  const submit = (event: FormEvent) => {
    event.preventDefault();
    const label = name?.trim();
    if (!label) return;
    void run(async (token) => {
      await save({ name: label, path: pathname, search: current }, share, token);
      setName(null);
      setShare(false);
      return null;
    });
  };
  const removeView = (view: View) => void run(async (token) => {
    setRemoving(null);
    await remove(view, token);
    return null;
  });

  return (
    <section aria-label="Saved views" className="mb-4 text-sm">
      {feedback ? <Notice tone={feedback.tone}>{feedback.text}</Notice> : null}
      {error ? <Notice tone="warning">Shared views could not be loaded. {error}</Notice> : null}
      <div className="flex flex-wrap items-center gap-2">
        {views.map((view) => (
          <span key={view.id ?? `own-${view.name}`} className={`inline-flex max-w-full items-center rounded-md border ${view.search === current ? 'border-accent bg-accent/10' : 'border-line'}`}>
            <button type="button" aria-pressed={view.search === current} onClick={() => open(view)} className="inline-flex min-h-[2.25rem] min-w-0 items-center gap-2 px-3 font-semibold">
              {view.id === undefined ? null : <Users className="h-3.5 w-3.5 shrink-0 text-muted" aria-label="Shared:" role="img" />}
              <span className="truncate">{view.name}</span>
            </button>
            {view.id !== undefined && removing === view.id ? (
              <>
                <button type="button" autoFocus className="btn btn-small btn-danger" disabled={busy} onClick={() => removeView(view)}>Remove for everyone</button>
                <button type="button" className="btn btn-small ml-1" onClick={() => setRemoving(null)}>Keep</button>
              </>
            ) : view.id === undefined || canEdit ? (
              <button type="button" aria-label={`Remove view ${view.name}`} disabled={busy} onClick={() => (view.id === undefined ? removeView(view) : setRemoving(view.id))} className="inline-flex h-9 w-8 shrink-0 items-center justify-center text-muted hover:text-ink"><X className="h-3.5 w-3.5" aria-hidden="true" /></button>
            ) : null}
          </span>
        ))}
        {!current || views.some((view) => view.search === current) ? null : name === null ? <button type="button" className="btn btn-small" onClick={() => setName('')}>Save this view</button> : (
          <form onSubmit={submit} className="flex flex-wrap items-center gap-2">
            <input aria-label="View name" className="input w-44" value={name} onChange={(event) => setName(event.target.value)} maxLength={40} placeholder="Name" autoFocus required />
            {canEdit ? (
              <label className="inline-flex min-h-[2.25rem] items-center gap-2">
                <input type="checkbox" className="h-4 w-4 accent-[rgb(var(--accent))]" checked={share} onChange={(event) => setShare(event.target.checked)} />
                Share with the workspace
              </label>
            ) : null}
            <button type="submit" className="btn btn-small" disabled={busy || !name.trim()}>Save</button>
            <button type="button" className="btn btn-small" disabled={busy} onClick={() => setName(null)}>Cancel</button>
          </form>
        )}
      </div>
    </section>
  );
}
