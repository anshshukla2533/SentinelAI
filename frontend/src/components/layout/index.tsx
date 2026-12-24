import { useEffect, useRef, useState } from 'react';
import { Activity, FileText, Gauge, LogOut, Menu, Plus, ScrollText, Search, Server, Settings, Siren, Users, X } from 'lucide-react';
import { Link, NavLink, Outlet, useNavigate } from 'react-router-dom';
import { useAuth } from '../../auth';
import { relativeTime } from '../../format';
import { useApi } from '../../hooks/useApi';
import { useWorkspaceData } from '../../hooks/useWorkspaceData';
import { ThemeToggle } from '../../theme';
import type { SearchRecord } from '../../types';
import { openWorkspace, useWorkspace } from '../../workspace';
import { useWorkspaceFilter } from '../../workspaceFilter';
import { BrandMark, Notice } from '../common';

const NAV = [
  { to: '/dashboard', label: 'Overview', icon: Gauge, end: true },
  { to: '/dashboard/devices', label: 'Machines', icon: Server },
  { to: '/dashboard/monitoring', label: 'Metrics', icon: Activity },
  { to: '/dashboard/alerts', label: 'Incidents', icon: Siren },
  { to: '/dashboard/logs', label: 'Logs', icon: ScrollText },
  { to: '/dashboard/reports', label: 'Risk reports', icon: FileText },
  { to: '/dashboard/team', label: 'Team', icon: Users },
  { to: '/dashboard/settings', label: 'Settings', icon: Settings },
];

function Navigation({ onNavigate }: { onNavigate?: () => void }) {
  const { activeIncidents } = useWorkspaceData();
  return (
    <nav aria-label="Workspace" className="space-y-0.5">
      {NAV.map(({ to, label, icon: Icon, end }) => (
        <NavLink
          key={to}
          to={to}
          end={end}
          onClick={onNavigate}
          className={({ isActive }) => `flex min-h-[2.5rem] items-center gap-3 rounded-md px-3 text-sm font-semibold transition-colors ${isActive ? 'bg-rail-ink/15 text-rail-ink' : 'text-rail-muted hover:bg-rail-ink/10 hover:text-rail-ink'}`}
        >
          <Icon className="h-4 w-4" aria-hidden="true" />
          {label}
          {label === 'Incidents' && activeIncidents.length ? (
            <span className="ml-auto rounded bg-[#ff8080] px-1.5 text-[0.8125rem] font-bold text-[#0b1129]">
              {activeIncidents.length}<span className="sr-only"> active</span>
            </span>
          ) : null}
        </NavLink>
      ))}
    </nav>
  );
}

function WorkspaceSearch() {
  const inputRef = useRef<HTMLInputElement>(null);
  const [query, setQuery] = useState('');
  const [term, setTerm] = useState('');
  const { data, error, loading } = useApi<SearchRecord>(term.length >= 2 ? `/search?q=${encodeURIComponent(term)}` : null);

  useEffect(() => {
    const timeoutId = window.setTimeout(() => setTerm(query.trim()), 250);
    return () => window.clearTimeout(timeoutId);
  }, [query]);

  useEffect(() => {
    const focusSearch = (event: KeyboardEvent) => {
      if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === 'k') {
        event.preventDefault();
        inputRef.current?.focus();
      }
    };
    window.addEventListener('keydown', focusSearch);
    return () => window.removeEventListener('keydown', focusSearch);
  }, []);

  const open = query.trim().length >= 2;
  const waiting = loading || term !== query.trim();
  const results = data ? [
    ...data.machines.map((item) => ({ key: `m${item.id}`, title: item.name, detail: `Machine · ${item.hostname}`, to: '/dashboard/devices' })),
    ...data.incidents.map((item) => ({ key: `i${item.id}`, title: item.title, detail: `Incident · ${item.status}`, to: `/dashboard/alerts?id=${item.id}` })),
    ...data.logs.map((item) => ({ key: `l${item.id}`, title: item.message, detail: `Log · ${item.service_name}`, to: `/dashboard/logs?q=${encodeURIComponent(term)}` })),
  ] : [];

  return (
    <div className="relative w-full min-w-0 sm:w-auto sm:max-w-md sm:flex-1" onKeyDown={(event) => { if (event.key === 'Escape') setQuery(''); }}>
      <Search className="pointer-events-none absolute left-3 top-3 h-4 w-4 text-muted" aria-hidden="true" />
      <input ref={inputRef} type="search" value={query} onChange={(event) => setQuery(event.target.value)} className="input pl-9" placeholder="Search (Ctrl K)" aria-label="Search machines, incidents, and logs" />
      {open ? (
        <div className="absolute inset-x-0 top-full z-30 mt-1 max-h-[70vh] overflow-y-auto rounded-md border border-line bg-panel shadow-xl">
          {waiting || error || !results.length ? (
            <p role="status" className="px-4 py-3 text-sm text-muted">{waiting ? 'Searching…' : error || `Nothing matches “${term}”.`}</p>
          ) : results.map((result) => (
            <Link key={result.key} to={result.to} onClick={() => setQuery('')} className="block border-b border-line px-4 py-2.5 last:border-0 hover:bg-sunken">
              <span className="block truncate text-sm font-semibold">{result.title}</span>
              <span className="text-[0.8125rem] text-muted">{result.detail}</span>
            </Link>
          ))}
        </div>
      ) : null}
    </div>
  );
}

