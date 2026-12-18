"use client";

import {
  ArrowLeft,
  Building2,
  Facebook,
  Instagram,
  Mail,
  MessageCircle,
  RefreshCw,
  Users,
} from "lucide-react";
import { useCallback, useEffect, useState } from "react";
import Image from "next/image";
import Link from "next/link";
import { useAuth } from "@/contexts/auth-context";

const API_BASE = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

function authHeaders(): HeadersInit {
  const token = window.localStorage.getItem("omni_auth_token") ?? "";
  return { Authorization: `Bearer ${token}` };
}

type Channel = "email" | "instagram" | "whatsapp" | "facebook";
type CompanyReport = {
  id: string;
  name: string;
  logo_url: string;
  conversation_count: number;
  message_count: number;
  unread_count: number;
  channels: Record<Channel, number>;
  integrations: Record<Channel, boolean>;
  locations: {
    countries: string[];
    cities: string[];
    locations: string[];
    ip_addresses: string[];
  };
};
type LatestMessage = {
  id: string;
  company_id: string;
  company_name: string;
  contact_name: string;
  channel: Channel;
  author: "customer" | "agent";
  text: string;
  created_at: string;
  ip_address: string;
  country: string;
  city: string;
  location: string;
};
type DashboardReport = {
  scope: string | null;
  totals: {
    companies: number;
    conversations: number;
    messages: number;
    unread: number;
  };
  channels: Record<Channel, number>;
  companies: CompanyReport[];
  latest_messages: LatestMessage[];
};
type WorkspaceSettings = {
  shared_inbox_enabled: boolean;
  active_company_id: string;
  companies: { id: string; name: string }[];
};

type MetricCardProps = {
  label: string;
  value: number;
  description: string;
  kind: "companies" | "conversations" | "messages" | "unread";
};

const channelLabels: Record<Channel, string> = {
  email: "Email",
  instagram: "Instagram",
  whatsapp: "WhatsApp",
  facebook: "Facebook",
};

function MetricCard({ label, value, description, kind }: MetricCardProps) {
  const [imageUrl, setImageUrl] = useState("");

  useEffect(() => {
    let active = true;
    const icon = new window.Image();
    icon.onload = () => {
      const canvas = document.createElement("canvas");
      canvas.width = 520;
      canvas.height = 216;
      const context = canvas.getContext("2d");
      if (!context || !active) return;

      context.fillStyle = "#ffffff";
      context.strokeStyle = "#e7ebe9";
      context.lineWidth = 2;
      context.beginPath();
      context.roundRect(1, 1, 518, 214, 24);
      context.fill();
      context.stroke();

      context.drawImage(icon, 18, 54, 96, 96);

      context.fillStyle = "#7f8985";
      context.font = "700 18px Arial, sans-serif";
      context.fillText(label.toUpperCase(), 140, 62);
      context.fillStyle = "#34413b";
      context.font = "800 50px Arial, sans-serif";
      context.fillText(String(value), 140, 130);
      context.fillStyle = "#9aa29e";
      context.font = "400 18px Arial, sans-serif";
      context.fillText(description, 140, 168);

      setImageUrl(canvas.toDataURL("image/png"));
    };
    icon.src = `/metric-${kind}.png`;

    return () => {
      active = false;
      icon.onload = null;
    };
  }, [description, kind, label, value]);

  return (
    imageUrl
      ? <Image className="metric-card-image" src={imageUrl} width={520} height={216} alt={`${label}: ${value}, ${description}`} unoptimized />
      : <span className="metric-card-placeholder" aria-hidden="true" />
  );
}

function ChannelIcon({ channel }: { channel: Channel }) {
  if (channel === "email") return <Mail size={15} />;
  if (channel === "instagram") return <Instagram size={15} />;
  if (channel === "whatsapp") return <MessageCircle size={15} />;
  return <Facebook size={15} />;
}

function formatTimestamp(value: string) {
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return value;
  return date.toLocaleString([], {
    month: "short",
    day: "numeric",
    hour: "numeric",
    minute: "2-digit",
  });
}

