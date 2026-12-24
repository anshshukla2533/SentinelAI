import { Activity, ArrowUpRight, BellRing, Check, Cpu, Gauge, ShieldCheck } from 'lucide-react';
import { Link } from 'react-router-dom';
import { BrandMark } from '../../components/common';
import './landing.css';

// Example data for the illustration: a healthy hour, a rise, silence, then recovery.
const EXAMPLE = Array.from({ length: 60 }, (_, minute) => {
  if (minute >= 37 && minute < 48) return null;
  const wave = 34 + 9 * Math.sin(minute / 3) + 5 * Math.sin(minute * 1.7);
  return minute >= 28 && minute < 37 ? wave + (minute - 27) * 6 : wave;
});

const WATCHES = [
  { icon: BellRing, title: 'A machine goes quiet', text: 'No telemetry for 90 seconds opens an incident. It closes when the agent returns.', tone: 'mint' },
  { icon: Activity, title: 'A process or container stops', text: 'Name the ones you care about. The agent checks them every 10 seconds.', tone: 'blue' },
  { icon: Gauge, title: 'A resource is running out', text: 'CPU, memory, and disk trends are extended forward to estimate when they reach 95%.', tone: 'aqua' },
  { icon: ShieldCheck, title: 'Errors start piling up', text: 'Error and critical logs raise the risk score of the service that wrote them.', tone: 'green' },
];

function QuietHour() {
  return (
    <figure className="landing-heartbeat">
      <div className="landing-chart" role="img" aria-label="Example: one hour of heartbeats from a server, with an eleven minute gap where it stopped reporting">
        {EXAMPLE.map((value, minute) => (
          <span key={minute} className={value === null ? 'landing-chart-missed' : 'landing-chart-live'} style={{ height: value === null ? '4px' : `${value}%` }} />
        ))}
      </div>
      <figcaption className="landing-chart-caption">
        <span><strong>09:28</strong>CPU starts climbing on web-01</span>
        <span className="landing-chart-warning"><strong>09:37</strong>Heartbeats stop. An incident opens.</span>
        <span><strong>09:48</strong>The agent is back. The incident resolves.</span>
      </figcaption>
    </figure>
  );
}

function DashboardPreview() {
  return (
    <div className="landing-preview-wrap" aria-label="Illustrative Sentinel dashboard preview">
      <div className="landing-float-card landing-float-left">
        <span className="landing-float-icon"><Cpu aria-hidden="true" /></span>
        <span><small>Machine health</small><strong>99.4%</strong><em><i /> All systems steady</em></span>
      </div>
      <div className="landing-float-card landing-float-right">
        <span className="landing-float-icon landing-float-alert"><BellRing aria-hidden="true" /></span>
        <span><small>Incident detection</small><strong>One clear signal</strong><em><i /> Alerts when it matters</em></span>
      </div>

      <div className="landing-dashboard">
        <div className="landing-dashboard-top">
          <div className="landing-mini-brand"><BrandMark className="h-5 w-5" /><strong>Sentinel AI</strong></div>
          <div className="landing-preview-tabs"><span className="active">Overview</span><span>Machines</span><span>Metrics</span><span>Incidents</span></div>
          <span className="landing-preview-user"><i /> Workspace</span>
        </div>
        <div className="landing-dashboard-heading"><div><small>YOUR INFRASTRUCTURE</small><h2>Everything looks steady.</h2></div><span className="landing-live"><i /> Live overview</span></div>
        <div className="landing-stat-grid">
          <div className="landing-stat"><span><Cpu /> Machines reporting</span><strong>08 <small>online</small></strong><em>All agents connected</em></div>
          <div className="landing-stat"><span><Activity /> Services healthy</span><strong>24 <small>of 25</small></strong><em className="landing-teal-text">96% service health</em></div>
          <div className="landing-stat"><span><BellRing /> Open incidents</span><strong>01 <small>to review</small></strong><em>One clear next step</em></div>
        </div>
        <div className="landing-dashboard-lower">
          <div className="landing-chart-card">
            <div className="landing-chart-heading"><div><small>HEARTBEAT HISTORY</small><strong>web-01 <span>· example data</span></strong></div><span className="landing-chart-range">Last hour⌄</span></div>
            <QuietHour />
          </div>
          <div className="landing-health-card">
            <div className="landing-health-ring"><span><strong>98.2</strong><small>%</small><em>Healthy</em></span></div>
            <strong>System health</strong><span className="landing-health-copy">Metrics, services, and agent check-ins in one place.</span>
            <div className="landing-health-status"><i /> Running well</div>
          </div>
        </div>
      </div>
      <span className="landing-preview-note"><Check aria-hidden="true" /> Example dashboard preview</span>
    </div>
  );
}

