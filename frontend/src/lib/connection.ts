import { toast } from "sonner";

import { checkHealth } from "@/lib/api";

export type ConnectionStatus = "unknown" | "online" | "offline";

export interface ConnectionState {
  /** "unknown" until the first check finishes (no banner yet). */
  status: ConnectionStatus;
  /** A health check is in flight. */
  checking: boolean;
}

const POLL_MS = 30_000;
const SERVER_STATE: ConnectionState = { status: "unknown", checking: false };

/**
 * Watches the backend's /health: on start, every 30s while the tab is visible,
 * when the browser comes back online, and on demand (e.g. after a failed
 * /chat). Read it with useSyncExternalStore (see useConnection).
 */
class ConnectionMonitor {
  private state: ConnectionState = SERVER_STATE;
  private listeners = new Set<() => void>();
  private inFlight: Promise<void> | null = null;
  private timer: ReturnType<typeof setInterval> | null = null;
  private users = 0;

  subscribe = (listener: () => void) => {
    this.listeners.add(listener);
    return () => {
      this.listeners.delete(listener);
    };
  };

  getSnapshot = () => this.state;
  getServerSnapshot = () => SERVER_STATE;

  private set(patch: Partial<ConnectionState>) {
    this.state = { ...this.state, ...patch };
    for (const l of this.listeners) l();
  }

  /** Check now (joins a check already in flight). */
  check = (): Promise<void> => {
    if (this.inFlight) return this.inFlight;
    this.set({ checking: true });
    this.inFlight = checkHealth()
      .then(
        () => true,
        () => false,
      )
      .then((ok) => {
        const wasOffline = this.state.status === "offline";
        this.set({ status: ok ? "online" : "offline", checking: false });
        if (ok && wasOffline) toast.success("Back online");
      })
      .finally(() => {
        this.inFlight = null;
      });
    return this.inFlight;
  };

  private startPolling = () => {
    if (!this.timer) this.timer = setInterval(() => void this.check(), POLL_MS);
  };

  private stopPolling = () => {
    if (this.timer) clearInterval(this.timer);
    this.timer = null;
  };

  private onVisibility = () => {
    if (document.visibilityState === "visible") {
      void this.check();
      this.startPolling();
    } else {
      this.stopPolling();
    }
  };

  private onOnline = () => void this.check();

  /** Begin watching; returns a stop function. Safe to call more than once. */
  start = () => {
    this.users += 1;
    if (this.users === 1) {
      document.addEventListener("visibilitychange", this.onVisibility);
      window.addEventListener("online", this.onOnline);
      // Losing the network is a reason to look too.
      window.addEventListener("offline", this.onOnline);
      if (document.visibilityState === "visible") {
        void this.check();
        this.startPolling();
      }
    }
    return () => {
      this.users -= 1;
      if (this.users === 0) {
        document.removeEventListener("visibilitychange", this.onVisibility);
        window.removeEventListener("online", this.onOnline);
        window.removeEventListener("offline", this.onOnline);
        this.stopPolling();
      }
    };
  };
}

export const connection = new ConnectionMonitor();
