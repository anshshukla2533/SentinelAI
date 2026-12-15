import type { ReactNode } from 'react';
import { useEffect, useMemo, useState } from 'react';
import { Activity, BarChart3, Bell, FileText, LayoutDashboard, Monitor, PlusCircle, Settings, Search } from 'lucide-react';
import { Link, NavLink, Outlet, useLocation, useNavigate } from 'react-router-dom';
import { useAuth } from '../../auth';
import { apiRequest } from '../../api';
import { BrandMark } from '../common';
import { ThemeToggle } from '../../theme';
import type { IncidentRecord, LogRecord, MachineRecord } from '../../types';
import { useWorkspaceFilter } from '../../workspaceFilter';

type SearchResult = {
  id: string;
  title: string;
  detail: string;
  to: string;
};

export function TopBar() {
  const { user, logout, getToken } = useAuth();
  const location = useLocation();
  const navigate = useNavigate();
  const { selectedMachineId, setSelectedMachineId } = useWorkspaceFilter();
  const [query, setQuery] = useState('');
  const [results, setResults] = useState<SearchResult[]>([]);
  const [searching, setSearching] = useState(false);
  const [machines, setMachines] = useState<MachineRecord[]>([]);

  const title = useMemo(() => {
    if (location.pathname.endsWith('/devices')) return 'Devices';
    if (location.pathname.endsWith('/monitoring')) return 'Monitoring';
    if (location.pathname.endsWith('/logs')) return 'Logs';
    if (location.pathname.endsWith('/alerts')) return 'Alerts';
    if (location.pathname.endsWith('/reports')) return 'Reports';
    if (location.pathname.endsWith('/settings')) return 'Settings';
    if (location.pathname.endsWith('/add-system')) return 'Add System';
    return 'Dashboard';
  }, [location.pathname]);

  useEffect(() => {
    let active = true;
    const loadMachines = async () => {
      try {
        const token = await getToken();
        const result = await apiRequest<MachineRecord[]>('/machines', { authToken: token });
        if (active) setMachines(result);
      } catch {
        if (active) setMachines([]);
      }
    };
    void loadMachines();
    const intervalId = window.setInterval(() => {
      if (!document.hidden) void loadMachines();
    }, 30000);
    const handleVisibilityChange = () => {
      if (!document.hidden) void loadMachines();
    };
    document.addEventListener('visibilitychange', handleVisibilityChange);
    return () => {
      active = false;
      window.clearInterval(intervalId);
      document.removeEventListener('visibilitychange', handleVisibilityChange);
    };
  }, [getToken, location.pathname]);

  useEffect(() => {
    let active = true;
    const search = async () => {
      const term = query.trim().toLowerCase();
      if (term.length < 2) {
        setResults([]);
        return;
      }

      setSearching(true);
      try {
        const token = await getToken();
        const [machines, logs, incidents] = await Promise.all([
          apiRequest<MachineRecord[]>('/machines', { authToken: token }),
          apiRequest<LogRecord[]>('/logs?limit=100', { authToken: token }),
          apiRequest<IncidentRecord[]>('/incidents?limit=100', { authToken: token }),
        ]);
        if (!active) return;
        const matches: SearchResult[] = [
          ...machines.filter((item) => `${item.name} ${item.hostname}`.toLowerCase().includes(term)).map((item) => ({ id: `machine-${item.id}`, title: item.name, detail: `Device · ${item.hostname}`, to: '/dashboard/devices' })),
          ...logs.filter((item) => `${item.service_name} ${item.hostname ?? ''} ${item.message}`.toLowerCase().includes(term)).map((item) => ({ id: `log-${item.id}`, title: item.message, detail: `Log · ${item.service_name}`, to: '/dashboard/logs' })),
          ...incidents.filter((item) => `${item.title} ${item.service_name} ${item.severity}`.toLowerCase().includes(term)).map((item) => ({ id: `incident-${item.id}`, title: item.title, detail: `Alert · ${item.severity}`, to: '/dashboard/alerts' })),
        ];
        setResults(matches.slice(0, 8));
      } catch {
        if (active) setResults([]);
      } finally {
        if (active) setSearching(false);
      }
    };

    const timeoutId = window.setTimeout(() => void search(), 250);
    return () => {
      active = false;
      window.clearTimeout(timeoutId);
    };
  }, [getToken, query]);

  return (
    <header className="sticky top-0 z-20 border-b border-white/10 bg-[#050816]/85 backdrop-blur-xl">
      <div className="flex items-center gap-4 px-4 py-4 sm:px-6 xl:px-7">
        <div className="hidden xl:block">
          <div className="text-3xl font-black tracking-tight">{title}</div>
        </div>
        <div className="ml-auto flex flex-1 items-center justify-end gap-3">
          <div className="hidden md:block">
            <label htmlFor="machine-filter" className="sr-only">Filter by machine</label>
            <select
              id="machine-filter"
              value={selectedMachineId}
              onChange={(event) => setSelectedMachineId(event.target.value)}
              className="h-11 max-w-[13rem] rounded-2xl border border-white/10 bg-white/5 px-3 text-sm text-white outline-none focus:border-violet-300/40"
            >
              <option value="">All machines</option>
              {machines.map((machine) => (
                <option key={machine.id} value={machine.id}>
                  {machine.name} ({machine.hostname})
                </option>
              ))}
            </select>
          </div>
          <div className="relative hidden w-full max-w-xl lg:block">
            <div className="flex items-center gap-2 rounded-2xl border border-white/10 bg-white/5 px-4 py-3 text-sm text-white/55">
            <Search className="h-4 w-4" />
              <input
                value={query}
                onChange={(event) => setQuery(event.target.value)}
                className="w-full bg-transparent text-sm text-white outline-none placeholder:text-white/45"
                placeholder="Search devices, logs, alerts..."
                aria-label="Search devices, logs, alerts"
              />
            </div>
            {query.trim().length >= 2 ? (
              <div className="absolute left-0 right-0 top-full z-50 mt-2 overflow-hidden rounded-2xl border border-white/10 bg-[#0b1224] shadow-2xl shadow-black/40">
                {searching ? <div className="px-4 py-3 text-sm text-white/55">Searching workspace...</div> : null}
                {!searching && results.length === 0 ? <div className="px-4 py-3 text-sm text-white/55">No matching devices, logs, or alerts.</div> : null}
                {!searching ? results.map((result) => (
                  <Link key={result.id} to={result.to} onClick={() => setQuery('')} className="block border-b border-white/5 px-4 py-3 transition last:border-0 hover:bg-white/10">
                    <div className="truncate text-sm font-semibold text-white">{result.title}</div>
                    <div className="mt-1 text-xs text-white/45">{result.detail}</div>
                  </Link>
                )) : null}
              </div>
            ) : null}
          </div>
          <button type="button" className="inline-flex h-11 w-11 items-center justify-center rounded-full border border-white/10 bg-white/5 text-white/80">
            <Bell className="h-4 w-4" />
          </button>
          <button type="button" className="inline-flex h-11 w-11 items-center justify-center rounded-full border border-white/10 bg-white/5 text-white/80">
            <Settings className="h-4 w-4" />
          </button>
          <ThemeToggle />
          <button
            type="button"
            onClick={async () => {
              await logout();
              navigate('/', { replace: true });
            }}
            className="inline-flex h-11 items-center gap-2 rounded-full border border-white/10 bg-white/5 px-4 text-sm font-semibold text-white transition hover:bg-white/10"
          >
            <span className="flex h-8 w-8 items-center justify-center rounded-full bg-gradient-to-br from-violet-500 to-fuchsia-500 text-sm font-black">
              {user?.email?.slice(0, 1).toUpperCase() ?? 'A'}
            </span>
            {user?.email ?? 'Admin'}
          </button>
        </div>
      </div>

      <div className="xl:hidden">
        <div className="flex gap-2 overflow-x-auto px-4 pb-4">
          <MobileTab to="/dashboard" label="Dashboard" />
          <MobileTab to="/dashboard/add-system" label="Add System" />
          <MobileTab to="/dashboard/devices" label="Devices" />
          <MobileTab to="/dashboard/monitoring" label="Monitoring" />
          <MobileTab to="/dashboard/logs" label="Logs" />
          <MobileTab to="/dashboard/alerts" label="Alerts" />
          <MobileTab to="/dashboard/reports" label="Reports" />
          <MobileTab to="/dashboard/settings" label="Settings" />
        </div>
      </div>
    </header>
  );
}

