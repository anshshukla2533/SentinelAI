import { useId, useState, type ReactNode } from 'react';
import { Notice, Panel } from '.';
import { RunbookText } from './RunbookText';
import { useAction } from '../../hooks/useAction';
import { useWorkspace } from '../../workspace';

export function Runbook({ title = 'Runbook', description, text, onSave, action }: {
  title?: string;
  description: string;
  text: string | null;
  onSave: (text: string, token: string | null) => Promise<void>;
  action?: ReactNode;
}) {
  const { canEdit } = useWorkspace();
  const { busy, feedback, run } = useAction();
  const [draft, setDraft] = useState<string | null>(null);
  const id = useId();

  const save = () => void run(async (token) => {
    await onSave(draft ?? '', token);
    setDraft(null);
    return { tone: 'success', text: 'Runbook saved.' };
  });

  return (
    <Panel title={title} description={description} action={action}>
      {feedback ? <Notice tone={feedback.tone}>{feedback.text}</Notice> : null}
      {draft === null ? (
        <>
          {text ? <RunbookText text={text} /> : <p className="text-sm text-muted">Nothing written yet.</p>}
          {canEdit ? <button type="button" className="btn btn-small mt-4" onClick={() => setDraft(text ?? '')}>{text ? 'Edit runbook' : 'Write a runbook'}</button> : null}
        </>
      ) : (
        <form onSubmit={(event) => { event.preventDefault(); save(); }}>
          <label htmlFor={id} className="mb-1.5 block text-sm font-semibold">Instructions</label>
          <textarea id={id} aria-describedby={`${id}-hint`} className="input" rows={10} maxLength={10000} value={draft} onChange={(event) => setDraft(event.target.value)} autoFocus placeholder={'Usually a full disk.\n- [ ] Check free space\n- [ ] Restart the service\nhttps://wiki.example.com/web'} />
          <p id={`${id}-hint`} className="mt-1.5 text-[0.8125rem] text-muted">Lines that start with - [ ] become steps to check off in an incident. Do not store passwords here: alerts include this text.</p>
          <div className="mt-3 flex gap-2">
            <button type="submit" className="btn btn-primary" disabled={busy}>Save runbook</button>
            <button type="button" className="btn" disabled={busy} onClick={() => setDraft(null)}>Cancel</button>
          </div>
        </form>
      )}
    </Panel>
  );
}
