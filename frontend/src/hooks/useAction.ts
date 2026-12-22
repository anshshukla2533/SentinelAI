import { useState } from 'react';
import { useAuth } from '../auth';
import { errorMessage } from '../format';

type Feedback = { tone: 'error' | 'success'; text: string } | null;

/** Runs a mutation with one busy flag and one feedback message per section. */
export function useAction() {
  const { getToken } = useAuth();
  const [busy, setBusy] = useState(false);
  const [feedback, setFeedback] = useState<Feedback>(null);
  const run = async (action: (token: string | null) => Promise<Feedback>) => {
    setBusy(true);
    setFeedback(null);
    try {
      setFeedback(await action(await getToken()));
    } catch (error) {
      setFeedback({ tone: 'error', text: errorMessage(error, 'Something went wrong. Try again.') });
    } finally {
      setBusy(false);
    }
  };
  return { busy, feedback, run };
}
