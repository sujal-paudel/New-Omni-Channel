"use client";

import { createContext, useContext } from "react";
import type { WithChildren } from "@/types/common";

const AppContext = createContext({ ready: true });
export function AppContextProvider({ children }: WithChildren) {
  return <AppContext.Provider value={{ ready: true }}>{children}</AppContext.Provider>;
}
export const useApp = () => useContext(AppContext);
