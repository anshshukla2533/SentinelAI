import { useEffect, useState } from 'react';
import { Link, useLocation } from 'react-router-dom';
import { useAuth } from '../../auth';
import { BrandMark, LoadingScreen, Notice } from '../../components/common';
import { errorMessage } from '../../format';
import { clearPendingInvite, readPendingInvite, savePendingInvite } from '../../pendingInvite';
import { acceptInvitation, previewInvitation } from '../../services/organizations';
import { ThemeToggle } from '../../theme';
import { openWorkspace } from '../../workspace';

type Preview = { organization_name: string; role: string; invited_by: string };

/** Opening another link in the same tab only changes the part after #, so start over when it does. */
export function InvitePage() {
  const { hash } = useLocation();
  return <Invitation key={hash} linkToken={hash.slice(1)} />;
}

/** The secret sits after the # so it never reaches server logs. */
function Invitation({ linkToken }: { linkToken: string }) {
  const { status, user, getToken, logout } = useAuth();
  const [token] = useState(() => linkToken || readPendingInvite());
  const [preview, setPreview] = useState<Preview | null>(null);
  const [error, setError] = useState('');
  const [joining, setJoining] = useState(false);

  useEffect(() => {
    if (!token) return;
    if (status === 'anonymous') savePendingInvite(token);
    if (status !== 'authenticated') return;
    clearPendingInvite();
    let active = true;
    const load = async () => {
      try {
        const result = await previewInvitation(token, await getToken());
        if (active) setPreview(result);
      } catch (requestError) {
        if (active) setError(errorMessage(requestError, 'Unable to open this invitation'));
      }
    };
    void load();
    return () => {
      active = false;
    };
  }, [token, status, getToken]);

  const join = async () => {
    setJoining(true);
    try {
      openWorkspace((await acceptInvitation(token, await getToken())).id);
    } catch (requestError) {
      setError(errorMessage(requestError, 'Unable to join the workspace'));
      setJoining(false);
    }
  };

  const switchAccount = async () => {
    savePendingInvite(token);
    await logout();
    setError('');
  };

  if (status === 'loading') return <LoadingScreen label="Opening the invitation…" />;

  return (
    <div className="flex min-h-screen flex-col">
      <header className="flex items-center justify-between px-5 py-4">
        <Link to="/" className="flex items-center gap-2.5 text-lg font-bold"><BrandMark /> Sentinel AI</Link>
        <ThemeToggle />
      </header>
      <main className="mx-auto w-full max-w-lg px-6 py-16">
        {!token ? (
          <>
            <h1 className="text-2xl font-bold tracking-tight">This link is incomplete</h1>
            <p className="mt-3 text-muted">Copy the whole invitation link, including the part after #, or ask for a new one.</p>
          </>
        ) : status === 'anonymous' ? (
          <>
            <h1 className="text-2xl font-bold tracking-tight">Sign in to join the workspace</h1>
            <p className="mt-3 text-muted">Use the email address that was invited. The invitation opens again after you sign in.</p>
            <div className="mt-6 flex flex-wrap gap-2">
              <Link to="/login" className="btn btn-primary">Log in</Link>
              <Link to="/signup" className="btn">Create an account</Link>
            </div>
          </>
        ) : error ? (
          <>
            <h1 className="mb-4 text-2xl font-bold tracking-tight">You cannot join with this link</h1>
            <Notice tone="error">{error}</Notice>
            <div className="flex flex-wrap gap-2">
              <button type="button" className="btn" onClick={() => void switchAccount()}>Use another account</button>
              <Link to="/dashboard" className="btn">Open my workspace</Link>
            </div>
          </>
        ) : preview ? (
          <>
            <h1 className="text-2xl font-bold tracking-tight">Join {preview.organization_name}</h1>
            <p className="mt-3 text-muted">
              {preview.invited_by} invited {user?.email} as {preview.role === 'admin' ? 'an admin' : preview.role === 'viewer' ? 'a viewer' : 'a member'}. You keep your own workspace and can switch between them.
            </p>
            <div className="mt-6 flex flex-wrap gap-2">
              <button type="button" className="btn btn-primary" disabled={joining} onClick={() => void join()}>{joining ? 'Joining…' : 'Join workspace'}</button>
              <Link to="/dashboard" className="btn">Not now</Link>
            </div>
          </>
        ) : <h1 className="text-lg text-muted" role="status">Checking the invitation…</h1>}
      </main>
    </div>
  );
}