export function MobileTab({ to, label }: { to: string; label: string }) {
  return (
    <Link to={to} className="whitespace-nowrap rounded-full border border-white/10 bg-white/5 px-4 py-2 text-sm font-semibold text-white/70">
      {label}
    </Link>
  );
}

export function SidebarLink({ to, icon, label, end }: { to: string; icon: ReactNode; label: string; end?: boolean }) {
  return (
    <NavLink
      to={to}
      end={end}
      className={({ isActive }) =>
        [
          'mb-2 flex items-center gap-3 rounded-2xl px-4 py-3 text-sm font-semibold transition',
          isActive ? 'bg-gradient-to-r from-violet-500/30 to-fuchsia-500/20 text-white shadow-lg shadow-violet-950/20' : 'text-white/68 hover:bg-white/5 hover:text-white',
        ].join(' ')
      }
    >
      <span className="flex h-8 w-8 items-center justify-center rounded-xl bg-white/5 text-white/80">{icon}</span>
      {label}
    </NavLink>
  );
}

export function DashboardLayout() {
  const { user, logout } = useAuth();
  const navigate = useNavigate();

  return (
    <div className="min-h-screen bg-[#050816] text-white">
      <div className="fixed inset-y-0 left-0 hidden w-[18rem] border-r border-white/10 bg-[#081020] xl:flex xl:flex-col">
        <div className="flex items-center gap-3 border-b border-white/10 px-5 py-5">
          <BrandMark />
          <div>
            <div className="text-xl font-black">Sentinel AI</div>
            <div className="text-xs uppercase tracking-[0.3em] text-white/45">Infrastructure Monitoring</div>
          </div>
        </div>

        <div className="flex-1 px-3 py-4">
          <SidebarLink to="/dashboard" icon={<LayoutDashboard className="h-4 w-4" />} label="Dashboard" end />
          <SidebarLink to="/dashboard/add-system" icon={<PlusCircle className="h-4 w-4" />} label="Add System" />
          <SidebarLink to="/dashboard/devices" icon={<Monitor className="h-4 w-4" />} label="Devices" />
          <SidebarLink to="/dashboard/monitoring" icon={<Activity className="h-4 w-4" />} label="Monitoring" />
          <SidebarLink to="/dashboard/logs" icon={<FileText className="h-4 w-4" />} label="Logs" />
          <SidebarLink to="/dashboard/alerts" icon={<Bell className="h-4 w-4" />} label="Alerts" />
          <SidebarLink to="/dashboard/reports" icon={<BarChart3 className="h-4 w-4" />} label="Reports" />
        </div>

        <div className="border-t border-white/10 p-4">
          <div className="rounded-2xl border border-white/10 bg-white/5 p-4">
            <div className="text-sm font-semibold">{user?.email ?? 'Admin'}</div>
          </div>
          <button
            type="button"
            onClick={async () => {
              await logout();
              navigate('/', { replace: true });
            }}
            className="mt-3 inline-flex h-11 w-full items-center justify-center rounded-full border border-white/10 bg-white/5 text-sm font-semibold text-white transition hover:bg-white/10"
          >
            Sign out
          </button>
        </div>
      </div>

      <div className="xl:pl-[18rem]">
        <TopBar />
        <main className="px-4 py-5 sm:px-6 xl:px-7">
          <div className="mx-auto max-w-[1420px]">
            <Outlet />
          </div>
        </main>
      </div>
    </div>
  );
}

