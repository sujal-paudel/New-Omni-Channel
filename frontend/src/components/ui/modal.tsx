import type { WithChildren } from "@/types/common";

export function Modal({ children }: WithChildren) {
  return <div role="dialog">{children}</div>;
}
