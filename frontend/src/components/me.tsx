"use client";

import { createContext, useContext } from "react";
import type { Me } from "@/lib/types";

export const MeContext = createContext<Me | null>(null);

export function useMe() {
  const me = useContext(MeContext);
  if (!me) throw new Error("useMe needs the dashboard layout");
  const rank = ["viewer", "member", "admin", "owner"].indexOf(me.role);
  return { ...me, canWrite: rank >= 1, isAdmin: rank >= 2 };
}
