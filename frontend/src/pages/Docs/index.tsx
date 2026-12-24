import { useEffect, type ReactNode } from 'react';
import { Link, useLocation } from 'react-router-dom';
import { API_BASE_URL } from '../../api';
import { BrandMark, CodeBlock } from '../../components/common';
import { ThemeToggle } from '../../theme';

const SECTIONS = [
  ['getting-started', 'Getting started'],
  ['agent', 'Run the agent'],
  ['telemetry', 'What is collected'],
  ['incidents', 'Incidents'],
  ['uptime', 'Uptime and status page'],
  ['notifications', 'Notifications'],
  ['teams', 'Teams'],
  ['api', 'API reference'],
  ['troubleshooting', 'Troubleshooting'],
];

const ENDPOINTS = [
  ['POST', '/metrics', 'Send one metric sample', 'Machine code'],
  ['POST', '/services/health', 'Report whether a service is running', 'Machine code'],
  ['POST', '/logs', 'Send one log entry', 'Machine code'],
  ['POST', '/analysis/run', 'Run the risk rules for a service', 'Machine code'],
  ['GET', '/machines', 'List machines with connection status', 'Session'],
  ['GET', '/metrics/history', 'Averages and peaks over time', 'Session'],
  ['PUT', '/services/{id}/limits', 'Change alert limits', 'Session'],
  ['GET', '/logs', 'Search logs by text, level, service, or time', 'Session'],
  ['GET', '/incidents', 'List incidents', 'Session'],
  ['GET', '/incidents/{id}/context', 'Timeline, metrics, and logs around an incident', 'Session'],
  ['GET', '/incidents/{id}/export', 'An incident as a Markdown report', 'Session'],
  ['GET', '/services/{id}/uptime', 'Uptime and response times', 'Session'],
  ['GET', '/reports', 'List risk reports', 'Session'],
  ['PUT', '/incidents/{id}/assignee', 'Assign an incident', 'Session'],
  ['GET', '/organizations', 'List your workspaces', 'Session'],
  ['GET', '/public/status/{address}', 'A published status page', 'None'],
  ['GET', '/health', 'Is the process alive', 'None'],
  ['GET', '/ready', 'Can it reach the database', 'None'],
];

function Section({ id, children }: { id: string; children: ReactNode }) {
  const title = SECTIONS.find(([key]) => key === id)?.[1];
  return (
    <section id={id} className="scroll-mt-24 border-t border-line py-10">
      <h2 className="text-2xl font-bold tracking-tight">{title}</h2>
      <div className="mt-4 space-y-4 leading-7 [&_code]:font-mono [&_code]:text-[0.9em] [&_p_code]:break-words [&_li_code]:break-words [&_p]:max-w-[70ch] [&_ul]:max-w-[70ch]">{children}</div>
    </section>
  );
}

