import type { WithChildren } from "@/types/common";

export function Sidebar({ children, className = "" }: WithChildren & { className?: string }) {
  return <aside className={className}>{children}</aside>;
}
