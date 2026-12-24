import { useState } from 'react';
import { Field, Notice, Panel } from '../../components/common';
import { useAction } from '../../hooks/useAction';
import { createOrganization, deleteOrganization, renameOrganization } from '../../services/organizations';
import { openWorkspace, useWorkspace } from '../../workspace';

function RenameForm() {
  const { workspace, isOwner, refreshWorkspaces } = useWorkspace();
  const { busy, feedback, run } = useAction();
  const [name, setName] = useState(workspace.name);
  return (
    <form onSubmit={(event) => { event.preventDefault(); void run(async (token) => { setName((await renameOrganization(name.trim(), token)).name); refreshWorkspaces(); return { tone: 'success', text: 'Workspace name saved.' }; }); }}>
      {feedback ? <Notice tone={feedback.tone}>{feedback.text}</Notice> : null}
      <Field label="Name" value={name} onChange={(event) => setName(event.target.value)} maxLength={120} disabled={!isOwner || busy} hint={isOwner ? undefined : 'Only the owner can rename this workspace.'} />
      {isOwner ? <button type="submit" className="btn mt-3" disabled={busy || !name.trim()}>Save name</button> : null}
    </form>
  );
}

function CreateForm() {
  const { busy, feedback, run } = useAction();
  const [name, setName] = useState('');
  return (
    <form onSubmit={(event) => { event.preventDefault(); void run(async (token) => { openWorkspace((await createOrganization(name.trim(), token)).id); return null; }); }}>
      {feedback ? <Notice tone={feedback.tone}>{feedback.text}</Notice> : null}
      <Field label="New workspace name" value={name} onChange={(event) => setName(event.target.value)} maxLength={120} required placeholder="Staging" />
      <button type="submit" className="btn mt-3" disabled={busy || !name.trim()}>Create workspace</button>
    </form>
  );
}

function DeleteForm() {
  const { workspace } = useWorkspace();
  const { busy, feedback, run } = useAction();
  const [open, setOpen] = useState(false);
  const [name, setName] = useState('');

  if (!open) return <button type="button" className="btn" onClick={() => setOpen(true)}>Delete workspace…</button>;
  return (
    <form onSubmit={(event) => { event.preventDefault(); void run(async (token) => { await deleteOrganization(name.trim(), token); openWorkspace(''); return null; }); }}>
      {feedback ? <Notice tone={feedback.tone}>{feedback.text}</Notice> : null}
      <Field label={`Type "${workspace.name}" to confirm`} value={name} onChange={(event) => setName(event.target.value)} autoFocus autoComplete="off" required />
      <div className="mt-3 flex flex-wrap gap-2">
        <button type="submit" className="btn border-crit text-crit" disabled={busy || name.trim() !== workspace.name}>{busy ? 'Deleting…' : 'Delete permanently'}</button>
        <button type="button" className="btn" disabled={busy} onClick={() => { setOpen(false); setName(''); }}>Keep workspace</button>
      </div>
    </form>
  );
}

export function WorkspaceSettings() {
  const { isOwner } = useWorkspace();
  return (
    <>
      <Panel title="Workspace"><RenameForm /></Panel>
      <Panel title="Create another workspace" description="Keep separate machines, people, and alerts apart. You become its owner and can switch in the menu."><CreateForm /></Panel>
      {isOwner ? <Panel title="Delete this workspace" description="Permanently removes its machines, metrics, logs, incidents, and members. Agents stop being accepted. This cannot be undone."><DeleteForm /></Panel> : null}
    </>
  );
}
