"use client";

import { LogOut } from "lucide-react";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { useAuth } from "@/contexts/auth-context";

export function SignOutButton() {
  const router = useRouter();
  const { logout } = useAuth();
  const [busy, setBusy] = useState(false);

  async function signOut() {
    if (busy) return;
    setBusy(true);
    await logout();
    router.replace("/login");
  }

  return (
    <button
      className="rail-button sign-out-button"
      type="button"
      aria-label="Sign out"
      title="Sign out"
      onClick={() => void signOut()}
      disabled={busy}
    >
      <LogOut size={19} />
    </button>
  );
}
