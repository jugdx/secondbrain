import { liveApi, mockApi, type BrainApi } from "@brain/api";

/**
 * Client used by the whole app. VITE_USE_MOCKS=true (at build or at start) switches to the demo data;
 * the constant is replaced at compile time, so the unused client is not shipped.
 */
export const isMock = import.meta.env.VITE_USE_MOCKS === "true";
export const api: BrainApi = isMock ? mockApi : liveApi;
