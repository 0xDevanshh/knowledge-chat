"use client";

import { useSyncExternalStore } from "react";

import { connection, type ConnectionState } from "@/lib/connection";

export function useConnection(): ConnectionState {
  return useSyncExternalStore(connection.subscribe, connection.getSnapshot, connection.getServerSnapshot);
}
