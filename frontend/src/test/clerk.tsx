// Must not import the app: the app imports this in place of Clerk.
export const session = { signedIn: true };

// Stable values, like the real Clerk hooks return between renders.
const getToken = async () => 'token';
const signOut = async () => {};
const clerkUser = { id: 'clerk_1' };

/** Pass to vi.mock('@clerk/clerk-react', ...). */
export const clerk = {
  useAuth: () => ({ isLoaded: true, isSignedIn: session.signedIn, getToken, signOut }),
  useUser: () => ({ user: session.signedIn ? clerkUser : null }),
  SignIn: () => <p>Clerk sign-in form</p>,
  SignUp: () => <p>Clerk sign-up form</p>,
};
