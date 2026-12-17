import { createId } from "@/lib/id";

const STORAGE_KEY = "knowledge-chat:user-id";

// Used when localStorage is unavailable (private mode, blocked storage):
// stable for the lifetime of the page, then lost.
let memoryId: string | null = null;

/**
 * Anonymous per-browser id, sent to the backend as the `X-User-Id` header. Created once and
 * kept in localStorage. Call it from client code (effects/event handlers):
 * during server rendering it returns a throwaway id that is never cached, so
 * no id is ever shared between requests on the server.
 */
export function getUserId(): string {
  if (typeof window === "undefined") return createId();

  if (memoryId) return memoryId;

  try {
    const stored = window.localStorage.getItem(STORAGE_KEY);
    if (stored) {
      memoryId = stored;
      return stored;
    }
    const id = createId();
    window.localStorage.setItem(STORAGE_KEY, id);
    memoryId = id;
    return id;
  } catch {
    memoryId = createId();
    return memoryId;
  }
}
