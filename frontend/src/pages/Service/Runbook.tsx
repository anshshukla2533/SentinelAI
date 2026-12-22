import { useId, useState } from 'react';
import { Notice, Panel } from '../../components/common';
import { RunbookText } from '../../components/common/RunbookText';
import { useAction } from '../../hooks/useAction';
import { saveRunbook } from '../../services/services';
import { useWorkspace } from '../../workspace';

export function Runbook({ serviceId, text, onSaved }: { serviceId: number; text: string | null; onSaved: () => void }) {
  const { canEdit } = useWorkspace();
  const { busy, feedback, run } = useAction();
  const [draft, setDraft] = useState<string | null>(null);
  const id = useId();

  const save = () => void run(async (token) => {
    await saveRunbook(serviceId, draft ?? '', token);
    setDraft(null);
    onSaved();
    return { tone: 'success', text: 'Runbook saved.' };
  });

  return (
    <Panel title="Runbook" description="What to do when this service fails. It appears in every incident and alert.">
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