function uniqueLatestMessages(messages: LatestMessage[]) {
  return Array.from(
    new Map(messages.map((message) => [message.id, message])).values(),
  );
}

export function DashboardView() {
  const { user, loading: authLoading } = useAuth();
  const companyScopedUser = Boolean(user && user.role !== "super_admin" && user.role !== "owner");
  const [report, setReport] = useState<DashboardReport | null>(null);
  const [settings, setSettings] = useState<WorkspaceSettings | null>(null);
  const [scope, setScope] = useState(companyScopedUser ? user?.company_id ?? "all" : "all");
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);

  const loadReport = useCallback(async (selectedScope: string, signal?: AbortSignal) => {
    if (!user) return;

    setLoading(true);
    setError("");
    try {
      const query = selectedScope === "all" ? "" : `?company_id=${encodeURIComponent(selectedScope)}`;
      const [reportResponse, settingsResponse] = await Promise.all([
        fetch(`${API_BASE}/api/dashboard${query}`, { cache: "no-store", headers: authHeaders(), signal }),
        fetch(`${API_BASE}/api/workspace`, { cache: "no-store", headers: authHeaders(), signal }),
      ]);
      const [reportResult, settingsResult] = await Promise.all([
        reportResponse.json(),
        settingsResponse.json(),
      ]);
      if (!reportResponse.ok) throw new Error(reportResult.detail || "Could not load dashboard data.");
      if (!settingsResponse.ok) throw new Error(settingsResult.detail || "Could not load workspace settings.");
      const workspaceSettings = settingsResult as WorkspaceSettings;
      const reportData = reportResult as DashboardReport;
      setReport({
        ...reportData,
        latest_messages: uniqueLatestMessages(reportData.latest_messages),
      });
      setSettings(workspaceSettings);
    } catch (reason) {
      if (signal?.aborted) return;
      setError(reason instanceof Error ? reason.message : "Could not load dashboard data.");
    } finally {
      if (!signal?.aborted) setLoading(false);
    }
  }, [user]);

  useEffect(() => {
    if (authLoading || !user) return;

    const initialScope = companyScopedUser ? user.company_id : "all";
    const controller = new AbortController();
    const timer = window.setTimeout(() => {
      void loadReport(initialScope, controller.signal);
    }, 0);
    return () => {
      window.clearTimeout(timer);
      controller.abort();
    };
  }, [authLoading, companyScopedUser, user, loadReport]);

  const companyOptions = settings?.companies ?? [];
  const canViewAll = !companyScopedUser || Boolean(settings?.shared_inbox_enabled);

  function changeScope(nextScope: string) {
    setScope(nextScope);
    void loadReport(nextScope);
  }

  return (
    <div className="dashboard-content">
        <div className="dashboard-heading">
          <div>
            <p className="eyebrow">CUSTOMER SUPPORT REPORTS</p>
            <h1>Dashboard</h1>
            <p>Message activity and channel configuration across your workspace.</p>
          </div>
          <div className="dashboard-actions">
            <select
              aria-label="Dashboard company"
              value={scope}
              onChange={(event) => changeScope(event.target.value)}
              disabled={!settings || loading}
            >
              {canViewAll && <option value="all">All companies</option>}
              {companyOptions.map((company) => <option key={company.id} value={company.id}>{company.name}</option>)}
            </select>
            <button className="secondary-button" type="button" onClick={() => void loadReport(scope)} disabled={loading}>
              <RefreshCw size={14} className={loading ? "spinning" : ""} /> Refresh
            </button>
          </div>
        </div>

        {error && <div className="integration-alert error-alert"><span>{error}</span></div>}
        {loading && !report && <div className="integration-loading">Loading dashboard…</div>}
        {report && (
          <>
            <section className="metric-grid">
              <MetricCard label="Companies" value={report.totals.companies} description="in this report" kind="companies" />
              <MetricCard label="Conversations" value={report.totals.conversations} description="customer threads" kind="conversations" />
              <MetricCard label="Messages" value={report.totals.messages} description="across all channels" kind="messages" />
              <MetricCard label="Unread" value={report.totals.unread} description="awaiting response" kind="unread" />
            </section>

            <section className="dashboard-grid">
              <div className="dashboard-card channel-report">
                <div className="dashboard-card-heading"><div><h2>Messages by channel</h2><p>All connected and local customer messages.</p></div></div>
                <div className="channel-report-list">
                  {(Object.keys(channelLabels) as Channel[]).map((channel) => (
                    <div className={`channel-report-row channel-${channel}`} key={channel}>
                      <span><ChannelIcon channel={channel} />{channelLabels[channel]}</span>
                      <strong>{report.channels[channel]}</strong>
                    </div>
                  ))}
                </div>
              </div>

              <div className="dashboard-card company-report">
                <div className="dashboard-card-heading"><div><h2>Company channels</h2><p>Message totals and integration status.</p></div></div>
                <div className="company-report-list">
                  {report.companies.map((company) => (
                    <article key={company.id}>
                      <div className="company-report-title">
                        {company.logo_url
                          ? <Image src={company.logo_url} width={34} height={34} alt="" unoptimized />
                          : <Building2 size={18} />}
                        <span><strong>{company.name}</strong><small>{company.conversation_count} conversations · {company.message_count} messages</small></span>
                      </div>
                      <div className="company-channel-grid">
                        {(Object.keys(channelLabels) as Channel[]).map((channel) => (
                          <span key={channel} className={company.integrations[channel] ? "configured" : ""}>
                            <ChannelIcon channel={channel} />
                            {channelLabels[channel]}
                            <b>{company.channels[channel]}</b>
                          </span>
                        ))}
                      </div>
                      <div className="company-location-summary">
                        <span><b>Country</b>{company.locations.countries.join(", ") || "Unavailable"}</span>
                        <span><b>City</b>{company.locations.cities.join(", ") || "Unavailable"}</span>
                        <span><b>Location</b>{company.locations.locations.join(", ") || "Unavailable"}</span>
                        <span><b>IP</b>{company.locations.ip_addresses.join(", ") || "Unavailable"}</span>
                      </div>
                    </article>
                  ))}
                </div>
              </div>
            </section>

            <section className="dashboard-card latest-card">
              <div className="dashboard-card-heading">
                <div><h2>Latest 10 messages</h2><p>Newest customer and agent activity in this report.</p></div>
                <span className="latest-count"><Users size={14} />{report.latest_messages.length}</span>
              </div>
              <div className="latest-message-list">
                {report.latest_messages.map((message) => (
                  <article key={message.id}>
                    <span className={`latest-channel channel-${message.channel}`}><ChannelIcon channel={message.channel} /></span>
                    <div>
                      <strong>{message.contact_name}<small>{message.company_name}</small></strong>
                      <p>{message.text}</p>
                    </div>
                    <span className="latest-meta"><b>{message.author === "customer" ? "Customer" : "Agent"}</b><small>{formatTimestamp(message.created_at)}</small></span>
                    <div className="latest-location">
                      <span>{message.country || "Country unavailable"}</span>
                      <span>{message.city || "City unavailable"}</span>
                      <span>{message.location || "Location unavailable"}</span>
                      <code>{message.ip_address || "IP unavailable"}</code>
                    </div>
                  </article>
                ))}
                {report.latest_messages.length === 0 && <p className="dashboard-empty">No messages are available for this report.</p>}
              </div>
            </section>
          </>
        )}
    </div>
  );
}

export default function DashboardPage() {
  const { user } = useAuth();

  return (
    <main className="settings-shell dashboard-shell">
      <header className="settings-topbar">
        <Link className="settings-back" href="/"><ArrowLeft size={16} /> Back to inbox</Link>
        <Link className="settings-company-link" href="/settings/companies">Workspace settings</Link>
      </header>
      <DashboardView key={`${user?.id ?? "anonymous"}:${user?.company_id ?? ""}:${user?.role ?? ""}`} />
    </main>
  );
}
