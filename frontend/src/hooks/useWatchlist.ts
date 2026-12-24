import { useWorkspace } from '../workspace';
import { useStored } from './useStored';

/** Services this person pinned to the overview, kept in this browser. */
export function useWatchlist() {
  const { workspace } = useWorkspace();
  const [watched, setWatched] = useStored<number[]>(`sentinel-pinned:${workspace.id}`, []);
  const toggle = (serviceId: number) => setWatched(
    watched.includes(serviceId) ? watched.filter((id) => id !== serviceId) : [...watched, serviceId],
  );
  return { watched, toggle };
}
