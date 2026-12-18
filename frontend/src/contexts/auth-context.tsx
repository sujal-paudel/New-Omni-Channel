"use client";

import { createContext, useCallback, useContext, useEffect, useMemo, useState } from "react";
import type { WithChildren } from "@/types/common";

const API_BASE = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";
type AuthUser = { id: string; name: string; email: string; role: "super_admin" | "manager" | "operator" | "owner" | "admin" | "agent"; company_id: string };
type AuthContextValue = { user: AuthUser | null; loading: boolean; login: (email: string, password: string) => Promise<AuthUser>; logout: () => Promise<void> };

const AuthContext = createContext<AuthContextValue | null>(null);

export function AuthProvider({ children }: WithChildren) {
  const [user, setUser] = useState<AuthUser | null>(null);
  const [loading, setLoading] = useState(true);

  const saveSession = useCallback((token: string, nextUser: AuthUser) => {
    window.localStorage.setItem("omni_auth_token", token);
    setUser(nextUser);
  }, []);

  useEffect(() => {
    const token = window.localStorage.getItem("omni_auth_token");
    if (!token) {
      queueMicrotask(() => setLoading(false));
      return;
    }
    void fetch(`${API_BASE}/api/auth/me`, { headers: { Authorization: `Bearer ${token}` } })
      .then(async (response) => {
        if (!response.ok) throw new Error("Session expired");
        setUser(await response.json() as AuthUser);
      })
      .catch(() => window.localStorage.removeItem("omni_auth_token"))
      .finally(() => setLoading(false));
  }, []);

  const login = useCallback(async (email: string, password: string) => {
    const response = await fetch(`${API_BASE}/api/auth/login`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ email, password }) });
    const result = await response.json();
    if (!response.ok) throw new Error(result.detail || "Login failed.");
    saveSession(result.access_token, result.user);
    return result.user;
  }, [saveSession]);

  const logout = useCallback(async () => {
    const token = window.localStorage.getItem("omni_auth_token");
    if (token) await fetch(`${API_BASE}/api/auth/logout`, { method: "POST", headers: { Authorization: `Bearer ${token}` } }).catch(() => undefined);
    window.localStorage.removeItem("omni_auth_token");
    setUser(null);
  }, []);

  const value = useMemo(() => ({ user, loading, login, logout }), [user, loading, login, logout]);
  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth() {
  const context = useContext(AuthContext);
  if (!context) throw new Error("useAuth must be used inside AuthProvider.");
  return context;
}
