"use client";

import type { WithChildren } from "@/types/common";

export function AppProvider({ children }: WithChildren) {
  return <>{children}</>;
}
