"use client";

import {
  ArrowLeft,
  Building2,
  CheckCircle2,
  ExternalLink,
  Facebook,
  Instagram,
  LoaderCircle,
  Mail,
  MessageCircle,
  RefreshCw,
  ShieldCheck,
  Unplug,
  XCircle,
} from "lucide-react";
import { Suspense, useEffect, useState } from "react";
import Link from "next/link";
import Image from "next/image";
import { useSearchParams } from "next/navigation";
import { usePermissions } from "@/hooks/use-permissions";

const API_BASE = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

type IntegrationStatus = {
  vault_configured: boolean;
  gmail: {
    connected: boolean;
    email: string;
    configured: boolean;
  };
  meta: {
    connected: boolean;
    facebook_pages: { id: string; name: string }[];
    instagram_accounts: { id: string; username: string; page_name: string }[];
    whatsapp_configured: boolean;
    whatsapp_phone_number_id: string;
    whatsapp_phone_numbers: {
      id: string;
      display_phone_number: string;
      verified_name: string;
      waba_id: string;
      waba_name: string;
    }[];
    warnings: string[];
    configured: boolean;
    webhook_verify_configured: boolean;
    webhook_url: string;
    expires_at: string;
  };
};
type Company = {
  id: string;
  name: string;
  website: string;
  logo_url: string;
};

const DEFAULT_COMPANY_ID = "af27656e-a4f9-5c0b-9088-18f3214dcfca";

function authHeaders(contentType?: string): HeadersInit {
  const token = window.localStorage.getItem("omni_auth_token") ?? "";
  return {
    ...(contentType ? { "Content-Type": contentType } : {}),
    Authorization: `Bearer ${token}`,
  };
}

async function fetchIntegrationStatus(companyId: string): Promise<IntegrationStatus> {
  const response = await fetch(`${API_BASE}/api/integrations/status?company_id=${encodeURIComponent(companyId)}`, { cache: "no-store", headers: authHeaders() });
  const result = await response.json();
  if (!response.ok) throw new Error(result.detail || "Could not read integration status.");
  return result as IntegrationStatus;
}

