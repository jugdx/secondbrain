/** Access token: kept in this browser only. Storage may be unavailable (private browsing): fall back to memory. */
const KEY = "brain_token";
let memory = "";

export const tokenStore = {
  get(): string {
    try {
      return localStorage.getItem(KEY) ?? memory;
    } catch {
      return memory;
    }
  },
  set(token: string) {
    memory = token;
    try {
      localStorage.setItem(KEY, token);
    } catch {
      /* storage unavailable: the token stays in memory for the session */
    }
  },
  clear() {
    memory = "";
    try {
      localStorage.removeItem(KEY);
    } catch {
      /* nothing to do */
    }
  },
};

type Handler = (message: string) => void;
const handlers = new Set<Handler>();

export const unauthorized = {
  subscribe(h: Handler) {
    handlers.add(h);
    return () => {
      handlers.delete(h);
    };
  },
  emit(message: string) {
    handlers.forEach((h) => h(message));
  },
};
