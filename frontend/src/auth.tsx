import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from 'react';
import { useAuth as useClerkAuth, useUser as useClerkUser } from '@clerk/clerk-react';
import { apiRequest } from './api';

export type AuthUser = {
  id: string;
  email: string;
  registration_token: string;
  created_at?: string;
};

type AuthContextValue = {
  user: AuthUser | null;
  isLoaded: boolean;
  isSignedIn: boolean;
  status: 'loading' | 'authenticated' | 'anonymous';
  getToken: () => Promise<string | null>;
  logout: () => Promise<void>;
  refreshUser: () => Promise<AuthUser | null>;
};

const AuthContext = createContext<AuthContextValue | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const {
    isLoaded: clerkLoaded,
    isSignedIn: clerkSignedIn,
    getToken: getClerkToken,
    signOut,
  } = useClerkAuth();
  const { user: clerkUser } = useClerkUser();

  const [user, setUser] = useState<AuthUser | null>(null);
  const [profileLoaded, setProfileLoaded] = useState(false);

  const getToken = useCallback(async () => {
    if (!clerkSignedIn) {
      return null;
    }
    return getClerkToken();
  }, [clerkSignedIn, getClerkToken]);

  const loadProfile = useCallback(async () => {
    if (!clerkLoaded) {
      return;
    }

    if (!clerkSignedIn) {
      setUser(null);
      setProfileLoaded(true);
      return;
    }

    setProfileLoaded(false);
    try {
      const token = await getClerkToken();
      if (!token) {
        setUser(null);
        return;
      }
      const profile = await apiRequest<AuthUser>('/me', { authToken: token });
      setUser(profile);
    } catch (error) {
      console.error('Unable to load user profile', error);
      setUser(null);
    } finally {
      setProfileLoaded(true);
    }
  }, [clerkLoaded, clerkSignedIn, getClerkToken]);

  useEffect(() => {
    void loadProfile();
  }, [loadProfile, clerkUser?.id]);

  const logout = useCallback(async () => {
    try {
      await apiRequest('/auth/logout', { method: 'POST' });
    } catch {
      // Ignore logout errors; Clerk sign-out below is what matters.
    }
    await signOut();
    setUser(null);
  }, [signOut]);

  const refreshUser = useCallback(async () => {
    await loadProfile();
    return user;
  }, [loadProfile, user]);

  const isLoaded = clerkLoaded && profileLoaded;
  const isSignedIn = Boolean(clerkSignedIn && user);

  const value = useMemo<AuthContextValue>(() => ({
    user,
    isLoaded,
    isSignedIn,
    status: !isLoaded ? 'loading' : isSignedIn ? 'authenticated' : 'anonymous',
    getToken,
    logout,
    refreshUser,
  }), [getToken, isLoaded, isSignedIn, logout, refreshUser, user]);

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth() {
  const context = useContext(AuthContext);
  if (!context) {
    throw new Error('useAuth must be used inside AuthProvider');
  }
  return context;
}
