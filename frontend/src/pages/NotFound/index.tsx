import { Link } from 'react-router-dom';

export function NotFoundPage() {
  return (
    <main className="mx-auto max-w-lg px-6 py-28">
      <h1 className="text-3xl font-bold tracking-tight">Page not found</h1>
      <p className="mt-3 text-muted">The address may be mistyped, or the page may have moved.</p>
      <div className="mt-6 flex gap-2"><Link to="/dashboard" className="btn btn-primary">Open workspace</Link><Link to="/" className="btn">Go home</Link></div>
    </main>
  );
}
