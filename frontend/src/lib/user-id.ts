const STORAGE_KEY = "knowledge-chat:user-id";

// Used when localStorage is unavailable (private mode, blocked storage):
// stable for the lifetime of the page, then lost.
let memoryId: string | null = null;

/** RFC 4122 v4 UUID. `crypto.randomUUID` only exists in secure contexts
 *  (https or localhost), so opening the dev server via a LAN IP needs the
 *  `getRandomValues` fallback. */
function createUuid(): string {
  if (typeof crypto.randomUUID === "function") return crypto.randomUUID();

  const bytes = crypto.getRandomValues(new Uint8Array(16));
  bytes[6] = (bytes[6] & 0x0f) | 0x40; // version 4
  bytes[8] = (bytes[8] & 0x3f) | 0x80; // variant 10xx
  const hex = Array.from(bytes, (b) => b.toString(16).padStart(2, "0")).join("");
  return `${hex.slice(0, 8)}-${hex.slice(8, 12)}-${hex.slice(12, 16)}-${hex.slice(16, 20)}-${hex.slice(20)}`;
}

/**
 * Anonymous per-browser id sent as `user_id` to the backend. Created once and
 * kept in localStorage. Call it from client code (effects/event handlers):
 * during server rendering it returns a throwaway id that is never cached, so
 * no id is ever shared between requests on the server.
 */
export function getUserId(): string {
  if (typeof window === "undefined") return createUuid();

  if (memoryId) return memoryId;

  try {
    const stored = window.localStorage.getItem(STORAGE_KEY);
    if (stored) {
      memoryId = stored;
      return stored;
    }
    const id = createUuid();
    window.localStorage.setItem(STORAGE_KEY, id);
    memoryId = id;
    return id;
  } catch {
    memoryId = createUuid();
    return memoryId;
  }
}
