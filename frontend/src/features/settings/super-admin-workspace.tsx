"use client";

import { FormEvent, useEffect, useMemo, useState } from "react";
import { useRouter } from "next/navigation";
import { Building2, ChevronRight, LayoutDashboard, LoaderCircle, LogOut, Plus, Search, Settings, SlidersHorizontal, Store, UserPlus, Users } from "lucide-react";
import { useAuth } from "@/contexts/auth-context";
import { Sidebar } from "@/components/layout/sidebar";
import { Table } from "@/components/ui/table";
import { Badge } from "@/components/ui/badge";

const API_BASE = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";
type Merchant = { id: string; name: string; website: string; logo_url: string };
type User = { id: string; name: string; email: string; role: string; company_id: string };
type MenuKey = "overview" | "merchants" | "managers" | "add" | "features" | "settings";
type MerchantFeatures = { company_id: string; ai_auto_reply_allowed: boolean; ai_auto_reply_enabled: boolean; shared_inbox_allowed: boolean; shared_inbox_enabled: boolean };
type FeatureKey = "ai_auto_reply" | "shared_inbox";

const featureColumns: { key: FeatureKey; label: string }[] = [
  { key: "ai_auto_reply", label: "AI auto-reply" },
  { key: "shared_inbox", label: "Shared customer support workspace" },
];