function WorkspaceSwitcher() {
  const { workspace, workspaces } = useWorkspace();
  if (workspaces.length < 2) return <p className="truncate px-3 text-sm text-rail-muted" title={workspace.name}>{workspace.name}</p>;
  return (
    <select
      aria-label="Workspace"
      value={workspace.id}
      onChange={(event) => openWorkspace(event.target.value)}
      className="min-h-[2.5rem] w-full truncate rounded-md border border-rail-ink/30 bg-rail px-2.5 text-sm font-semibold text-rail-ink"
    >
      {workspaces.map((item) => <option key={item.id} value={item.id}>{item.name}</option>)}
    </select>
  );
}

function MachineFilter() {
  const { selectedMachineId, setSelectedMachineId } = useWorkspaceFilter();
  const { machines } = useWorkspaceData();
  return (
    <select aria-label="Filter by machine" value={selectedMachineId} onChange={(event) => setSelectedMachineId(event.target.value)} className="input min-w-0 flex-1 sm:w-auto sm:max-w-[11rem] sm:flex-none">
      <option value="">All machines</option>
      {machines.map((machine) => <option key={machine.id} value={machine.id}>{machine.name}</option>)}
    </select>
  );
}

export function DashboardLayout() {
  const { user, logout } = useAuth();
  const { error, updatedAt } = useWorkspaceData();
  const { canManage } = useWorkspace();
  const navigate = useNavigate();
  const [menuOpen, setMenuOpen] = useState(false);

  const signOut = async () => {
    await logout();
    navigate('/', { replace: true });
  };

  const account = (
    <div className="border-t border-rail-ink/15 pt-3">
      <p className="truncate px-3 text-[0.8125rem] text-rail-muted" title={user?.email}>{user?.email}</p>
      <button type="button" onClick={() => void signOut()} className="mt-1 flex min-h-[2.5rem] w-full items-center gap-3 rounded-md px-3 text-sm font-semibold text-rail-muted hover:bg-rail-ink/10 hover:text-rail-ink">
        <LogOut className="h-4 w-4" aria-hidden="true" /> Sign out
      </button>
    </div>
  );

  return (
    <div className="min-h-screen lg:pl-60">
      <a href="#main" className="btn btn-primary fixed left-3 top-3 z-50 -translate-y-20 focus:translate-y-0">Skip to content</a>

      <aside className="on-rail fixed inset-y-0 left-0 hidden w-60 flex-col bg-rail p-3 text-rail-ink lg:flex">
        <Link to="/dashboard" className="mb-3 flex items-center gap-2.5 px-3 pt-2 text-lg font-bold"><BrandMark /> Sentinel AI</Link>
        <div className="mb-4"><WorkspaceSwitcher /></div>
        <div className="flex-1 overflow-y-auto"><Navigation /></div>
        {account}
      </aside>

      <section aria-label="App menu" className="on-rail bg-rail text-rail-ink lg:hidden">
        <div className="flex items-center justify-between px-4 py-2">
          <Link to="/dashboard" className="flex items-center gap-2 font-bold"><BrandMark className="h-6 w-6" /> Sentinel AI</Link>
          <button type="button" aria-expanded={menuOpen} aria-controls="mobile-menu" onClick={() => setMenuOpen((value) => !value)} className="inline-flex min-h-[2.75rem] items-center gap-2 rounded-md px-3 text-sm font-semibold hover:bg-rail-ink/10">
            {menuOpen ? <X className="h-5 w-5" /> : <Menu className="h-5 w-5" />} Menu
          </button>
        </div>
        {menuOpen ? <div id="mobile-menu" className="space-y-3 border-t border-rail-ink/15 p-3"><WorkspaceSwitcher /><Navigation onNavigate={() => setMenuOpen(false)} />{account}</div> : null}
      </section>

      <header className="sticky top-0 z-20 border-b border-line bg-ground">
        <div className="flex flex-wrap items-center gap-2 px-4 py-2.5 sm:px-6">
          <WorkspaceSearch />
          <div className="flex w-full items-center gap-2 sm:ml-auto sm:w-auto">
            <MachineFilter />
            <ThemeToggle />
            {canManage ? <Link to="/dashboard/add-system" className="btn btn-primary" aria-label="Add machine"><Plus className="h-4 w-4" /><span className="hidden md:inline">Add machine</span></Link> : null}
          </div>
        </div>
      </header>

      <main id="main" tabIndex={-1} className="mx-auto max-w-[90rem] px-4 py-6 outline-none sm:px-6">
        {error ? <Notice tone="error">{error}{updatedAt ? ` Showing data from ${relativeTime(new Date(updatedAt).toISOString())}.` : ''}</Notice> : null}
        <Outlet />
      </main>
    </div>
  );
}
