import { ClerkProvider } from '@clerk/clerk-react';
import { AppRoutes } from './routes/AppRoutes';
import { ThemeProvider } from './theme';

const publishableKey = import.meta.env.VITE_CLERK_PUBLISHABLE_KEY;

function App() {
  if (!publishableKey) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-[#050816] px-4 text-center text-white">
        <div className="max-w-md rounded-2xl border border-white/10 bg-white/[0.04] p-6">
          <h1 className="text-xl font-bold">Clerk is not configured</h1>
          <p className="mt-2 text-sm text-white/60">
            Add VITE_CLERK_PUBLISHABLE_KEY to frontend/.env.local and restart the dev server.
          </p>
        </div>
      </div>
    );
  }

  return (
    <ClerkProvider publishableKey={publishableKey}>
      <ThemeProvider>
        <AppRoutes />
      </ThemeProvider>
    </ClerkProvider>
  );
}

export default App;
