import { ClerkProvider } from '@clerk/clerk-react';
import { AppRoutes } from './routes/AppRoutes';
import { ThemeProvider } from './theme';

const publishableKey = import.meta.env.VITE_CLERK_PUBLISHABLE_KEY;

function App() {
  if (!publishableKey) {
    return (
      <main className="mx-auto max-w-lg px-6 py-24">
        <h1 className="text-2xl font-bold">Sign-in is not configured</h1>
        <p className="mt-3 text-muted">
          Add <code>VITE_CLERK_PUBLISHABLE_KEY</code> to <code>frontend/.env.local</code>, then restart the dev server.
        </p>
      </main>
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
