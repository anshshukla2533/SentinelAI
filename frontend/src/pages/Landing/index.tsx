import { Link } from 'react-router-dom';
import { BrandMark } from '../../components/common';
import { ThemeToggle } from '../../theme';

// Example data for the illustration: a healthy hour, a rise, silence, then recovery.
const EXAMPLE = Array.from({ length: 60 }, (_, minute) => {
  if (minute >= 37 && minute < 48) return null;
  const wave = 34 + 9 * Math.sin(minute / 3) + 5 * Math.sin(minute * 1.7);
  return minute >= 28 && minute < 37 ? wave + (minute - 27) * 6 : wave;
});

const WATCHES = [
  ['A machine goes quiet', 'No telemetry for 90 seconds opens an incident. It closes when the agent returns.'],
  ['A process or container stops', 'Name the ones you care about. The agent checks them every 10 seconds.'],
  ['A resource is running out', 'CPU, memory, and disk trends are extended forward to estimate when they reach 95%.'],
  ['Errors start piling up', 'Error and critical logs raise the risk score of the service that wrote them.'],
];

function QuietHour() {
  return (
    <figure>
      <div className="flex h-40 items-end gap-[2px] sm:h-56 sm:gap-1" role="img" aria-label="Example: one hour of heartbeats from a server, with an eleven minute gap where it stopped reporting">
        {EXAMPLE.map((value, minute) => (
          <span key={minute} className={`flex-1 rounded-sm ${value === null ? 'bg-[#ff8080]' : 'bg-rail-ink/85'}`} style={{ height: value === null ? '4px' : `${value}%` }} />
        ))}
      </div>
      <figcaption className="mt-4 grid gap-x-8 gap-y-3 border-t border-rail-ink/20 pt-4 text-sm text-rail-muted sm:grid-cols-3">
        <span><strong className="block text-rail-ink">09:28</strong> CPU starts climbing on web-01</span>
        <span><strong className="block text-[#ff9c9c]">09:37</strong> Heartbeats stop. An incident opens and your channel gets one message.</span>
        <span><strong className="block text-rail-ink">09:48</strong> The agent is back. The incident resolves itself.</span>
      </figcaption>
      <p className="mt-3 text-[0.8125rem] text-rail-muted">Example data</p>
    </figure>
  );
}

export function LandingPage() {
  return (
    <div>
      <div className="on-rail bg-rail text-rail-ink">
        <header className="mx-auto flex max-w-6xl items-center justify-between gap-4 px-5 py-4">
          <Link to="/" className="flex items-center gap-2.5 text-lg font-bold"><BrandMark /> Sentinel AI</Link>
          <nav aria-label="Main" className="flex items-center gap-1 text-sm font-semibold">
            <Link to="/docs" className="hidden rounded-md px-3 py-2.5 hover:bg-rail-ink/10 sm:block">Docs</Link>
            <Link to="/login" className="rounded-md px-3 py-2.5 hover:bg-rail-ink/10">Log in</Link>
            <ThemeToggle className="inline-flex h-10 w-10 items-center justify-center rounded-md hover:bg-rail-ink/10" />
          </nav>
        </header>
      </div>

      <main>
        <div className="on-rail bg-rail text-rail-ink"><section className="mx-auto max-w-6xl px-5 pb-16 pt-12 sm:pt-20">
          <h1 className="max-w-[17ch] text-[2.6rem] font-bold leading-[1.04] tracking-[-0.03em] sm:text-6xl">Know when a machine goes quiet.</h1>
          <p className="mt-6 max-w-[56ch] text-lg leading-8 text-rail-muted">Sentinel AI is small, self-hosted monitoring. One Python agent per machine sends metrics, logs, and service health. You get one clear message when something breaks, and one when it recovers.</p>
          <div className="mt-8 flex flex-wrap gap-3">
            <Link to="/signup" className="btn min-h-[3rem] border-rail-ink bg-rail-ink px-5 text-base text-[#14204a] hover:bg-white">Monitor a machine</Link>
            <Link to="/docs" className="btn min-h-[3rem] border-rail-ink/40 bg-transparent px-5 text-base text-rail-ink hover:bg-rail-ink/10">Read the docs</Link>
          </div>
          <div className="mt-16"><QuietHour /></div>
        </section></div>

        <section className="mx-auto grid max-w-6xl gap-x-16 gap-y-10 px-5 py-20 lg:grid-cols-[20rem_1fr]">
          <h2 className="text-3xl font-bold leading-tight tracking-tight">Four things it watches for</h2>
          <dl className="divide-y divide-line border-y border-line">
            {WATCHES.map(([title, text]) => (
              <div key={title} className="grid gap-x-8 gap-y-1 py-5 sm:grid-cols-[15rem_1fr]"><dt className="font-semibold">{title}</dt><dd className="max-w-[55ch] text-muted">{text}</dd></div>
            ))}
          </dl>
        </section>

        <section className="bg-sunken">
          <div className="mx-auto grid max-w-6xl gap-12 px-5 py-20 lg:grid-cols-2 lg:gap-20">
            <div>
              <h2 className="text-3xl font-bold leading-tight tracking-tight">Scores you can argue with</h2>
              <p className="mt-4 max-w-[58ch] leading-7 text-muted">Risk reports use fixed rules, not a model you have to trust. Each one lists the exact signals that raised the score, what may fail next, and what to do first.</p>
            </div>
            <div>
              <h2 className="text-3xl font-bold leading-tight tracking-tight">Your data stays with you</h2>
              <p className="mt-4 max-w-[58ch] leading-7 text-muted">Run the backend on your own server with PostgreSQL or SQLite. Each machine has its own code, stored only as a hash, that you can replace or revoke at any time.</p>
            </div>
          </div>
        </section>

        <section className="mx-auto flex max-w-6xl flex-wrap items-center justify-between gap-6 px-5 py-16">
          <h2 className="max-w-[24ch] text-3xl font-bold leading-tight tracking-tight">Register a machine, run the agent, see the first heartbeat.</h2>
          <Link to="/signup" className="btn btn-primary min-h-[3rem] px-5 text-base">Monitor a machine</Link>
        </section>
      </main>

      <footer className="border-t border-line">
        <div className="mx-auto flex max-w-6xl flex-wrap items-center justify-between gap-4 px-5 py-6 text-sm text-muted">
          <span>© 2026 Sentinel AI</span>
          <nav aria-label="Footer" className="flex gap-5"><Link to="/docs" className="py-2 hover:text-ink">Docs</Link><Link to="/login" className="py-2 hover:text-ink">Log in</Link><Link to="/signup" className="py-2 hover:text-ink">Sign up</Link></nav>
        </div>
      </footer>
    </div>
  );
}
