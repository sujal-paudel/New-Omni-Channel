"use client";

import { FormEvent, useState } from "react";
import { useRouter } from "next/navigation";
import { MessageCircle, ShieldCheck } from "lucide-react";

import { Button } from "@/components/ui/button";
import { ApiError, api } from "@/lib/api";

export function LoginForm() {
  const router = useRouter();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError("");
    setBusy(true);
    try {
      await api.login(email, password);
      router.replace("/");
    } catch (reason) {
      setError(
        reason instanceof ApiError
          ? reason.message
          : "Unable to sign in. Check your connection and try again.",
      );
    } finally {
      setBusy(false);
    }
  }

  return (
    <main className="flex min-h-screen items-center justify-center px-4 py-10">
      <section className="w-full max-w-md rounded-3xl border bg-card p-8 shadow-panel sm:p-10">
        <div className="mb-9 flex items-center gap-3">
          <div className="grid h-12 w-12 place-items-center rounded-2xl bg-blue-600 text-white">
            <MessageCircle size={23} />
          </div>
          <div>
            <p className="text-xl font-semibold tracking-tight">Omni Channel</p>
            <p className="text-sm text-slate-500">One inbox for every conversation</p>
          </div>
        </div>
        <h1 className="text-2xl font-semibold tracking-tight">Welcome back</h1>
        <p className="mt-2 text-sm text-slate-500">
          Sign in to manage your customer conversations.
        </p>
        <form className="mt-7 space-y-5" onSubmit={submit}>
          <label className="block space-y-2 text-sm font-medium">
            Email
            <input
              autoComplete="username"
              className="h-11 w-full rounded-lg border bg-background px-3 font-normal outline-none transition focus:ring-2 focus:ring-blue-500"
              onChange={(event) => setEmail(event.target.value)}
              required
              type="email"
              value={email}
            />
          </label>
          <label className="block space-y-2 text-sm font-medium">
            Password
            <input
              autoComplete="current-password"
              className="h-11 w-full rounded-lg border bg-background px-3 font-normal outline-none transition focus:ring-2 focus:ring-blue-500"
              onChange={(event) => setPassword(event.target.value)}
              required
              type="password"
              value={password}
            />
          </label>
          {error && (
            <p role="alert" className="rounded-lg bg-red-50 px-3 py-2 text-sm text-red-700">
              {error}
            </p>
          )}
          <Button className="w-full" disabled={busy} type="submit">
            {busy ? "Signing in..." : "Sign in"}
          </Button>
        </form>
        <p className="mt-7 flex items-center justify-center gap-2 text-xs text-slate-500">
          <ShieldCheck size={15} />
          Secure administrator access
        </p>
      </section>
    </main>
  );
}
