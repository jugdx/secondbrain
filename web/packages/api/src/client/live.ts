import { ApiError } from "../errors";
import type { BrainApi } from "./contract";
import { tokenStore, unauthorized } from "./token";

async function request<T>(path: string, body?: unknown, signal?: AbortSignal): Promise<T> {
  const token = tokenStore.get();
  let res: Response;
  try {
    res = await fetch(path, {
      method: body === undefined ? "GET" : "POST",
      headers: {
        Authorization: `Bearer ${token}`,
        ...(body === undefined ? {} : { "Content-Type": "application/json" }),
      },
      body: body === undefined ? undefined : JSON.stringify(body),
      signal,
    });
  } catch (e) {
    if (e instanceof DOMException && e.name === "AbortError") throw e;
    throw new ApiError(0, "The server is not answering. Check your network or VPN.");
  }

  let data: Record<string, unknown> = {};
  try {
    data = (await res.json()) as Record<string, unknown>;
  } catch {
    /* empty or non-JSON body */
  }

  if (res.status === 401) {
    const message = typeof data["error"] === "string" ? data["error"] : "Missing or wrong token.";
    throw new ApiError(401, message, data);
  }
  if (!res.ok) {
    throw new ApiError(res.status, typeof data["error"] === "string" ? data["error"] : `Error ${res.status}`, data);
  }
  return data as T;
}

/** Any 401 during a session tells the app (which asks for the token again). */
async function guarded<T>(run: () => Promise<T>): Promise<T> {
  try {
    return await run();
  } catch (e) {
    if (e instanceof ApiError && e.status === 401) unauthorized.emit(e.message);
    throw e;
  }
}

export const liveApi: BrainApi = {
  auth: {
    hasToken: () => tokenStore.get() !== "",
    mode: () => request("/api/auth-mode"),
    async signIn(username, password) {
      const { token } = await request<{ token: string }>("/api/login", { username, password });
      tokenStore.set(token);
    },
    session: () => guarded(() => request("/api/session")),
    async login(token) {
      const previous = tokenStore.get();
      tokenStore.set(token);
      try {
        await request("/api/graph");
      } catch (e) {
        if (previous) tokenStore.set(previous);
        else tokenStore.clear();
        throw e;
      }
    },
    logout: () => tokenStore.clear(),
    onUnauthorized: (handler) => unauthorized.subscribe(handler),
  },
  graph: {
    get: () => guarded(() => request("/api/graph")),
  },
  search: {
    query: (q) => guarded(() => request("/api/search", { q })),
  },
  notes: {
    get: (id) => guarded(() => request(`/api/note?id=${encodeURIComponent(id)}`)),
    preview: (req, signal) => guarded(() => request("/api/preview", req, signal)),
    links: (req, signal) => guarded(() => request("/api/links", req, signal)),
    save: (req) => guarded(() => request("/api/save", req)),
    quick: (req) => guarded(() => request("/api/quick", req)),
    update: (req) => guarded(() => request("/api/update", req)),
    remove: async (id) => {
      await guarded(() => request("/api/delete", { id }));
    },
  },
  registry: {
    list: () => guarded(() => request("/api/registry")),
    preview: (req) => guarded(() => request("/api/registry/preview", req)),
    save: (req) => guarded(() => request("/api/registry/save", req)),
    remove: (name) => guarded(() => request("/api/registry/delete", { name })),
    merge: (req) => guarded(() => request("/api/registry/merge", req)),
  },
};
