"use client";

import {
  ArrowLeft,
  Building2,
  CheckCircle2,
  ExternalLink,
  LoaderCircle,
  Plus,
  Save,
  Unplug,
  XCircle,
} from "lucide-react";
import { FormEvent, useEffect, useState } from "react";
import Image from "next/image";
import Link from "next/link";

const API_BASE = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

type Company = {
  id: string;
  name: string;
  website: string;
  logo_url: string;
};
type WorkspaceSettings = {
  shared_inbox_enabled: boolean;
  active_company_id: string;
  ai_auto_reply_enabled: boolean;
};

export default function CompaniesPage() {
  const [companies, setCompanies] = useState<Company[]>([]);
  const [name, setName] = useState("");
  const [website, setWebsite] = useState("");
  const [logoUrl, setLogoUrl] = useState("");
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [busy, setBusy] = useState(false);
  const [loading, setLoading] = useState(true);
  const [workspaceSettings, setWorkspaceSettings] = useState<WorkspaceSettings>({
    shared_inbox_enabled: true,
    active_company_id: "bytecode-developers",
    ai_auto_reply_enabled: false,
  });
  const [workspaceBusy, setWorkspaceBusy] = useState(false);

  async function loadCompanies() {
    setLoading(true);
    try {
      const response = await fetch(`${API_BASE}/api/companies`, { cache: "no-store" });
      const result = await response.json();
      if (!response.ok) throw new Error(result.detail || "Could not load companies.");
      const workspaceResponse = await fetch(`${API_BASE}/api/workspace`, { cache: "no-store" });
      const workspaceResult = await workspaceResponse.json();
      if (!workspaceResponse.ok) throw new Error(workspaceResult.detail || "Could not load workspace settings.");
      setCompanies(result as Company[]);
      setWorkspaceSettings(workspaceResult as WorkspaceSettings);
      setError("");
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Could not load companies.");
    } finally {
      setLoading(false);
    }
  }

  async function saveWorkspaceSettings(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setWorkspaceBusy(true);
    setError("");
    setNotice("");
    try {
      const response = await fetch(`${API_BASE}/api/workspace`, {
        method: "PUT",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(workspaceSettings),
      });
      const result = await response.json();
      if (!response.ok) throw new Error(result.detail || "Could not save workspace settings.");
      setWorkspaceSettings(result as WorkspaceSettings);
      setNotice(
        workspaceSettings.shared_inbox_enabled
          ? "Shared workspace is enabled for all companies."
          : `${companies.find((company) => company.id === workspaceSettings.active_company_id)?.name ?? "The selected company"} is now the active workspace.`,
      );
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Could not save workspace settings.");
    } finally {
      setWorkspaceBusy(false);
    }
  }

  useEffect(() => {
    let active = true;
    void (async () => {
      try {
        const [companiesResponse, workspaceResponse] = await Promise.all([
          fetch(`${API_BASE}/api/companies`, { cache: "no-store" }),
          fetch(`${API_BASE}/api/workspace`, { cache: "no-store" }),
        ]);
        const [result, workspaceResult] = await Promise.all([
          companiesResponse.json(),
          workspaceResponse.json(),
        ]);
        if (!companiesResponse.ok) throw new Error(result.detail || "Could not load companies.");
        if (!workspaceResponse.ok) throw new Error(workspaceResult.detail || "Could not load workspace settings.");
        if (active) {
          setCompanies(result as Company[]);
          setWorkspaceSettings(workspaceResult as WorkspaceSettings);
          setError("");
        }
      } catch (reason) {
        if (active) setError(reason instanceof Error ? reason.message : "Could not load companies.");
      } finally {
        if (active) setLoading(false);
      }
    })();
    return () => {
      active = false;
    };
  }, []);

  async function createCompany(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true);
    setError("");
    setNotice("");
    try {
      const response = await fetch(`${API_BASE}/api/companies`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          name: name.trim(),
          website: website.trim(),
          logo_url: logoUrl.trim(),
        }),
      });
      const result = await response.json();
      if (!response.ok) throw new Error(result.detail || "Could not add this company.");
      const created = result as Company;
      setCompanies((items) => [...items, created]);
      setNotice(`${created.name} is ready to use in the shared inbox.`);
      setName("");
      setWebsite("");
      setLogoUrl("");
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Could not add this company.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <main className="settings-shell">
      <header className="settings-topbar">
        <Link className="settings-back" href="/"><ArrowLeft size={16} /> Back to inbox</Link>
        <Link className="settings-company-link" href="/settings/integrations"><Unplug size={14} /> Channels & integrations</Link>
      </header>
      <div className="settings-content companies-content">
        <div className="settings-title">
          <div className="settings-title-icon"><Building2 size={21} /></div>
          <div><p className="eyebrow">SHARED WORKSPACE</p><h1>Companies</h1><p>Each company has its own channel connections while messages stay together in the support inbox.</p></div>
        </div>

        {error && <div className="integration-alert error-alert"><XCircle size={16} /><span>{error}</span><button type="button" onClick={() => void loadCompanies()}>Retry</button></div>}
        {notice && <div className="integration-alert success-alert"><CheckCircle2 size={16} /><span>{notice}</span><button type="button" onClick={() => setNotice("")}>Dismiss</button></div>}

        <section className="workspace-settings-card">
          <div className="company-section-heading">
            <div><h2>Workspace settings</h2><p>Choose whether customer support inboxes are shared across companies.</p></div>
          </div>
          <form onSubmit={saveWorkspaceSettings}>
            <label className="workspace-toggle-row">
              <span><strong>Shared customer support workspace</strong><small>Allow all onboarded companies to appear in one shared inbox and dashboard.</small></span>
              <input
                type="checkbox"
                checked={workspaceSettings.shared_inbox_enabled}
                onChange={(event) => setWorkspaceSettings((settings) => ({
                  ...settings,
                  shared_inbox_enabled: event.target.checked,
                }))}
              />
            </label>
            <label className="workspace-toggle-row">
              <span><strong>AI auto-reply</strong><small>Automatically draft and send replies to new messages across Gmail, Messenger, Instagram, and WhatsApp.</small></span>
              <input
                type="checkbox"
                checked={workspaceSettings.ai_auto_reply_enabled}
                onChange={(event) => setWorkspaceSettings((settings) => ({
                  ...settings,
                  ai_auto_reply_enabled: event.target.checked,
                }))}
              />
            </label>
            {!workspaceSettings.shared_inbox_enabled && (
              <label className="workspace-active-company">
                Active company
                <select
                  value={workspaceSettings.active_company_id}
                  onChange={(event) => setWorkspaceSettings((settings) => ({
                    ...settings,
                    active_company_id: event.target.value,
                  }))}
                >
                  {companies.map((company) => <option key={company.id} value={company.id}>{company.name}</option>)}
                </select>
              </label>
            )}
            <button className="primary-button" type="submit" disabled={workspaceBusy || loading}>
              {workspaceBusy ? <LoaderCircle size={14} className="spinning" /> : <Save size={14} />}
              Save workspace settings
            </button>
          </form>
        </section>

        <section className="company-onboarding-card">
          <div className="company-section-heading">
            <div><h2>Onboard a company</h2><p>Add a company to the shared inbox, then connect its channels separately.</p></div>
          </div>
          <form className="company-onboarding-form" onSubmit={createCompany}>
            <label>Company name<input required minLength={2} maxLength={120} value={name} onChange={(event) => setName(event.target.value)} placeholder="e.g. Northstar Studio" /></label>
            <label>Website<input required type="url" value={website} onChange={(event) => setWebsite(event.target.value)} placeholder="https://example.com" /></label>
            <label>Logo URL<input required type="url" value={logoUrl} onChange={(event) => setLogoUrl(event.target.value)} placeholder="https://example.com/logo.png" /></label>
            <button type="submit" className="primary-button" disabled={busy}>{busy ? <LoaderCircle size={15} className="spinning" /> : <Plus size={15} />} Add company</button>
          </form>
        </section>

        <section className="companies-list-section">
          <div className="company-section-heading">
            <div><h2>Onboarded companies</h2><p>{companies.length} {companies.length === 1 ? "company" : "companies"} share this inbox.</p></div>
          </div>
          {loading ? (
            <div className="integration-loading"><LoaderCircle size={18} /> Loading companies…</div>
          ) : (
            <div className="companies-list">
              {companies.map((company) => (
                <article className="company-card" key={company.id}>
                  <div className="company-logo">
                    {company.logo_url
                      ? <Image src={company.logo_url} width={44} height={44} alt="" unoptimized />
                      : <Building2 size={21} />}
                  </div>
                  <div className="company-card-copy">
                    <h3>{company.name}</h3>
                    <a href={company.website} target="_blank" rel="noreferrer">{company.website}<ExternalLink size={12} /></a>
                  </div>
                  <Link className="secondary-button" href={`/settings/integrations?company_id=${encodeURIComponent(company.id)}`}>
                    <Unplug size={14} /> Configure channels
                  </Link>
                </article>
              ))}
              {companies.length === 0 && <p className="company-empty">No companies have been onboarded yet.</p>}
            </div>
          )}
        </section>
      </div>
    </main>
  );
}
