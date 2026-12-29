import type {
  LinksRequest,
  LinksResponse,
  PreviewRequest,
  PreviewResponse,
  SaveRequest,
  SaveResponse,
  UpdateRequest,
  UpdateResponse,
} from "../types/compose";
import type { RawGraph } from "../types/graph";
import type { RawNote } from "../types/note";
import type { SearchResponse } from "../types/search";

/** What the app expects from a client: `liveApi` (real server) and `mockApi` (demo data) both implement it. */
export interface BrainApi {
  auth: {
    hasToken(): boolean;
    /** Stores the token once the server has accepted it. Throws ApiError(401) otherwise. */
    login(token: string): Promise<void>;
    logout(): void;
    /** Called when the server rejects the token during a session. Returns the function that unsubscribes. */
    onUnauthorized(handler: (message: string) => void): () => void;
  };
  graph: {
    get(): Promise<RawGraph>;
  };
  search: {
    query(q: string): Promise<SearchResponse>;
  };
  notes: {
    get(id: string): Promise<RawNote>;
    preview(req: PreviewRequest, signal?: AbortSignal): Promise<PreviewResponse>;
    links(req: LinksRequest, signal?: AbortSignal): Promise<LinksResponse>;
    save(req: SaveRequest): Promise<SaveResponse>;
    /** Rewrites a note (same id, same writing date). */
    update(req: UpdateRequest): Promise<UpdateResponse>;
    /** Deletes a note. The real server keeps the file in a trash folder. */
    remove(id: string): Promise<void>;
  };
}
