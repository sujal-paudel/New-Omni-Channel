"use client";

import { FormEvent, useEffect, useMemo, useState } from "react";
import { useRouter } from "next/navigation";
import { Building2, ChevronRight, Pencil, Trash2, X, LayoutDashboard, LoaderCircle, LogOut, Plus, Search, Settings, SlidersHorizontal, Store, UserPlus, Users } from "lucide-react";
import { useAuth } from "@/contexts/auth-context";
import { Sidebar } from "@/components/layout/sidebar";
import { Table } from "@/components/ui/table";
import { Badge } from "@/components/ui/badge";

const API_BASE = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";
function normalizeUrl(value: string) {
  const trimmed = value.trim();
  if (!trimmed) return "";
  return /^https?:\/\//i.test(trimmed) ? trimmed : `https://${trimmed}`;
}

function MerchantLogo({ url, size }: { url: string; size: number }) {
  const [failed, setFailed] = useState(false);
  useEffect(() => setFailed(false), [url]);
  if (!url || failed) return <Building2 size={Math.round(size / 2.2)} />;
  // eslint-disable-next-line @next/next/no-img-element
  return <img src={url} alt="" width={size} height={size} referrerPolicy="no-referrer" onError={() => setFailed(true)} style={{ width: size, height: size, objectFit: "contain", borderRadius: 9 }} />;
}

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
  const [editing, setEditing] = useState<Merchant | null>(null);
  const [editName, setEditName] = useState("");
  const [editWebsite, setEditWebsite] = useState("");
  const [editLogo, setEditLogo] = useState("");
  const [deleting, setDeleting] = useState<Merchant | null>(null);
  const [editingManager, setEditingManager] = useState<User | null>(null);
  const [managerEditName, setManagerEditName] = useState("");
  const [managerEditCompany, setManagerEditCompany] = useState("");
  const [deletingManager, setDeletingManager] = useState<User | null>(null);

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
        body: JSON.stringify({ company_name: companyName, website, logo_url: normalizeUrl(logoUrl), manager_name: managerName, manager_email: managerEmail, manager_password: managerPassword }),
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

  function startEdit(merchant: Merchant) {
    setEditing(merchant); setEditName(merchant.name); setEditWebsite(merchant.website); setEditLogo(merchant.logo_url);
  }

  async function saveMerchant(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!editing) return;
    setBusy(true); setError(""); setNotice("");
    try {
      const response = await authorizedFetch(`/api/users/merchants/${encodeURIComponent(editing.id)}`, {
        method: "PUT",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ name: editName, website: normalizeUrl(editWebsite), logo_url: normalizeUrl(editLogo) }),
      });
      const result = await response.json();
      if (!response.ok) throw new Error(typeof result.detail === "string" ? result.detail : "Could not update merchant.");
      setMerchants((items) => items.map((item) => (item.id === editing.id ? (result as Merchant) : item)));
      setNotice(`${editName} was updated.`);
      setEditing(null);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Could not update merchant.");
    } finally {
      setBusy(false);
    }
  }

  function startEditManager(manager: User) {
    setEditingManager(manager); setManagerEditName(manager.name); setManagerEditCompany(manager.company_id);
  }

  async function saveManager(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!editingManager) return;
    setBusy(true); setError(""); setNotice("");
    try {
      const response = await authorizedFetch(`/api/users/${encodeURIComponent(editingManager.id)}`, {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ name: managerEditName, company_id: managerEditCompany }),
      });
      const result = await response.json();
      if (!response.ok) throw new Error(typeof result.detail === "string" ? result.detail : "Could not update manager.");
      setUsers((items) => items.map((item) => (item.id === editingManager.id ? (result as User) : item)));
      setNotice(`${managerEditName} was updated.`);
      setEditingManager(null);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Could not update manager.");
    } finally {
      setBusy(false);
    }
  }

  async function confirmDeleteManager() {
    if (!deletingManager) return;
    setBusy(true); setError(""); setNotice("");
    try {
      const response = await authorizedFetch(`/api/users/${encodeURIComponent(deletingManager.id)}`, { method: "DELETE" });
      if (!response.ok) {
        const result = await response.json().catch(() => ({}));
        throw new Error(typeof result.detail === "string" ? result.detail : "Could not delete manager.");
      }
      setNotice(`${deletingManager.name} was deleted.`);
      setUsers((items) => items.filter((item) => item.id !== deletingManager.id));
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Could not delete manager.");
    } finally {
      setDeletingManager(null);
      setBusy(false);
    }
  }

  async function confirmDelete() {
    if (!deleting) return;
    setBusy(true); setError(""); setNotice("");
    try {
      const response = await authorizedFetch(`/api/users/merchants/${encodeURIComponent(deleting.id)}`, { method: "DELETE" });
      if (!response.ok) {
        const result = await response.json().catch(() => ({}));
        throw new Error(typeof result.detail === "string" ? result.detail : "Could not delete merchant.");
      }
      setNotice(`${deleting.name} was deleted.`);
      setDeleting(null);
      await loadData();
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Could not delete merchant.");
      setDeleting(null);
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
          <section className="sa-card"><div className="sa-card-header"><div><h2>Merchant directory</h2><p>{visibleMerchants.length} merchant account(s)</p></div></div><MerchantTable merchants={visibleMerchants} loading={loading} empty="No merchants match your search." onEdit={startEdit} onDelete={setDeleting} /></section>
        </>}

        {menu === "managers" && <>
          <header className="sa-page-header"><div><p>TEAM ACCESS</p><h1>Managers</h1><span>Merchant administrators and assigned companies.</span></div></header>
          <section className="sa-card"><div className="sa-card-header"><div><h2>Manager directory</h2><p>{managers.length} manager account(s)</p></div></div>{managers.length === 0 ? <div className="sa-empty">No managers have been created.</div> : <Table className="sa-table"><thead><tr><th>Name</th><th>Email</th><th>Merchant</th><th>Role</th><th>Status</th><th>Actions</th></tr></thead><tbody>{managers.map((manager) => <tr key={manager.id}><td><div className="sa-table-person"><span>{manager.name.slice(0, 2).toUpperCase()}</span><strong>{manager.name}</strong></div></td><td>{manager.email}</td><td>{merchantName(manager.company_id)}</td><td><Badge>{manager.role}</Badge></td><td><span className="sa-status"><i />Active</span></td><td><div style={{ display: "flex", gap: 6 }}><button type="button" className="secondary-button" aria-label={`Edit ${manager.name}`} onClick={() => startEditManager(manager)}><Pencil size={14} /></button><button type="button" className="secondary-button" aria-label={`Delete ${manager.name}`} disabled={manager.id === user?.id} onClick={() => setDeletingManager(manager)}><Trash2 size={14} /></button></div></td></tr>)}</tbody></Table>}</section>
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
                  <label className="merchant-form-full"><span>Logo URL <small>Optional</small></span><div style={{ display: "flex", alignItems: "center", gap: 10 }}><input style={{ flex: 1 }} type="url" value={logoUrl} onChange={(event) => setLogoUrl(event.target.value)} onBlur={() => setLogoUrl(normalizeUrl(logoUrl))} placeholder="https://example.com/logo.png" />{logoUrl.trim() && <span className="sa-table-person"><MerchantLogo url={normalizeUrl(logoUrl)} size={34} /></span>}</div></label>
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

      {editing && <div className="modal-backdrop" onMouseDown={(event) => { if (event.target === event.currentTarget && !busy) setEditing(null); }}>
        <form className="new-modal merchant-form" role="dialog" aria-modal="true" aria-label="Edit merchant" onSubmit={saveMerchant}>
          <div className="modal-heading">
            <div><span className="modal-icon"><Building2 size={17} /></span><h2>Edit merchant</h2><p>Update the company details.</p></div>
            <button type="button" className="icon-button" onClick={() => setEditing(null)} aria-label="Close" disabled={busy}><X size={18} /></button>
          </div>
          <label><span>Company name</span><input value={editName} onChange={(event) => setEditName(event.target.value)} required minLength={2} /></label>
          <label><span>Website</span><input type="url" value={editWebsite} onChange={(event) => setEditWebsite(event.target.value)} required /></label>
          <label><span>Logo URL <small>Optional</small></span><div style={{ display: "flex", alignItems: "center", gap: 10 }}><input style={{ flex: 1 }} type="url" value={editLogo} onChange={(event) => setEditLogo(event.target.value)} onBlur={() => setEditLogo(normalizeUrl(editLogo))} placeholder="https://example.com/logo.png" />{editLogo.trim() && <span className="sa-table-person"><MerchantLogo url={normalizeUrl(editLogo)} size={34} /></span>}</div></label>
          <div className="modal-actions">
            <button type="button" className="secondary-button" disabled={busy} onClick={() => setEditing(null)}>Cancel</button>
            <button type="submit" className="primary-button" disabled={busy}>{busy && <LoaderCircle size={15} className="spinning" />}Save changes</button>
          </div>
        </form>
      </div>}

      {editingManager && <div className="modal-backdrop" onMouseDown={(event) => { if (event.target === event.currentTarget && !busy) setEditingManager(null); }}>
        <form className="new-modal merchant-form" role="dialog" aria-modal="true" aria-label="Edit manager" onSubmit={saveManager}>
          <div className="modal-heading">
            <div><span className="modal-icon"><Users size={17} /></span><h2>Edit manager</h2><p>{editingManager.email}</p></div>
            <button type="button" className="icon-button" onClick={() => setEditingManager(null)} aria-label="Close" disabled={busy}><X size={18} /></button>
          </div>
          <label><span>Manager name</span><input value={managerEditName} onChange={(event) => setManagerEditName(event.target.value)} required minLength={2} /></label>
          <label><span>Merchant</span><select value={managerEditCompany} onChange={(event) => setManagerEditCompany(event.target.value)} style={{ height: 42, border: "1px solid #dde3e0", borderRadius: 8, padding: "0 12px", background: "#fbfcfb", fontSize: 11 }}>{merchants.map((merchant) => <option key={merchant.id} value={merchant.id}>{merchant.name}</option>)}</select></label>
          <div className="modal-actions">
            <button type="button" className="secondary-button" disabled={busy} onClick={() => setEditingManager(null)}>Cancel</button>
            <button type="submit" className="primary-button" disabled={busy}>{busy && <LoaderCircle size={15} className="spinning" />}Save changes</button>
          </div>
        </form>
      </div>}

      {deletingManager && <div className="modal-backdrop" onMouseDown={(event) => { if (event.target === event.currentTarget && !busy) setDeletingManager(null); }}>
        <div className="new-modal" role="alertdialog" aria-modal="true" aria-label="Delete manager">
          <div className="modal-heading">
            <div><span className="modal-icon" style={{ background: "#fdeeee", color: "#dc2626" }}><Trash2 size={17} /></span><h2>Delete {deletingManager.name}?</h2><p>This permanently removes the account and its access to {merchantName(deletingManager.company_id)}. This cannot be undone.</p></div>
            <button type="button" className="icon-button" onClick={() => setDeletingManager(null)} aria-label="Close" disabled={busy}><X size={18} /></button>
          </div>
          <div className="modal-actions">
            <button type="button" className="secondary-button" disabled={busy} onClick={() => setDeletingManager(null)}>Cancel</button>
            <button type="button" className="primary-button" disabled={busy} onClick={() => void confirmDeleteManager()} style={{ background: "#dc2626" }}>{busy ? <LoaderCircle size={15} className="spinning" /> : <Trash2 size={15} />}Delete manager</button>
          </div>
        </div>
      </div>}

      {deleting && <div className="modal-backdrop" onMouseDown={(event) => { if (event.target === event.currentTarget && !busy) setDeleting(null); }}>
        <div className="new-modal" role="alertdialog" aria-modal="true" aria-label="Delete merchant">
          <div className="modal-heading">
            <div><span className="modal-icon" style={{ background: "#fdeeee", color: "#dc2626" }}><Trash2 size={17} /></span><h2>Delete {deleting.name}?</h2><p>This permanently removes the merchant and all of its manager and operator accounts. This cannot be undone.</p></div>
            <button type="button" className="icon-button" onClick={() => setDeleting(null)} aria-label="Close" disabled={busy}><X size={18} /></button>
          </div>
          <div className="modal-actions">
            <button type="button" className="secondary-button" disabled={busy} onClick={() => setDeleting(null)}>Cancel</button>
            <button type="button" className="primary-button" disabled={busy} onClick={() => void confirmDelete()} style={{ background: "#dc2626" }}>{busy ? <LoaderCircle size={15} className="spinning" /> : <Trash2 size={15} />}Delete merchant</button>
          </div>
        </div>
      </div>}
    </main>
  );
}


