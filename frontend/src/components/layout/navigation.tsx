import Link from "next/link";
import { dashboardNavigation } from "@/config/navigation";

export function Navigation() {
  return <nav>{dashboardNavigation.map((item) => <Link key={item.href} href={item.href}>{item.label}</Link>)}</nav>;
}