export function DocsPage() {
  const { hash } = useLocation();
  useEffect(() => {
    if (hash) document.getElementById(hash.slice(1))?.scrollIntoView();
  }, [hash]);

  return (
    <div>
      <header className="sticky top-0 z-20 border-b border-line bg-ground">
        <div className="mx-auto flex max-w-6xl items-center justify-between gap-4 px-5 py-3">
          <Link to="/" className="flex items-center gap-2.5 text-lg font-bold"><BrandMark /> Sentinel AI</Link>
          <div className="flex items-center gap-2"><ThemeToggle /><Link to="/dashboard" className="btn">Workspace</Link></div>
        </div>
      </header>
      <div className="mx-auto grid max-w-6xl grid-cols-[minmax(0,1fr)] gap-12 px-5 lg:grid-cols-[13rem_minmax(0,1fr)]">
        <nav aria-label="Documentation" className="hidden lg:block">
          <ul className="sticky top-24 space-y-0.5 pt-12 text-sm">
            {SECTIONS.map(([id, title]) => <li key={id}><a href={`#${id}`} className="block rounded-md px-3 py-2 font-semibold text-muted hover:bg-sunken hover:text-ink">{title}</a></li>)}
          </ul>
        </nav>
        <main className="min-w-0 pb-20 pt-12">
          <h1 className="text-4xl font-bold tracking-tight">Documentation</h1>
          <p className="mb-10 mt-3 max-w-[60ch] text-lg text-muted">Connect a machine, understand what is recorded, and decide who hears about problems.</p>

          <Section id="getting-started">
            <ol className="max-w-[70ch] list-decimal space-y-2 pl-5">
              <li>Create an account and open your workspace.</li>
              <li>Choose <strong>Add machine</strong> and enter its name and hostname.</li>
              <li>Copy the commands shown and run them on that machine. The page confirms when the first data arrives.</li>
            </ol>
          </Section>

          <Section id="agent">
            <p>The agent is one Python file. It identifies itself with a machine code, which is shown once when you register the machine.</p>
            <CodeBlock label="PowerShell" code={`$env:SENTINEL_API_BASE_URL="${API_BASE_URL}"\n$env:SENTINEL_MACHINE_CODE="paste-machine-code-here"\npython agent.py --check\npython agent.py`} />
            <CodeBlock label="Linux / macOS" code={`export SENTINEL_API_BASE_URL="${API_BASE_URL}"\nexport SENTINEL_MACHINE_CODE="paste-machine-code-here"\npython3 agent.py --check\npython3 agent.py`} />
            <p>On Linux, <code>install-agent.sh</code> can install it as a user service instead: <a className="link" href={`${API_BASE_URL}/install-agent.sh`}>download the installer</a>.</p>
            <ul className="list-disc space-y-2 pl-5">
              <li><code>SENTINEL_WATCH_PROCESSES=nginx,postgres</code> also checks those processes.</li>
              <li><code>SENTINEL_WATCH_CONTAINERS=all</code> also checks Docker containers.</li>
              <li><code>SENTINEL_CHECK_INTERVAL=10</code> sets the seconds between reports.</li>
            </ul>
            <p>Machines shows each agent's version. To update one, download <a className="link" href={`${API_BASE_URL}/downloads/agent/agent.py`}>agent.py</a> again, replace the old file, and restart it. The machine code stays the same.</p>
            <p>Lost a code? Issue a new one from Machines. The old code stops working immediately. Revoking a machine blocks it until you reactivate it.</p>
          </Section>

          <Section id="telemetry">
            <p>Each report contains CPU, memory, disk, network traffic, load average, uptime, hostname, and operating system, plus the state of any watched process or container. The agent also sends its own activity log. It does not read your application log files.</p>
            <p>By default, metrics are kept for 14 days, logs and reports for 30, and resolved incidents for 180. Cleanup runs when you schedule <code>python -m app.maintenance</code>.</p>
          </Section>

          <Section id="incidents">
            <p>An incident opens for one of these reasons, and closes when that same reason clears:</p>
            <ul className="list-disc space-y-2 pl-5">
              <li><strong>Health:</strong> a watched service is not running, or reaches its CPU or memory limit.</li>
              <li><strong>Risk:</strong> the risk score reaches 50 (warning) or 80 (critical).</li>
              <li><strong>Uptime:</strong> an address you added does not answer twice in a row, or its certificate ends within 14 days.</li>
              <li><strong>Silence:</strong> a machine sends nothing for 90 seconds. Change this with <code>SENTINEL_OFFLINE_AFTER</code> on the backend.</li>
            </ul>
            <p>CPU, memory, and disk limits start at 90%. To change them for one service, open it from Machines and edit its alert limits. A limit of 100 turns that check off, which suits machines that are meant to run at full load. You can also ignore a number of error logs, or shorten how far ahead a rising trend counts.</p>
            <p>Write a runbook on the service page. It appears in every incident and alert, and lines that start with <code>- [ ]</code> become steps to check off. Afterwards, download the incident as a report with its timeline, metrics, and logs.</p>
            <p>A machine can have a runbook too, on the Machines page. It is used when the machine stops reporting, and for its services without their own.</p>
            <p>To reuse filters on Incidents, Metrics, Logs, or Risk reports, choose <strong>Save this view</strong>. Share it to show it to everyone in the workspace.</p>
            <p>On a service page, record which other services it needs. Incidents then list what else may be affected, and related services that have problems too. Tags group services on the Machines page.</p>
            <p>If a service has a daily rhythm, turn on <strong>Also warn about unusual load</strong> there. It compares CPU and memory with the same time of day on earlier days, once it has data for 7 days.</p>
            <p>Add notes to record what you found. Before planned work, schedule maintenance in Settings to silence new incidents.</p>
          </Section>

          <Section id="uptime">
            <p>On a service page, add an address such as <code>https://example.com/health</code>, or <code>tcp://example.com:5432</code> for a port. The Sentinel server opens it every minute, so you notice outages that the agent on the machine cannot see. An HTTP status of 400 or higher counts as a failure. Redirects count as an answer and are not followed.</p>
            <p>In production, private addresses are refused unless the backend sets <code>SENTINEL_ALLOW_PRIVATE_CHECKS=true</code>. Checks pause during maintenance and do not lower the uptime.</p>
            <p>To show the status to customers, choose services under <strong>Public status page</strong> in Settings and give each a public name. Set an end date to have the page turn itself off. Visitors see only those names, their status and uptime, and notes you mark as public.</p>
          </Section>

          <Section id="notifications">
            <p>Add email, Slack, Discord, or webhook channels in Settings, then send a test. A message goes out when an incident opens, becomes more severe, or resolves. Repeated checks of the same problem do not send more messages. Failed deliveries are tried up to five times.</p>
            <p>A channel can also get a summary every 24 hours, with the incidents still open, the highest risk, and machines that stopped reporting.</p>
            <p>For alerts on your own phone or desktop, use <strong>Alerts on your devices</strong> in Settings. The backend needs <code>SENTINEL_VAPID_PRIVATE_KEY</code> for this, which <code>python -m app.webpush</code> creates. On an iPhone or iPad, add this site to the Home Screen first.</p>
            <p>Email also needs the <code>SENTINEL_SMTP_*</code> settings on the backend.</p>
          </Section>

          <Section id="teams">
            <p>Open <strong>Team</strong> to invite someone. They get a personal link that works once, for the invited email address only, and expires after 7 days. If the backend has email set up, the link is sent for you. Otherwise, send it yourself.</p>
            <ul className="list-disc space-y-2 pl-5">
              <li><strong>Viewers</strong> see everything, but change nothing.</li>
              <li><strong>Members</strong> also work on incidents, add notes, and write runbooks.</li>
              <li><strong>Admins</strong> also manage machines, notification channels, maintenance, uptime checks, and the status page, and invite members.</li>
              <li><strong>The owner</strong> also invites admins, changes roles, removes people, and renames, transfers, or deletes the workspace.</li>
            </ul>
            <p>You can belong to several workspaces and switch between them in the menu. Create more in Settings. Machines keep reporting when the person who added them leaves. Admins see recent changes under Activity on the Team page.</p>
          </Section>

          <Section id="api">
            <div className="panel overflow-x-auto" tabIndex={0}>
              <table className="data-table">
                <thead><tr><th>Method</th><th>Path</th><th>Purpose</th><th>Access</th></tr></thead>
                <tbody>{ENDPOINTS.map(([method, path, purpose, access]) => <tr key={method + path}><td className="font-mono">{method}</td><td className="whitespace-nowrap font-mono">{path}</td><td>{purpose}</td><td className="whitespace-nowrap text-muted">{access}</td></tr>)}</tbody>
              </table>
            </div>
            <p>For scripts, an admin can create an API token in Settings. Send it as <code>Authorization: Bearer …</code>. It reads machines, services, metrics, logs, incidents, and reports of one workspace, and cannot change anything.</p>
            <p>Agents send their machine code the same way. Session requests use your own workspace unless you add an <code>X-Workspace-Id</code> header. The full interactive reference is at <a className="link" href={`${API_BASE_URL}/docs`}>{API_BASE_URL}/docs</a>.</p>
          </Section>

          <Section id="troubleshooting">
            <ul className="list-disc space-y-2 pl-5">
              <li><strong>Nothing arrives:</strong> run <code>python agent.py --check</code>. It tests the address and the code separately.</li>
              <li><strong>Authentication failed (401):</strong> the code was replaced, or the machine was revoked. Issue a new code.</li>
              <li><strong>A machine keeps going offline:</strong> keep <code>SENTINEL_OFFLINE_AFTER</code> at three or more times the agent's check interval.</li>
              <li><strong>Too many requests (429):</strong> raise <code>SENTINEL_CHECK_INTERVAL</code> on the agent, or the backend rate limit.</li>
            </ul>
          </Section>
        </main>
      </div>
    </div>
  );
}