function MerchantTable({ merchants, loading, empty = "No merchants found.", onEdit, onDelete }: { merchants: Merchant[]; loading?: boolean; empty?: string; onEdit?: (merchant: Merchant) => void; onDelete?: (merchant: Merchant) => void }) {
  if (loading) return <div className="integration-loading">Loading merchants…</div>;
  if (!merchants.length) return <div className="sa-empty">{empty}</div>;
  return <Table className="sa-table"><thead><tr><th>Merchant</th><th>Website</th><th>Merchant ID</th><th>Status</th>{onEdit && <th>Actions</th>}</tr></thead><tbody>{merchants.map((merchant) => <tr key={merchant.id}><td><div className="sa-table-person"><span className="sa-table-logo"><MerchantLogo url={merchant.logo_url} size={34} /></span><div><strong>{merchant.name}</strong><small>Company account</small></div></div></td><td><a href={merchant.website} target="_blank" rel="noreferrer">{merchant.website}</a></td><td><code>{merchant.id}</code></td><td><span className="sa-status"><i />Active</span></td>{onEdit && <td><div style={{ display: "flex", gap: 6 }}><button type="button" className="secondary-button" aria-label={`Edit ${merchant.name}`} onClick={() => onEdit(merchant)}><Pencil size={14} /></button><button type="button" className="secondary-button" aria-label={`Delete ${merchant.name}`} onClick={() => onDelete?.(merchant)}><Trash2 size={14} /></button></div></td>}</tr>)}</tbody></Table>;
}
