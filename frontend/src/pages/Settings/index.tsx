import { useEffect, useState, type FormEvent } from 'react';
import { useNavigate } from 'react-router-dom';
import { useAuth } from '../../auth';
import { Card, Field, SectionCard } from '../../components/common';
import { getCurrentOrganization, renameOrganization } from '../../services/organizations';
import type { OrganizationRecord } from '../../types';

export function SettingsPage() {
  const { user, getToken, logout } = useAuth();
  const navigate = useNavigate();

  const [organization, setOrganization] = useState<OrganizationRecord | null>(null);
  const [orgName, setOrgName] = useState('');
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [message, setMessage] = useState('');
  const [error, setError] = useState('');

  useEffect(() => {
    let active = true;
    const loadOrganization = async () => {
      try {
        const token = await getToken();
        const result = await getCurrentOrganization(token);
        if (!active) return;
        setOrganization(result);
        setOrgName(result.name);
      } catch (requestError) {
        if (active) {
          setError(
            requestError instanceof Error ? requestError.message : 'Unable to load organization',
          );
        }
      } finally {
        if (active) setLoading(false);
      }
    };
    void loadOrganization();
    return () => {
      active = false;
    };
  }, [getToken]);

  const isOwner = Boolean(user && organization && organization.id === `user_${user.id}`);

  const handleRename = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    setMessage('');
    setError('');
    setSaving(true);
    try {
      const token = await getToken();
      const updated = await renameOrganization(orgName.trim(), token);
      setOrganization(updated);
      setOrgName(updated.name);
      setMessage('Organization name updated.');
    } catch (requestError) {
      setError(
        requestError instanceof Error ? requestError.message : 'Unable to rename organization',
      );
    } finally {
      setSaving(false);
    }
  };

  const handleLogout = async () => {
    await logout();
    navigate('/', { replace: true });
  };

  return (
    <SectionCard title="Settings" subtitle="Account information, workspace details, and session controls">
      {error ? <div className="mb-4 rounded-2xl border border-red-400/20 bg-red-500/10 px-4 py-3 text-sm text-red-100">{error}</div> : null}
      {message ? <div className="mb-4 rounded-2xl border border-emerald-400/20 bg-emerald-500/10 px-4 py-3 text-sm text-emerald-100">{message}</div> : null}

      <div className="grid gap-5 xl:grid-cols-2">
        <Card title="Account" subtitle="Current signed-in user">
          <div className="space-y-4">
            <Field label="Email" value={user?.email ?? ''} readOnly />
            {user?.clerk_user_id ? <Field label="Clerk user ID" value={user.clerk_user_id} readOnly /> : null}
            <div className="text-sm text-white/55">
              Authentication is managed by Clerk. Use your account menu to change password or profile details.
            </div>
            <button
              type="button"
              onClick={() => void handleLogout()}
              className="inline-flex h-11 items-center justify-center rounded-full border border-white/10 bg-white/5 px-5 text-sm font-semibold text-white transition hover:bg-white/10"
            >
              Sign out
            </button>
          </div>
        </Card>

        <Card title="Organization" subtitle="Workspace details and name">
          {loading ? (
            <div className="text-sm text-white/55">Loading organization...</div>
          ) : organization ? (
            <form className="space-y-4" onSubmit={handleRename}>
              <Field label="Organization ID" value={organization.id} readOnly />
              <label className="block">
                <span className="mb-2 block text-sm font-semibold text-white/75">Organization name</span>
                <input
                  value={orgName}
                  onChange={(event) => setOrgName(event.target.value)}
                  disabled={!isOwner || saving}
                  maxLength={120}
                  className="w-full rounded-2xl border border-white/10 bg-white/5 px-4 py-3 text-white outline-none transition placeholder:text-white/35 focus:border-violet-300/40 focus:ring-4 focus:ring-violet-500/10 disabled:cursor-not-allowed disabled:opacity-60"
                />
              </label>
              <p className="text-sm text-white/50">
                Only organization owners/admins can rename this workspace.
              </p>
              <button
                type="submit"
                disabled={!isOwner || saving || !orgName.trim()}
                className="inline-flex h-11 items-center justify-center rounded-full bg-violet-500 px-5 text-sm font-semibold text-white transition hover:bg-violet-400 disabled:cursor-not-allowed disabled:opacity-60"
              >
                {saving ? 'Saving...' : 'Save organization name'}
              </button>
            </form>
          ) : (
            <div className="text-sm text-white/55">Organization details are not available.</div>
          )}
        </Card>
      </div>
    </SectionCard>
  );
}
