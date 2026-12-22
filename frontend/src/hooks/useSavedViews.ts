import { createView, deleteView } from '../services/views';
import type { SharedView } from '../types';
import { useWorkspace } from '../workspace';
import { useApi } from './useApi';
import { useStored } from './useStored';

export type View = { id?: number; name: string; path: string; search: string };

/** Views of one page: private ones live in this browser, shared ones (with an id) on the server. */
export function useSavedViews(path: string) {
  const { workspace } = useWorkspace();
  const [stored, setStored] = useStored<View[]>(`sentinel-views:${workspace.id}`, []);
  const shared = useApi<SharedView[]>('/views');
  const views: View[] = [...(shared.data ?? []), ...stored].filter((view) => view.path === path);

  const save = async (view: View, share: boolean, token: string | null) => {
    if (share) {
      await createView(view, token);
      shared.refresh();
    } else {
      setStored([...stored.filter((item) => item.path !== view.path || item.name !== view.name), view]);
    }
  };
  const remove = async (view: View, token: string | null) => {
    if (view.id === undefined) {
      setStored(stored.filter((item) => item !== view));
    } else {
      await deleteView(view.id, token);
      shared.refresh();
    }
  };
  return { views, error: shared.error, save, remove };
}