export function LandingPage() {
  return (
    <div className="landing-page">
      <div className="landing-sky-glow" aria-hidden="true" />
      <header className="landing-nav-wrap">
        <nav className="landing-nav" aria-label="Main">
          <Link to="/" className="landing-brand"><span className="landing-brand-mark"><BrandMark className="h-7 w-7" /></span><span>Sentinel <b>AI</b></span></Link>
          <div className="landing-nav-links">
            <Link to="/docs">Docs</Link>
            <Link to="/login">Log in</Link>
            <Link to="/signup" className="landing-nav-cta">Start monitoring <ArrowUpRight aria-hidden="true" /></Link>
          </div>
        </nav>
      </header>

      <main>
        <section className="landing-hero">
          <div className="landing-hero-copy">
            <span className="landing-eyebrow"><i /> Self-hosted monitoring, made clear</span>
            <h1>Know when a machine <em>goes quiet.</em></h1>
            <p>Sentinel AI is small, self-hosted monitoring. One Python agent per machine sends metrics, logs, and service health. You get one clear message when something breaks, and one when it recovers.</p>
            <div className="landing-hero-actions">
              <Link to="/signup" className="landing-button landing-button-primary">Monitor a machine <ArrowUpRight aria-hidden="true" /></Link>
              <Link to="/docs" className="landing-button landing-button-secondary">Read the docs</Link>
            </div>
            <div className="landing-hero-proof"><span><Check /> Self-hosted</span><span><Check /> No noisy alerts</span><span><Check /> Clear recovery signals</span></div>
          </div>
          <DashboardPreview />
        </section>

        <section className="landing-watch-section" id="features">
          <div className="landing-section-heading"><span className="landing-eyebrow"><i /> What Sentinel watches</span><h2>Stay ahead of the quiet problems.</h2><p>One small agent keeps an eye on the signals that tell you when something needs attention.</p></div>
          <div className="landing-watch-grid">
            {WATCHES.map(({ icon: Icon, title, text, tone }, index) => (
              <article key={title} className="landing-watch-card">
                <div className={`landing-watch-icon ${tone}`}><Icon aria-hidden="true" /></div>
                <span className="landing-card-number">0{index + 1}</span>
                <h3>{title}</h3><p>{text}</p>
              </article>
            ))}
          </div>
        </section>

        <section className="landing-value-section">
          <article className="landing-value-card landing-value-featured"><span className="landing-value-icon"><Gauge aria-hidden="true" /></span><span className="landing-eyebrow">Useful context, no mystery score</span><h2>Scores you can argue with.</h2><p>Risk reports use fixed rules, not a model you have to trust. Each one lists the exact signals that raised the score, what may fail next, and what to do first.</p><div className="landing-value-line"><i /><span>Every signal is visible and explainable</span></div></article>
          <article className="landing-value-card landing-value-data"><span className="landing-value-icon"><ShieldCheck aria-hidden="true" /></span><span className="landing-eyebrow">Your infrastructure, your rules</span><h2>Your data stays with you.</h2><p>Run the backend on your own server with PostgreSQL or SQLite. Each machine has its own code, stored only as a hash, that you can replace or revoke at any time.</p><div className="landing-value-line"><i /><span>Self-host with SQLite or PostgreSQL</span></div></article>
        </section>

        <section className="landing-cta-section"><div className="landing-cta-card"><div><span className="landing-eyebrow"><i /> Get started in minutes</span><h2>Register a machine, run the agent, see the first heartbeat.</h2></div><Link to="/signup" className="landing-button landing-button-light">Monitor a machine <ArrowUpRight aria-hidden="true" /></Link><span className="landing-cta-orb landing-cta-orb-one" /><span className="landing-cta-orb landing-cta-orb-two" /></div></section>
      </main>

      <footer className="landing-footer"><Link to="/" className="landing-footer-brand"><BrandMark className="h-6 w-6" /> Sentinel AI</Link><span>© 2026 Sentinel AI</span><nav aria-label="Footer"><Link to="/docs">Docs</Link><Link to="/login">Log in</Link><Link to="/signup">Sign up</Link></nav></footer>
    </div>
  );
}
