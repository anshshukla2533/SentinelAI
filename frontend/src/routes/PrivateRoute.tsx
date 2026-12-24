import type { ReactNode } from 'react';
import { Navigate, useLocation } from 'react-router-dom';
import { useAuth } from '../auth';
import { LoadingScreen } from '../components/common';
import { readPendingInvite } from '../pendingInvite';

export function PrivateRoute({ children }: { children: ReactNode }) {
  const { isLoaded: authLoaded, isSignedIn } = useAuth();
  const location = useLocation();

  if (!authLoaded) {
    return <LoadingScreen label="Checking your session..." />;
  }

  if (!isSignedIn) {
    return <Navigate to="/login" state={{ from: location }} replace />;
  }

  // Someone who signed in from an invitation link goes back to it first.
  if (readPendingInvite()) {
    return <Navigate to="/invite" replace />;
  }

  return <>{children}</>;
}