export function SuperAdminWorkspace() {
  const router = useRouter();
  const { user, logout } = useAuth();
  const [menu, setMenu] = useState<MenuKey>("overview");
  const [merchants, setMerchants] = useState<Merchant[]>([]);
  const [users, setUsers] = useState<User[]>([]);
  const [features, setFeatures] = useState<MerchantFeatures[]>([]);
  const [savingFeature, setSavingFeature] = useState("");
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [search, setSearch] = useState("");
  const [companyName, setCompanyName] = useState("");
  const [website, setWebsite] = useState("");
  const [logoUrl, setLogoUrl] = useState("");
  const [managerName, setManagerName] = useState("");
  const [managerEmail, setManagerEmail] = useState("");
  const [managerPassword, setManagerPassword] = useState("");

  function authorizedFetch(path: string, init?: RequestInit) {
    const token = window.localStorage.getItem("omni_auth_token") ?? "";
    return fetch(`${API_BASE}${path}`, { ...init, headers: { ...(init?.headers ?? {}), Authorization: `Bearer ${token}` } });
  }

  async function loadData() {
    setLoading(true);
    setError("");
    try {
      const [merchantsResponse, usersResponse, featuresResponse] = await Promise.all([
        authorizedFetch("/api/users/merchants", { cache: "no-store" }),
        authorizedFetch("/api/users", { cache: "no-store" }),
        authorizedFetch("/api/features", { cache: "no-store" }),
      ]);
      const [merchantResult, userResult, featureResult] = await Promise.all([merchantsResponse.json(), usersResponse.json(), featuresResponse.json()]);
      if (!featuresResponse.ok) throw new Error(featureResult.detail || "Could not load merchant features.");
      setFeatures(featureResult as MerchantFeatures[]);
      if (!merchantsResponse.ok) throw new Error(merchantResult.detail || "Could not load merchants.");
      if (!usersResponse.ok) throw new Error(userResult.detail || "Could not load users.");
      setMerchants(merchantResult as Merchant[]);
      setUsers(userResult as User[]);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Could not load administration data.");
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    const token = window.localStorage.getItem("omni_auth_token") ?? "";
    void Promise.all([
      fetch(`${API_BASE}/api/users/merchants`, { cache: "no-store", headers: { Authorization: `Bearer ${token}` } }),
      fetch(`${API_BASE}/api/users`, { cache: "no-store", headers: { Authorization: `Bearer ${token}` } }),
      fetch(`${API_BASE}/api/features`, { cache: "no-store", headers: { Authorization: `Bearer ${token}` } }),
    ])
      .then(async ([merchantsResponse, usersResponse, featuresResponse]) => {
        const [merchantResult, userResult, featureResult] = await Promise.all([merchantsResponse.json(), usersResponse.json(), featuresResponse.json()]);
        if (!featuresResponse.ok) throw new Error(featureResult.detail || "Could not load merchant features.");
        setFeatures(featureResult as MerchantFeatures[]);
        if (!merchantsResponse.ok) throw new Error(merchantResult.detail || "Could not load merchants.");
        if (!usersResponse.ok) throw new Error(userResult.detail || "Could not load users.");
        setMerchants(merchantResult as Merchant[]);
        setUsers(userResult as User[]);
      })
      .catch((reason) => setError(reason instanceof Error ? reason.message : "Could not load administration data."))
      .finally(() => setLoading(false));
  }, []);

  async function createMerchant(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true); setError(""); setNotice("");
    try {
      const response = await authorizedFetch("/api/users/merchants", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ company_name: companyName, website, logo_url: logoUrl, manager_name: managerName, manager_email: managerEmail, manager_password: managerPassword }),
      });
      const result = await response.json();
      if (!response.ok) throw new Error(result.detail || "Could not create merchant.");
      setNotice(`${companyName} was created and ${managerName} was assigned as manager.`);
      setCompanyName(""); setWebsite(""); setLogoUrl(""); setManagerName(""); setManagerEmail(""); setManagerPassword("");
      await loadData(); setMenu("merchants");
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Could not create merchant.");
    } finally {
      setBusy(false);
    }
  }

  async function setFeatureAllowed(merchant: Merchant, feature: FeatureKey, label: string, allowed: boolean) {
    setSavingFeature(`${merchant.id}:${feature}`); setError(""); setNotice("");
    try {
      const response = await authorizedFetch(`/api/features/${encodeURIComponent(merchant.id)}/permissions`, {
        method: "PUT",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ [`${feature}_allowed`]: allowed }),
      });
      const result = await response.json();
      if (!response.ok) throw new Error(result.detail || "Could not update this feature.");
      setFeatures((items) => [...items.filter((item) => item.company_id !== merchant.id), result as MerchantFeatures]);
      setNotice(`${label} was ${allowed ? "enabled" : "disabled"} for ${merchant.name}.`);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Could not update this feature.");
    } finally {
      setSavingFeature("");
    }
  }

  const managers = users.filter((item) => ["manager", "admin", "owner"].includes(item.role));
  const visibleMerchants = useMemo(() => {
    const query = search.trim().toLowerCase();
    return merchants.filter((merchant) => !query || `${merchant.name} ${merchant.website} ${merchant.id}`.toLowerCase().includes(query));
  }, [merchants, search]);

  const menuItems: { key: MenuKey; label: string; icon: typeof LayoutDashboard }[] = [
    { key: "overview", label: "Overview", icon: LayoutDashboard },
    { key: "merchants", label: "Merchants", icon: Store },
    { key: "managers", label: "Managers", icon: Users },
    { key: "add", label: "Add merchant", icon: UserPlus },
    { key: "features", label: "Features", icon: SlidersHorizontal },
    { key: "settings", label: "Settings", icon: Settings },
  ];

  function merchantName(companyId: string) {
    return merchants.find((merchant) => merchant.id === companyId)?.name ?? (companyId || "Platform");
  }

  return (
    <main className="sa-shell">
      <Sidebar className="sa-sidebar">
        <div className="sa-sidebar-brand"><div className="sa-brand-mark"><Store size={20} /></div><div><strong>Omni Channel</strong><span>Super Admin</span></div></div>
        <nav className="sa-nav" aria-label="Super admin navigation">
          <p>Workspace</p>
          {menuItems.map((item) => {
            const Icon = item.icon;
            return <button key={item.key} type="button" className={menu === item.key ? "sa-nav-item active" : "sa-nav-item"} onClick={() => setMenu(item.key)}><Icon size={17} /><span>{item.label}</span>{menu === item.key && <ChevronRight size={14} />}</button>;
          })}
        </nav>
        <div className="sa-sidebar-account"><div className="sa-avatar">{user?.name?.slice(0, 2).toUpperCase() || "SA"}</div><div><strong>{user?.name || "Super Admin"}</strong><span>{user?.email}</span></div><button type="button" aria-label="Sign out" onClick={() => void logout().then(() => router.replace("/login"))}><LogOut size={16} /></button></div>
      </Sidebar>

      <section className="sa-content">
        <header className="sa-topbar"><div className="sa-search"><Search size={15} /><input value={search} onChange={(event) => setSearch(event.target.value)} placeholder="Search merchants..." aria-label="Search merchants" /></div><Badge>Super administrator</Badge></header>
        {error && <p className="super-admin-error sa-alert" role="alert">{error}</p>}
        {notice && <p className="super-admin-success sa-alert" role="status">{notice}</p>}

        {menu === "overview" && <>
          <header className="sa-page-header"><div><p>CONTROL CENTER</p><h1>Overview</h1><span>Monitor merchant accounts and platform access.</span></div></header>
          <div className="sa-metrics">
            <article><span className="sa-metric-icon blue"><Store size={18} /></span><div><p>Total merchants</p><strong>{merchants.length}</strong><small>Active companies</small></div></article>
            <article><span className="sa-metric-icon green"><Users size={18} /></span><div><p>Managers</p><strong>{managers.length}</strong><small>Merchant administrators</small></div></article>
            <article><span className="sa-metric-icon purple"><UserPlus size={18} /></span><div><p>All users</p><strong>{users.length}</strong><small>Platform accounts</small></div></article>
            <article><span className="sa-metric-icon orange"><Building2 size={18} /></span><div><p>Operators</p><strong>{users.filter((item) => ["operator", "agent"].includes(item.role)).length}</strong><small>Inbox operators</small></div></article>
          </div>
          <section className="sa-card"><div className="sa-card-header"><div><h2>Recent merchants</h2><p>Latest merchant accounts</p></div><button type="button" className="secondary-button" onClick={() => setMenu("merchants")}>View all</button></div><MerchantTable merchants={merchants.slice(0, 6)} loading={loading} /></section>
        </>}

        {menu === "merchants" && <>
          <header className="sa-page-header"><div><p>DIRECTORY</p><h1>Merchants</h1><span>Manage all companies connected to the platform.</span></div><button type="button" className="primary-button" onClick={() => setMenu("add")}><Plus size={15} /> Add merchant</button></header>
          <section className="sa-card"><div className="sa-card-header"><div><h2>Merchant directory</h2><p>{visibleMerchants.length} merchant account(s)</p></div></div><MerchantTable merchants={visibleMerchants} loading={loading} empty="No merchants match your search." /></section>
        </>}

        {menu === "managers" && <>
          <header className="sa-page-header"><div><p>TEAM ACCESS</p><h1>Managers</h1><span>Merchant administrators and assigned companies.</span></div></header>
          <section className="sa-card"><div className="sa-card-header"><div><h2>Manager directory</h2><p>{managers.length} manager account(s)</p></div></div>{managers.length === 0 ? <div className="sa-empty">No managers have been created.</div> : <Table className="sa-table"><thead><tr><th>Name</th><th>Email</th><th>Merchant</th><th>Role</th><th>Status</th></tr></thead><tbody>{managers.map((manager) => <tr key={manager.id}><td><div className="sa-table-person"><span>{manager.name.slice(0, 2).toUpperCase()}</span><strong>{manager.name}</strong></div></td><td>{manager.email}</td><td>{merchantName(manager.company_id)}</td><td><Badge>{manager.role}</Badge></td><td><span className="sa-status"><i />Active</span></td></tr>)}</tbody></Table>}</section>
        </>}

        {menu === "add" && <>
          <header className="sa-page-header"><div><p>MERCHANT SETUP</p><h1>Add merchant</h1><span>Create a company and assign an initial manager account.</span></div></header>
          <section className="sa-card sa-form-card">
            <form className="merchant-form" onSubmit={createMerchant}>
              <section className="merchant-form-section">
                <div className="sa-card-header merchant-form-section-header"><div className="merchant-form-heading"><span className="merchant-form-heading-icon"><Building2 size={16} /></span><div><h2>Company details</h2><p>Basic merchant company information</p></div></div></div>
                <div className="merchant-form-grid">
                  <label><span>Company name</span><input value={companyName} onChange={(event) => setCompanyName(event.target.value)} placeholder="Northstar Studio" required /></label>
                  <label><span>Website</span><input type="url" value={website} onChange={(event) => setWebsite(event.target.value)} placeholder="https://example.com" required /></label>
                  <label className="merchant-form-full"><span>Logo URL <small>Optional</small></span><input value={logoUrl} onChange={(event) => setLogoUrl(event.target.value)} placeholder="https://example.com/logo.png" /></label>
                </div>
              </section>

              <section className="merchant-form-section">
                <div className="sa-card-header merchant-form-section-header"><div className="merchant-form-heading"><span className="merchant-form-heading-icon"><UserPlus size={16} /></span><div><h2>Manager account</h2><p>Initial login for the merchant manager</p></div></div></div>
                <div className="merchant-form-grid">
                  <label><span>Manager name</span><input value={managerName} onChange={(event) => setManagerName(event.target.value)} placeholder="Manager name" required /></label>
                  <label><span>Manager email</span><input type="email" value={managerEmail} onChange={(event) => setManagerEmail(event.target.value)} placeholder="manager@company.com" required /></label>
                  <label className="merchant-form-full"><span>Temporary password</span><input type="password" value={managerPassword} onChange={(event) => setManagerPassword(event.target.value)} placeholder="At least 8 characters" required minLength={8} /></label>
                </div>
              </section>

              {error && <p className="super-admin-error" role="alert">{error}</p>}
              {notice && <p className="super-admin-success" role="status">{notice}</p>}
              <div className="merchant-form-actions">
                <button className="primary-button" type="submit" disabled={busy}>{busy ? <LoaderCircle size={15} className="spinning" /> : <Plus size={15} />}{busy ? "Creating merchant…" : "Create merchant"}</button>
              </div>
            </form>
          </section>
        </>}

        {menu === "features" && <>
          <header className="sa-page-header"><div><p>FEATURE ACCESS</p><h1>Features</h1><span>Choose which features each merchant may use. The merchant administrator then switches them on or off.</span></div></header>
          <section className="sa-card">
            <div className="sa-card-header"><div><h2>Merchant features</h2><p>{visibleMerchants.length} merchant account(s)</p></div></div>
            {loading ? <div className="integration-loading">Loading features…</div> : visibleMerchants.length === 0 ? <div className="sa-empty">No merchants found.</div> : <Table className="sa-table">
              <thead><tr><th>Merchant</th>{featureColumns.map((column) => <th key={column.key}>{column.label}</th>)}</tr></thead>
              <tbody>{visibleMerchants.map((merchant) => {
                const current = features.find((item) => item.company_id === merchant.id);
                return <tr key={merchant.id}>
                  <td><strong>{merchant.name}</strong></td>
                  {featureColumns.map((column) => {
                    const allowed = current?.[`${column.key}_allowed`] ?? false;
                    return <td key={column.key}>
                      <label className="sa-feature-toggle">
                        <input type="checkbox" role="switch" aria-label={`${column.label} for ${merchant.name}`} checked={allowed} disabled={Boolean(savingFeature)} onChange={(event) => void setFeatureAllowed(merchant, column.key, column.label, event.target.checked)} />
                        <span><strong>{allowed ? "Enabled" : "Disabled"}</strong>{allowed && <small>Merchant has it {current?.[`${column.key}_enabled`] ? "on" : "off"}</small>}</span>
                      </label>
                    </td>;
                  })}
                </tr>;
              })}</tbody>
            </Table>}
          </section>
        </>}

        {menu === "settings" && <>
          <header className="sa-page-header"><div><p>PREFERENCES</p><h1>Settings</h1><span>Platform and super-administrator preferences.</span></div></header>
          <section className="sa-card sa-settings-card"><div className="sa-settings-row"><div><h2>Account</h2><p>Super administrator identity</p></div><div className="sa-account-detail"><strong>{user?.name}</strong><span>{user?.email}</span></div></div><div className="sa-settings-row"><div><h2>Security</h2><p>Session and authentication</p></div><button type="button" className="secondary-button" onClick={() => void logout().then(() => router.replace("/login"))}>Sign out</button></div></section>
        </>}
      </section>
    </main>
  );
}

function MerchantTable({ merchants, loading, empty = "No merchants found." }: { merchants: Merchant[]; loading?: boolean; empty?: string }) {
  if (loading) return <div className="integration-loading">Loading merchants…</div>;
  if (!merchants.length) return <div className="sa-empty">{empty}</div>;
  return <Table className="sa-table"><thead><tr><th>Merchant</th><th>Website</th><th>Merchant ID</th><th>Status</th></tr></thead><tbody>{merchants.map((merchant) => <tr key={merchant.id}><td><div className="sa-table-person"><span className="sa-table-logo"><Building2 size={15} /></span><div><strong>{merchant.name}</strong><small>Company account</small></div></div></td><td><a href={merchant.website} target="_blank" rel="noreferrer">{merchant.website}</a></td><td><code>{merchant.id}</code></td><td><span className="sa-status"><i />Active</span></td></tr>)}</tbody></Table>;
}
