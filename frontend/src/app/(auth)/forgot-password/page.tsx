"use client";

import { FormEvent, useState } from "react";
import Link from "next/link";
import { ArrowLeft } from "lucide-react";

const API_BASE = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

export default function ForgotPasswordPage() {
  const [email, setEmail] = useState("");
  const [message, setMessage] = useState("");
  const [busy, setBusy] = useState(false);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true);
    setMessage("");
    try {
      const response = await fetch(`${API_BASE}/api/auth/forgot-password`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ email }),
      });
      const result = await response.json();
      setMessage(result.status || "Request received.");
    } catch {
      setMessage("We could not submit the reset request. Please try again.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <main className="auth-page">
      <section
        className="auth-card auth-card-secondary"
        aria-labelledby="reset-title"
      >
        <Link
          className="auth-back"
          href="/login"
          aria-label="Back to sign in"
        >
          <ArrowLeft size={15} />
          <span>Back</span>
        </Link>
        <div className="auth-brand">
          <span>O</span>
        </div>
        <p className="auth-eyebrow">OMNI CHANNEL DESK</p>
        <h1 id="reset-title">Forgot password?</h1>
        <p className="auth-subtitle">
          Enter your email and we’ll send reset instructions if an account
          exists.
        </p>

        <form className="auth-form" onSubmit={submit}>
          <label>
            <span>Email address</span>
            <input
              type="email"
              value={email}
              onChange={(event) => setEmail(event.target.value)}
              placeholder="you@company.com"
              autoComplete="email"
              required
            />
          </label>
          <button
            className="auth-submit"
            type="submit"
            disabled={busy}
          >
            {busy ? "Sending…" : "Send reset link"}
          </button>
        </form>

        {message && (
          <p className="auth-success" role="status">
            {message}
          </p>
        )}
        <div className="auth-links auth-links-single">
          <Link href="/login">Back to sign in</Link>
        </div>
      </section>
    </main>
  );
}
