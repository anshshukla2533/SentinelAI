import { SignUp } from '@clerk/clerk-react';
import { Link, Navigate, useLocation } from 'react-router-dom';
import { useAuth } from '../../auth';
import { BrandMark } from '../../components/common';
import { ThemeToggle } from '../../theme';

export function SignupPage() {
  const { status } = useAuth();
  const from = (useLocation().state as { from?: { pathname: string; search: string } } | null)?.from;
  const destination = from ? `${from.pathname}${from.search}` : '/dashboard';

  if (status === 'authenticated') return <Navigate to={destination} replace />;

  return (
    <div className="flex min-h-screen flex-col">
      <header className="flex items-center justify-between px-5 py-4">
        <Link to="/" className="flex items-center gap-2.5 text-lg font-bold"><BrandMark /> Sentinel AI</Link>
        <ThemeToggle />
      </header>
      <main className="flex flex-1 items-center justify-center px-4 py-10">
        <SignUp routing="path" path="/signup" signInUrl="/login" fallbackRedirectUrl={destination} />
      </main>
    </div>
  );
}
