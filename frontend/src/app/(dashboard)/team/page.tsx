"use client";

import Link from "next/link";
import { ArrowLeft, CheckCircle2, LoaderCircle, Plus, ShieldCheck, Users, XCircle } from "lucide-react";
import { FormEvent, useCallback, useEffect, useState } from "react";
import { useAuth } from "@/contexts/auth-context";
import { usePermissions } from "@/hooks/use-permissions";

const API_BASE = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

type TeamMember = {
  id: string;
  name: string;
  email: string;
  role: string;
  company_id: string;
};

function authHeaders(contentType?: string): HeadersInit {
  const token = window.localStorage.getItem("omni_auth_token") ?? "";
  return {
    ...(contentType ? { "Content-Type": contentType } : {}),
    Authorization: `Bearer ${token}`,
  };
}

export default function TeamPage() {
  const { user } = useAuth();
  const { canManageTeam, canInviteTeam, isSuperAdmin } = usePermissions();
  const [members, setMembers] = useState<TeamMember[]>([]);
  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");

  const loadMembers = useCallback(async () => {
    setLoading(true);
    try {
      const response = await fetch(`${API_BASE}/api/teams/members`, { cache: "no-store", headers: authHeaders() });
      const result = await response.json();
      if (!response.ok) throw new Error(result.detail || "Could not load team members.");
      setMembers(result.members as TeamMember[]);
      setError("");
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Could not load team members.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    if (canManageTeam) void loadMembers();
    else setLoading(false);
  }, [canManageTeam, loadMembers]);

  async function addMember(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!canInviteTeam) return;
    setBusy(true);
    setError("");
    setNotice("");
    try {
      const response = await fetch(`${API_BASE}/api/users`, {
        method: "POST",
        headers: authHeaders("application/json"),
        body: JSON.stringify({ name: name.trim(), email: email.trim(), password, role: "operator" }),
      });
      const result = await response.json();
      if (!response.ok) throw new Error(result.detail || "Could not add this team member.");
      setNotice(`${result.name} was added as an operator.`);
      setName("");
      setEmail("");
      setPassword("");
      await loadMembers();
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Could not add this team member.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <main className="settings-shell">
      <header className="settings-topbar">
        <Link className="settings-back" href="/"><ArrowLeft size={16} /> Back to inbox</Link>
      </header>
      <div className="settings-content">
        <div className="settings-title">
          <div className="settings-title-icon"><Users size={21} /></div>
          <div><p className="eyebrow">ACCESS CONTROL</p><h1>Team & permissions</h1><p>Manage members for {isSuperAdmin ? "all merchants" : "your merchant"}.</p></div>
        </div>

        {!canManageTeam ? (
          <div className="integration-alert"><ShieldCheck size={16} /><span>Only merchant administrators can view team membership.</span></div>
        ) : (
          <>
            <div className="integration-alert" role="note"><ShieldCheck size={16} /><span>Merchant administrators can manage operator accounts. Only super administrators can create or assign merchant administrator roles.</span></div>
            {error && <div className="integration-alert error-alert" role="alert"><XCircle size={16} /><span>{error}</span><button type="button" onClick={() => void loadMembers()}>Retry</button></div>}
            {notice && <div className="integration-alert success-alert" role="status"><CheckCircle2 size={16} /><span>{notice}</span><button type="button" onClick={() => setNotice("")}>Dismiss</button></div>}

            {canInviteTeam && <section className="company-onboarding-card">
              <div className="company-section-heading">
                <div><h2>Add an operator</h2><p>They sign in with this email and temporary password.</p></div>
              </div>
              <form className="company-onboarding-form team-form" onSubmit={addMember}>
                <label>Name<input value={name} onChange={(event) => setName(event.target.value)} minLength={2} maxLength={120} required /></label>
                <label>Email<input type="email" value={email} onChange={(event) => setEmail(event.target.value)} required /></label>
                <label>Temporary password<input type="password" value={password} onChange={(event) => setPassword(event.target.value)} minLength={8} required /></label>
                <button className="primary-button" type="submit" disabled={busy}>{busy ? <LoaderCircle size={15} className="spinning" /> : <Plus size={15} />} Add operator</button>
              </form>
            </section>}

            <section className="workspace-settings-card">
              <div className="company-section-heading">
                <div><h2>Team members</h2><p>{loading ? "Loading team members…" : `${members.length} ${members.length === 1 ? "member" : "members"}`}</p></div>
              </div>
              <div className="companies-list">
                {members.map((member) => (
                  <article className="company-card" key={member.id}>
                    <div className="company-card-copy"><h3>{member.name}{member.id === user?.id ? " (you)" : ""}</h3><p>{member.email}</p></div>
                    <span className="connection-badge is-connected">{member.role}</span>
                  </article>
                ))}
              </div>
            </section>
          </>
        )}
      </div>
    </main>
  );
}