function IntegrationsContent() {
  const { canManageIntegrations, isSuperAdmin } = usePermissions();
  const searchParams = useSearchParams();
  const companyId = searchParams.get("company_id") || DEFAULT_COMPANY_ID;
  const [status, setStatus] = useState<IntegrationStatus | null>(null);
  const [companies, setCompanies] = useState<Company[]>([]);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [busy, setBusy] = useState("");
  const [selectedPhoneNumberId, setSelectedPhoneNumberId] = useState("");
  const [smtpConfig, setSmtpConfig] = useState<{ host: string; port: number; username_configured: boolean; username: string | null; mail_from: string | null; password_configured: boolean; configured: boolean } | null>(null);
  const [smtpTestBusy, setSmtpTestBusy] = useState(false);
  const [smtpTestNotice, setSmtpTestNotice] = useState("");

  async function loadStatus(selectedCompanyId = companyId) {
    try {
      const result = await fetchIntegrationStatus(selectedCompanyId);
      setStatus(result);
      setSelectedPhoneNumberId(result.meta.whatsapp_phone_number_id);
      setError("");
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Could not read integration status.");
    }
  }

  useEffect(() => {
    let active = true;
    const connected = searchParams.get("connected");
    const callbackError = searchParams.get("error");
    void fetchIntegrationStatus(companyId).then((result) => {
      if (!active) return;
      setStatus(result);
      setSelectedPhoneNumberId(result.meta.whatsapp_phone_number_id);
      setError("");
      if (connected) {
        setNotice(
          connected === "meta"
            ? result.meta.whatsapp_phone_numbers.length
              ? "Meta authorized. Select the WhatsApp Business number to connect it."
              : "Meta authorized. No WhatsApp Business numbers were found; verify business permissions and account access."
            : "Gmail connection completed.",
        );
      }
      if (callbackError) {
        setError(`The ${callbackError === "meta" ? "Meta" : "Gmail"} connection failed. Check the API logs and provider redirect URI.`);
      }
      if (connected || callbackError) {
        window.history.replaceState(
          {},
          "",
          `${window.location.pathname}?company_id=${encodeURIComponent(companyId)}`,
        );
      }
    }).catch((reason) => {
      if (active) setError(reason instanceof Error ? reason.message : "Could not read integration status.");
    });
    return () => {
      active = false;
    };
  }, [companyId, searchParams]);

  useEffect(() => {
    let active = true;
    void fetch(`${API_BASE}/api/companies`, { cache: "no-store", headers: authHeaders() }).then(async (response) => {
      if (!response.ok) throw new Error("Could not load companies.");
      const result = (await response.json()) as Company[];
      if (active) setCompanies(result);
    }).catch((reason) => {
      if (active) setError(reason instanceof Error ? reason.message : "Could not load companies.");
    });
    return () => {
      active = false;
    };
  }, []);

  useEffect(() => {
    let active = true;
    void fetch(`${API_BASE}/api/email/config`, { cache: "no-store", headers: authHeaders() })
      .then(async (response) => {
        const result = await response.json();
        if (!response.ok) throw new Error(result.detail || "Could not load SMTP configuration.");
        if (active) setSmtpConfig(result);
      })
      .catch((reason) => {
        if (active) setError(reason instanceof Error ? reason.message : "Could not load SMTP configuration.");
      });
    return () => { active = false; };
  }, []);

  async function testSmtpConnection() {
    setSmtpTestBusy(true);
    setSmtpTestNotice("");
    setError("");
    try {
      const response = await fetch(`${API_BASE}/api/email/test`, { method: "POST", headers: authHeaders() });
      const result = await response.json();
      if (!response.ok) throw new Error(result.detail || "SMTP connection test failed.");
      setSmtpTestNotice("Gmail SMTP connection succeeded.");
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "SMTP connection test failed.");
    } finally {
      setSmtpTestBusy(false);
    }
  }

  function changeCompany(nextCompanyId: string) {
    window.history.replaceState(
      {},
      "",
      `${window.location.pathname}?company_id=${encodeURIComponent(nextCompanyId)}`,
    );
    setStatus(null);
    setNotice("");
  }

  async function disconnect(provider: "gmail" | "meta") {
    setBusy(provider);
    setError("");
    try {
      const response = await fetch(`${API_BASE}/api/integrations/${provider}?company_id=${encodeURIComponent(companyId)}`, { method: "DELETE", headers: authHeaders() });
      const result = await response.json();
      if (!response.ok) throw new Error(result.detail || `Could not disconnect ${provider}.`);
      setNotice(`${provider === "meta" ? "Meta" : "Gmail"} disconnected.`);
      await loadStatus();
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Disconnect failed.");
    } finally {
      setBusy("");
    }
  }

  async function syncGmail() {
    setBusy("sync");
    setError("");
    try {
      const response = await fetch(`${API_BASE}/api/integrations/sync?company_id=${encodeURIComponent(companyId)}`, { method: "POST", headers: authHeaders() });
      const result = await response.json();
      if (!response.ok) throw new Error(result.detail || "Gmail sync failed.");
      setNotice("Gmail inbox synced.");
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Gmail sync failed.");
    } finally {
      setBusy("");
    }
  }

  async function connectWhatsAppNumber() {
    if (!selectedPhoneNumberId) return;
    setBusy("whatsapp-number");
    setError("");
    try {
      const response = await fetch(`${API_BASE}/api/integrations/whatsapp/phone-number?company_id=${encodeURIComponent(companyId)}`, {
        method: "PUT",
        headers: authHeaders("application/json"),
        body: JSON.stringify({ phone_number_id: selectedPhoneNumberId }),
      });
      const result = await response.json();
      if (!response.ok) throw new Error(result.detail || "Could not connect the WhatsApp number.");
      setNotice("WhatsApp Business number connected. Incoming messages require the Meta webhook to be configured.");
      await loadStatus();
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Could not connect the WhatsApp number.");
    } finally {
      setBusy("");
    }
  }

  const canConnect = Boolean(status?.vault_configured);

  async function authorize(provider: "gmail" | "meta") {
    setBusy(provider);
    setError("");
    try {
      const response = await fetch(`${API_BASE}/api/integrations/${provider}/authorize?company_id=${encodeURIComponent(companyId)}`, {
        method: "POST",
        headers: authHeaders(),
        credentials: "include",
      });
      const result = await response.json();
      if (!response.ok) throw new Error(result.detail || `Could not connect ${provider}.`);
      window.location.assign(result.authorization_url as string);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : `Could not connect ${provider}.`);
      setBusy("");
    }
  }

  async function testSmtpConfig() {
    if (!smtpConfig?.host || !smtpConfig?.port) return;
    setSmtpTestBusy(true);
    setError("");
    setSmtpTestNotice("");
    try {
      const response = await fetch(`${API_BASE}/api/integrations/smtp/test?company_id=${encodeURIComponent(companyId)}`, {
        method: "POST",
        headers: authHeaders("application/json"),
        body: JSON.stringify(smtpConfig),
      });
      const result = await response.json();
      if (!response.ok) throw new Error(result.detail || "SMTP test failed.");
      setSmtpTestNotice("SMTP configuration test successful.");
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "SMTP test failed.");
    } finally {
      setSmtpTestBusy(false);
    }
  }

  return (
    <main className="settings-shell">
      <header className="settings-topbar">
        <Link className="settings-back" href="/"><ArrowLeft size={16} /> Back to inbox</Link>
        <Image
          className="settings-workspace-logo"
          src="/bytecode-developers-logo.png"
          width={3736}
          height={958}
          alt="Bytecode Developers"
          priority
        />
      </header>
      <div className="settings-content">
        <div className="settings-title">
          <div className="settings-title-icon"><Unplug size={21} /></div>
          <div><p className="eyebrow">WORKSPACE SETTINGS</p><h1>Channels & integrations</h1><p>Connect your customer channels to receive and reply to messages from one inbox.</p></div>
        </div>
        <div className="settings-company-bar">
          <label><Building2 size={15} /> Company
            <select value={companyId} onChange={(event) => changeCompany(event.target.value)}>
              {companies.map((company) => <option key={company.id} value={company.id}>{company.name}</option>)}
            </select>
          </label>
          <Link className="settings-company-link" href="/settings/companies">Manage companies</Link>
        </div>

        {!isSuperAdmin && <div className="integration-alert"><ShieldCheck size={16} /><span>Channel configuration is view-only for merchant administrators. Contact your super administrator to connect, disconnect, or sync channels.</span></div>}

        {!status && !error && <div className="integration-loading"><LoaderCircle size={18} /> Checking provider configuration…</div>}
        {error && <div className="integration-alert error-alert"><XCircle size={16} /><span>{error}</span><button onClick={() => void loadStatus()}>Retry</button></div>}
        {notice && <div className="integration-alert success-alert"><CheckCircle2 size={16} /><span>{notice}</span><button onClick={() => setNotice("")}>Dismiss</button></div>}
        <section className="integration-card">
          <div className="integration-card-header">
            <div className="provider-icon gmail-icon"><Mail size={20} /></div>
            <div className="provider-copy"><h2>Gmail / Google Workspace</h2><p>Sync incoming inbox mail and send replies from your connected mailbox.</p></div>
            <span className={`connection-badge ${status?.gmail.connected ? "is-connected" : ""}`}><i />{status?.gmail.connected ? "Connected" : "Not connected"}</span>
          </div>
          <div className="integration-card-body">
            {status?.gmail.connected ? (
              <div className="connected-account"><span><CheckCircle2 size={15} /> {status.gmail.email || "Google mailbox"}</span><button className="secondary-button" disabled={busy === "sync"} onClick={() => void syncGmail()}>{busy === "sync" ? <LoaderCircle size={14} /> : <RefreshCw size={14} />} Sync now</button></div>
            ) : <p className="provider-detail">Uses Google OAuth with read-only inbox access and send permission. You’ll authorize the mailbox in Google.</p>}
            <div className="integration-actions">
              {canManageIntegrations && status && !status.gmail.connected && (canConnect && status.gmail.configured ? <button className="primary-button" disabled={Boolean(busy)} onClick={() => void authorize("gmail")}><Mail size={15} /> Connect Gmail <ExternalLink size={13} /></button> : <button className="primary-button" disabled><Mail size={15} /> Connect Gmail <ExternalLink size={13} /></button>)}
              {canManageIntegrations && status?.gmail.connected && <button className="secondary-button danger-button" disabled={Boolean(busy)} onClick={() => void disconnect("gmail")}><Unplug size={14} /> Disconnect</button>}
              {status && !status.gmail.configured && <span className="setup-hint">Add Google OAuth client credentials to <code>backend\.env</code>.</span>}
            </div>
          </div>
        </section>

        <section className="integration-card">
          <div className="integration-card-header">
            <div className="provider-icon meta-icon"><Facebook size={19} /><Instagram size={16} /></div>
            <div className="provider-copy"><h2>Meta business messaging</h2><p>One Meta authorization covers Facebook Messenger, Instagram DMs, and WhatsApp Cloud API.</p></div>
            <span className={`connection-badge ${status?.meta.connected ? "is-connected" : ""}`}><i />{status?.meta.connected ? "Authorized" : "Not connected"}</span>
          </div>
          <div className="meta-channel-list">
            <div className="meta-channel-row"><span className="meta-channel-icon facebook-channel"><Facebook size={16} /></span><span className="meta-channel-copy"><strong>Facebook Messenger</strong><small>{status?.meta.facebook_pages.length ? status.meta.facebook_pages.map((page) => page.name).join(", ") : "Connect a Facebook Page with messaging enabled."}</small></span><span className={`channel-status ${status?.meta.facebook_pages.length ? "ready" : ""}`}>{status?.meta.facebook_pages.length ? "Ready" : "Needs setup"}</span></div>
            <div className="meta-channel-row"><span className="meta-channel-icon instagram-channel"><Instagram size={16} /></span><span className="meta-channel-copy"><strong>Instagram messages</strong><small>{status?.meta.instagram_accounts.length ? status.meta.instagram_accounts.map((account) => `@${account.username || account.page_name}`).join(", ") : "Requires a linked Instagram professional account."}</small></span><span className={`channel-status ${status?.meta.instagram_accounts.length ? "ready" : ""}`}>{status?.meta.instagram_accounts.length ? "Ready" : "Needs setup"}</span></div>
            <div className="meta-channel-row"><span className="meta-channel-icon whatsapp-channel"><MessageCircle size={16} /></span><span className="meta-channel-copy"><strong>WhatsApp Business</strong><small>{status?.meta.whatsapp_configured ? status.meta.whatsapp_phone_numbers.find((phone) => phone.id === status.meta.whatsapp_phone_number_id)?.display_phone_number || `Phone number ID ${status.meta.whatsapp_phone_number_id}` : status?.meta.whatsapp_phone_numbers.length ? `${status.meta.whatsapp_phone_numbers.length} number(s) available to connect` : "Authorize Meta to find your WhatsApp Business numbers."}</small></span><span className={`channel-status ${status?.meta.whatsapp_configured ? "ready" : ""}`}>{status?.meta.whatsapp_configured ? "Connected" : "Needs setup"}</span></div>
          </div>
          <div className="integration-card-body meta-card-body">
            <div className="integration-actions">
              {canManageIntegrations && status && !status.meta.connected && (canConnect && status.meta.configured ? <button className="primary-button" disabled={Boolean(busy)} onClick={() => void authorize("meta")}><MessageCircle size={15} /> Connect WhatsApp Business <ExternalLink size={13} /></button> : <button className="primary-button" disabled><MessageCircle size={15} /> Connect WhatsApp Business <ExternalLink size={13} /></button>)}
              {canManageIntegrations && status?.meta.connected && <button className="secondary-button" disabled={Boolean(busy)} onClick={() => void authorize("meta")}><RefreshCw size={14} /> Reauthorize Meta / find numbers</button>}
              {canManageIntegrations && status?.meta.connected && <button className="secondary-button danger-button" disabled={Boolean(busy)} onClick={() => void disconnect("meta")}><Unplug size={14} /> Disconnect</button>}
              {status && !status.meta.configured && <span className="setup-hint">Add the Meta app ID and secret to <code>backend\.env</code>.</span>}
            </div>
            {status?.meta.connected && status.meta.whatsapp_phone_numbers.length > 0 && (
              <div className="whatsapp-number-setup">
                <label htmlFor="whatsapp-phone-number">Add a WhatsApp Business mobile number</label>
                <div className="whatsapp-number-controls">
                  <select
                    id="whatsapp-phone-number"
                    value={selectedPhoneNumberId}
                    onChange={(event) => setSelectedPhoneNumberId(event.target.value)}
                    disabled={!canManageIntegrations || Boolean(busy)}
                  >
                    <option value="">Choose a registered mobile number</option>
                    {status.meta.whatsapp_phone_numbers.map((phone) => (
                      <option key={phone.id} value={phone.id}>
                        {phone.display_phone_number || phone.id}{phone.verified_name ? ` · ${phone.verified_name}` : ""}
                      </option>
                    ))}
                  </select>
                  <button
                    className="primary-button"
                    type="button"
                    disabled={!canManageIntegrations || !selectedPhoneNumberId || selectedPhoneNumberId === status.meta.whatsapp_phone_number_id || Boolean(busy)}
                    onClick={() => void connectWhatsAppNumber()}
                  >
                    {busy === "whatsapp-number" ? <LoaderCircle size={14} /> : <MessageCircle size={14} />}
                    {status.meta.whatsapp_configured ? "Switch number" : "Add mobile number"}
                  </button>
                </div>
                <p className="provider-detail">Choose a number registered to the authorized Meta WhatsApp Business Account. To add a new number, register it in WhatsApp Manager first, then reauthorize Meta to refresh this list.</p>
              </div>
            )}
            {status?.meta.connected && status.meta.whatsapp_phone_numbers.length === 0 && (
              <p className="provider-warning">No WhatsApp numbers were found. Reauthorize with WhatsApp Business Management access and confirm this Meta user can access a WhatsApp Business Account with a registered phone number.</p>
            )}
            {status?.meta.connected && status.meta.expires_at && <p className="provider-detail">Meta access token expires {new Date(status.meta.expires_at).toLocaleDateString()}.</p>}
            {status?.meta.warnings.map((warning) => <p className="provider-warning" key={warning}>{warning}</p>)}
            {status?.meta.connected && !status.meta.webhook_verify_configured && <p className="provider-warning">Set <code>META_WEBHOOK_VERIFY_TOKEN</code> and configure the webhook URL in the Meta Developer dashboard.</p>}
            {status?.meta.connected && <div className="webhook-details"><strong>Meta webhook callback</strong><code>{status.meta.webhook_url || "https://<your-public-host>/api/webhooks/meta"}</code><span>Set this callback URL and the matching verify token in Meta. The endpoint requires HTTPS and validates Meta’s request signature.</span></div>}
          </div>
        </section>

        <section className="integration-card smtp-settings-card">
          <div className="integration-card-header">
            <div className="provider-icon gmail-icon"><Mail size={20} /></div>
            <div className="provider-copy"><h2>Gmail SMTP delivery</h2><p>Use a Gmail address and App Password configured securely in <code>backend\.env</code>.</p></div>
            <span className={`connection-badge ${smtpConfig?.configured ? "is-connected" : ""}`}><i />{smtpConfig?.configured ? "Configured" : "Needs setup"}</span>
          </div>
          <div className="integration-card-body">
            {smtpTestNotice && <div className="integration-alert success-alert"><CheckCircle2 size={16} /><span>{smtpTestNotice}</span></div>}
            <div className="smtp-setting-grid">
              <div><small>SMTP host</small><strong>{smtpConfig?.host || "smtp.gmail.com"}</strong></div>
              <div><small>Port / encryption</small><strong>{smtpConfig?.port || 587} / STARTTLS</strong></div>
              <div><small>Username</small><strong>{smtpConfig?.username || "Not configured"}</strong></div>
              <div><small>Sender</small><strong>{smtpConfig?.mail_from || "Not configured"}</strong></div>
              <div><small>App Password</small><strong>{smtpConfig?.password_configured ? "••••••••••••" : "Not configured"}</strong></div>
            </div>
            <div className="integration-actions">
              <button type="button" className="secondary-button" disabled={smtpTestBusy || !smtpConfig?.configured} onClick={() => void testSmtpConnection()}>{smtpTestBusy ? <LoaderCircle size={14} /> : <RefreshCw size={14} />} Test SMTP connection</button>
              {!smtpConfig?.configured && <span className="setup-hint">Set <code>SMTP_USERNAME</code>, <code>SMTP_PASSWORD</code>, and <code>MAIL_FROM</code> in <code>backend\.env</code>.</span>}
            </div>
          </div>
        </section>

        <div className="integration-footnote"><ShieldCheck size={16} /><p>OAuth tokens are encrypted in the local provider vault. Keep <code>backend\.env</code> and <code>backend\.data</code> private, and use an HTTPS public webhook URL for Meta.</p></div>
        <a className="settings-doc-link" href="https://developers.facebook.com/docs/graph-api/webhooks/" target="_blank" rel="noreferrer">Meta webhook setup documentation <ExternalLink size={13} /></a>
      </div>
    </main>
  );
}

export default function IntegrationsPage() {
  return (
    <Suspense fallback={<div className="integration-loading"><LoaderCircle size={18} /> Loading channel settings…</div>}>
      <IntegrationsContent />
    </Suspense>
  );
}
