"use client";

import { useEffect } from "react";
import { usePathname, useRouter } from "next/navigation";
import { useAuth } from "@/contexts/auth-context";

export default function DashboardLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  const router = useRouter();
  const pathname = usePathname();
  const { user, loading } = useAuth();

  useEffect(() => {
    if (loading) return;
    if (!user) {
      router.replace("/login");
      return;
    }
    const superAdmin = user.role === "super_admin" || user.role === "owner";
    if (superAdmin && pathname !== "/super-admin") router.replace("/super-admin");
    if (!superAdmin && pathname === "/super-admin") router.replace("/");
  }, [loading, user, pathname, router]);

  if (loading) return <div className="integration-loading">Loading account…</div>;
  if (!user) return null;
  return <>{children}</>;
}
