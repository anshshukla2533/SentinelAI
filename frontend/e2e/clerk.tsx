/** Stands in for Clerk in browser tests. The test chooses the person through localStorage. */
import type { ReactNode } from 'react';

const KEY = 'e2e-user';
const name = localStorage.getItem(KEY);
let token: Promise<string> | undefined;

const auth = {
  isLoaded: true,
  isSignedIn: Boolean(name),
  getToken: async () => {
    if (!name) return null;
    token ??= fetch(`http://127.0.0.1:8100/e2e/token/${name}`).then((response) => response.json()).then((body) => body.token);
    return token;
  },
  signOut: async () => {
    localStorage.setItem(KEY, '');
    window.location.reload();
  },
};
const user = { user: name ? { id: name } : null };

export const ClerkProvider = ({ children }: { children: ReactNode }) => <>{children}</>;
export const useAuth = () => auth;
export const useUser = () => user;
export const SignIn = () => <p>Clerk sign-in form</p>;
export const SignUp = () => <p>Clerk sign-up form</p>;
