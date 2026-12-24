import { useState, type FormEvent } from 'react';
import { useAuth } from '../../auth';
import { CodeBlock, ConfirmButton, Field, Notice, PageHeader, Panel, SelectField, Skeleton } from '../../components/common';
import { fullTime, plural } from '../../format';
import { useAction } from '../../hooks/useAction';
import { useApi } from '../../hooks/useApi';
import { useWorkspaceData } from '../../hooks/useWorkspaceData';
import { cancelInvitation, changeMemberRole, inviteMember, removeMember, transferOwnership } from '../../services/organizations';
import type { CreatedInvitation, InvitationRecord } from '../../types';
import { useWorkspace } from '../../workspace';
import { Activity } from './Activity';

const ROLE_LABELS: Record<string, string> = { owner: 'Owner', admin: 'Admin', member: 'Member', viewer: 'Viewer' };
const ROLE_PHRASES: Record<string, string> = { admin: 'an admin', member: 'a member', viewer: 'a viewer' };

function Invitations() {
  const { isOwner } = useWorkspace();
  const { data, error, refresh } = useApi<InvitationRecord[]>('/organizations/current/invitations', 30000);
  const { busy, feedback, run } = useAction();
  const [email, setEmail] = useState('');
  const [role, setRole] = useState('member');
  const [created, setCreated] = useState<CreatedInvitation | null>(null);

  const invite = (event: FormEvent) => {
    event.preventDefault();
    setCreated(null);
    void run(async (token) => {
      setCreated(await inviteMember({ email, role }, token));
      setEmail('');
      refresh();
      return null;
    });
  };

  return (
    <Panel title="Invite someone" description="They join with a personal link that works once and expires after 7 days.">
      {feedback ? <Notice tone={feedback.tone}>{feedback.text}</Notice> : null}
      {error ? <Notice tone="error">{error}</Notice> : null}
      <form onSubmit={invite} className="grid items-end gap-3 sm:grid-cols-[1fr_10rem_auto]">
        <Field label="Email address" type="email" value={email} onChange={(event) => setEmail(event.target.value)} required maxLength={320} placeholder="teammate@example.com" />
        <SelectField label="Role" value={role} onChange={(event) => setRole(event.target.value)}>
          <option value="member">Member</option>
          <option value="viewer">Viewer</option>
          {isOwner ? <option value="admin">Admin</option> : null}
        </SelectField>
        <button type="submit" className="btn btn-primary" disabled={busy || !email.trim()}>Create invitation</button>
      </form>
      {created ? (
        <div className="mt-4">
          <Notice tone="success">
            {created.emailed ? `Invitation sent to ${created.email}. You can also share the link yourself.` : `No email was sent. Send this link to ${created.email} yourself.`} It is shown only once.
          </Notice>
          <CodeBlock label={`Invitation link for ${created.email}`} code={`${window.location.origin}/invite#${created.token}`} />
        </div>
      ) : null}
      {data?.length ? (
        <>
          <h3 className="mt-6 text-sm font-semibold">Waiting for an answer</h3>
          <ul className="mt-1 divide-y divide-line">
            {data.map((item) => (
              <li key={item.id} className="flex flex-wrap items-center justify-between gap-3 py-3">
                <div className="min-w-0"><p className="break-all font-semibold">{item.email}</p><p className="text-sm text-muted">{ROLE_LABELS[item.role]} · expires {fullTime(item.expires_at)}</p></div>
                <ConfirmButton label="Cancel invitation" confirmLabel="Disable this link" disabled={busy} onConfirm={() => void run(async (token) => { await cancelInvitation(item.id, token); setCreated(null); refresh(); return null; })} />
              </li>
            ))}
          </ul>
        </>
      ) : null}
    </Panel>
  );
}

export function TeamPage() {
  const { user } = useAuth();
  const { workspace, canManage, isOwner, refreshWorkspaces } = useWorkspace();
  const { members, refreshMembers } = useWorkspaceData();
  const { busy, feedback, run } = useAction();

  const remove = (userId: number, email: string) => void run(async (token) => {
    await removeMember(userId, token);
    if (userId === user?.id) {
      refreshWorkspaces();
      return null;
    }
    refreshMembers();
    return { tone: 'success', text: `${email} no longer has access to ${workspace.name}.` };
  });

  const makeOwner = (userId: number, email: string) => void run(async (token) => {
    await transferOwnership(userId, token);
    refreshWorkspaces();
    refreshMembers();
    return { tone: 'success', text: `${email} now owns ${workspace.name}. You are an admin.` };
  });

  return (
    <div className="max-w-4xl space-y-6">
      <PageHeader title="Team" description={members ? `${plural(members.length, 'person').replace('persons', 'people')} can open ${workspace.name}.` : undefined} />
      <Panel title="People">
        {feedback ? <Notice tone={feedback.tone}>{feedback.text}</Notice> : null}
        {!members ? <Skeleton rows={2} /> : (
          <ul className="-my-3 divide-y divide-line">
            {members.map((member) => {
              const self = member.user_id === user?.id;
              const editable = isOwner && member.role !== 'owner';
              return (
                <li key={member.user_id} className="flex flex-wrap items-center justify-between gap-3 py-3">
                  <p className="min-w-0 break-all font-semibold">{member.email}{self ? <span className="font-normal text-muted"> (you)</span> : null}</p>
                  <div className="flex flex-wrap items-center gap-2">
                    {editable ? (
                      <select aria-label={`Role of ${member.email}`} className="input w-auto" value={member.role} disabled={busy} onChange={(event) => { const role = event.target.value; void run(async (token) => { await changeMemberRole(member.user_id, role, token); refreshMembers(); return { tone: 'success', text: `${member.email} is now ${ROLE_PHRASES[role]}.` }; }); }}>
                        <option value="admin">Admin</option>
                        <option value="member">Member</option>
                        <option value="viewer">Viewer</option>
                      </select>
                    ) : <span className="text-sm text-muted">{ROLE_LABELS[member.role]}</span>}
                    {editable ? <ConfirmButton label="Make owner" confirmLabel="Give up ownership" disabled={busy} onConfirm={() => makeOwner(member.user_id, member.email)} /> : null}
                    {editable ? <ConfirmButton label="Remove" confirmLabel="Remove access now" disabled={busy} onConfirm={() => remove(member.user_id, member.email)} /> : null}
                    {self && !isOwner ? <ConfirmButton label="Leave workspace" confirmLabel="Leave now" disabled={busy} onConfirm={() => remove(member.user_id, member.email)} /> : null}
                  </div>
                </li>
              );
            })}
          </ul>
        )}
      </Panel>
      {canManage ? <Invitations /> : null}
      {canManage ? <Activity /> : null}
      <Panel title="What each role can do">
        <dl className="grid gap-x-6 gap-y-2 text-sm sm:grid-cols-[6rem_1fr]">
          <dt className="font-semibold">Viewer</dt><dd className="text-muted">See everything, but change nothing.</dd>
          <dt className="font-semibold">Member</dt><dd className="text-muted">Also work on incidents, and add notes.</dd>
          <dt className="font-semibold">Admin</dt><dd className="text-muted">Also manage machines, notification channels, and maintenance, and invite members.</dd>
          <dt className="font-semibold">Owner</dt><dd className="text-muted">Also invite admins, change roles, remove people, and rename, transfer, or delete the workspace. Each workspace has one owner.</dd>
        </dl>
      </Panel>
    </div>
  );
}
