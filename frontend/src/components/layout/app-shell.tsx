import type { WithChildren } from "@/types/common";

export function AppShell({ children }: WithChildren) {
  return <div className="app-shell">{children}</div>;
}
