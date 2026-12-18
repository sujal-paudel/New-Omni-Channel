"use client";

import {
  ArrowLeft,
  AtSign,
  Bot,
  Building2,
  CheckCheck,
  ChevronDown,
  Facebook,
  Inbox,
  Instagram,
  Link2,
  LoaderCircle,
  Mail,
  MessageCircle,
  Plus,
  Search,
  Send,
  Sparkles,
  Users,
  X,
  Trash2,
} from "lucide-react";
import { Fragment, FormEvent, useEffect, useMemo, useRef, useState } from "react";
import { useRouter } from "next/navigation";
import Image from "next/image";
import { DashboardView } from "@/features/analytics/dashboard-view";
import { MailView } from "@/features/mail/mail-view";
import { useAuth } from "@/contexts/auth-context";
import { SignOutButton } from "@/components/layout/sign-out-button";

type Channel = "instagram" | "email" | "whatsapp" | "facebook";
type Message = {
  id: string;
  conversation_id: string;
  text: string;
  author: "customer" | "agent";
  created_at: string;
};
type Conversation = {
  id: string;
  company_id: string;
  name: string;
  email: string;
  channel: Channel;
  avatar: string;
  preview: string;
  time: string;
  unread: number;
  status: string;
  source?: "demo" | "manual" | "provider";
  company?: string;
  messages: Message[];
};
type WhatsAppTemplateResult = {
  conversation_id: string;
  name: string;
  sent: boolean;
  error?: string;
  conversation?: Conversation;
};
type FilterKey = "all" | Channel;
type ApiState = "connecting" | "connected" | "demo" | "offline";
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
  ai_auto_reply_chats: Record<string, boolean>;
  shared_inbox_allowed: boolean;
  ai_auto_reply_allowed: boolean;
};

const API_BASE = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";
const DEFAULT_COMPANY_ID = "bytecode-developers";

function authHeaders(): Record<string, string> {
  const token = window.localStorage.getItem("omni_auth_token") ?? "";
  return { Authorization: `Bearer ${token}` };
}

const filterItems: { key: FilterKey; label: string }[] = [
  { key: "all", label: "All inbox" },
  { key: "email", label: "Email" },
  { key: "instagram", label: "Instagram" },
  { key: "whatsapp", label: "WhatsApp" },
  { key: "facebook", label: "Facebook" },
];

function ChannelIcon({ channel, size = 14 }: { channel: Channel; size?: number }) {
  if (channel === "instagram") return <Instagram size={size} />;
  if (channel === "facebook") return <Facebook size={size} />;
  if (channel === "whatsapp") return <MessageCircle size={size} />;
  return <AtSign size={size} />;
}

function FilterIcon({ channel }: { channel: FilterKey }) {
  if (channel === "all") return <Inbox size={16} />;
  if (channel === "email") return <Mail size={16} />;
  if (channel === "instagram") return <Instagram size={16} />;
  if (channel === "whatsapp") return <MessageCircle size={16} />;
  return <Facebook size={16} />;
}

function companyLogoUrl(company: Company) {
  return company.id === DEFAULT_COMPANY_ID
    ? "/bytecode-developers-mark.png"
    : company.logo_url;
}

function dayLabel(value: string) {
  const parsed = new Date(value);
  const date = Number.isNaN(parsed.getTime()) ? new Date() : parsed;
  const today = new Date();
  const label = new Intl.DateTimeFormat("en", { month: "long", day: "numeric", year: date.getFullYear() === today.getFullYear() ? undefined : "numeric" }).format(date);
  return date.toDateString() === today.toDateString() ? `Today, ${label}` : label;
}

function listTime(value: string) {
  if (!/^\d{4}-/.test(value)) return value;
  const date = new Date(value);
  return date.toDateString() === new Date().toDateString() ? formatTime(value) : date.toLocaleDateString("en", { month: "short", day: "numeric" });
}

function formatTime(value: string) {
  if (/^\d{1,2}:\d{2}$/.test(value)) return value;
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return value;
  return date.toLocaleTimeString([], { hour: "numeric", minute: "2-digit" });
}

function uniqueConversations(conversations: Conversation[]) {
  return Array.from(
    new Map(conversations.map((conversation) => [conversation.id, conversation])).values(),
  );
}

export default function InboxPage() {
  const router = useRouter();
  const { user, loading: authLoading } = useAuth();
  const [conversations, setConversations] = useState<Conversation[]>([]);
  const [companies, setCompanies] = useState<Company[]>([]);
  const [workspaceSettings, setWorkspaceSettings] = useState<WorkspaceSettings>({
    shared_inbox_enabled: false,
    active_company_id: "",
    ai_auto_reply_enabled: false,
    ai_auto_reply_chats: {},
    shared_inbox_allowed: false,
    ai_auto_reply_allowed: false,
  });
  const [workspaceView, setWorkspaceView] = useState<"dashboard" | "inbox">("dashboard");
  const [companyFilter, setCompanyFilter] = useState("all");
  const [selectedId, setSelectedId] = useState("");
  const [filter, setFilter] = useState<FilterKey>("all");
  const [search, setSearch] = useState("");
  const [draft, setDraft] = useState("");
  const [apiState, setApiState] = useState<ApiState>("connecting");
  const [apiNotice, setApiNotice] = useState("");
  const [sending, setSending] = useState(false);
  const [generatingReply, setGeneratingReply] = useState(false);
  const [autoReplyBusy, setAutoReplyBusy] = useState(false);
  const [showNew, setShowNew] = useState(false);
  const [newName, setNewName] = useState("");
  const [newEmail, setNewEmail] = useState("");
  const [newChannel, setNewChannel] = useState<Channel>("email");
  const [newCompanyId, setNewCompanyId] = useState("");
  const [mobileThread, setMobileThread] = useState(false);
  const [showCampaign, setShowCampaign] = useState(false);
  const [campaignRecipientIds, setCampaignRecipientIds] = useState<string[]>([]);
  const [campaignTemplateName, setCampaignTemplateName] = useState("");
  const [campaignLanguage, setCampaignLanguage] = useState("en_US");
  const [campaignParameters, setCampaignParameters] = useState("");
  const [campaignOptInConfirmed, setCampaignOptInConfirmed] = useState(false);
  const [campaignBusy, setCampaignBusy] = useState(false);
  const [campaignError, setCampaignError] = useState("");
  const [campaignResults, setCampaignResults] = useState<WhatsAppTemplateResult[] | null>(null);
  const bottomRef = useRef<HTMLDivElement>(null);
  const [mailboxCompanyId, setMailboxCompanyId] = useState("");
  const [historyBusy, setHistoryBusy] = useState(false);
  const [historyNotice, setHistoryNotice] = useState("");
  const localIdSequence = useRef(0);

  useEffect(() => {
    if (authLoading) return;
    if (!user) {
      router.replace("/login");
      return;
    }
    if (user.role === "super_admin" || user.role === "owner") {
      router.replace("/super-admin");
    }
  }, [authLoading, user, router]);

  useEffect(() => {
    if (authLoading || !user) return;

    let active = true;
    const companyScopedUser = user.role !== "super_admin" && user.role !== "owner";
    setCompanies([]);
    setConversations([]);
    setSelectedId("");
    setWorkspaceSettings({
      shared_inbox_enabled: false,
      active_company_id: companyScopedUser ? user.company_id : "",
      ai_auto_reply_enabled: false,
      ai_auto_reply_chats: {},
      shared_inbox_allowed: false,
      ai_auto_reply_allowed: false,
    });
    setCompanyFilter(companyScopedUser ? user.company_id : "all");

    const loadInbox = async () => {
      try {
        const workspaceResponse = await fetch(`${API_BASE}/api/workspace`, { cache: "no-store", headers: authHeaders() });
        if (!workspaceResponse.ok) throw new Error("The workspace settings could not be reached.");
        const { companies: visible, ...workspaceData } = (await workspaceResponse.json()) as WorkspaceSettings & { companies: Company[] };
        const response = await fetch(`${API_BASE}/api/conversations`, { cache: "no-store", headers: authHeaders() });
        if (!response.ok) throw new Error("The inbox service could not be reached.");
        const data = (await response.json()) as Conversation[];
        const healthResponse = await fetch(`${API_BASE}/health`, { cache: "no-store" });
        if (!healthResponse.ok) throw new Error("The inbox health check failed.");
        const health = (await healthResponse.json()) as { database: string };
        if (!active) return;
        setCompanies(visible);
        // Keep the current filter across refreshes unless that inbox is no longer shared.
        setCompanyFilter((current) => {
          if (current === "all" && workspaceData.shared_inbox_enabled) return current;
          return visible.some((company) => company.id === current) ? current : user.company_id;
        });
        setWorkspaceSettings(workspaceData);
        const uniqueData = uniqueConversations(data);
        setConversations(uniqueData);
        setSelectedId((current) => uniqueData.some((item) => item.id === current) ? current : uniqueData[0]?.id ?? "");
        setApiState(health.database === "rushdb" ? "connected" : "demo");
      } catch {
        if (active) setApiState("offline");
      }
    };
    void loadInbox();
    const refreshTimer = window.setInterval(() => void loadInbox(), 30000);
    return () => {
      active = false;
      window.clearInterval(refreshTimer);
    };
  }, [authLoading, user]);

  useEffect(() => {
    if (authLoading || !user?.company_id) return;
    let active = true;
    void fetch(`${API_BASE}/api/mail/${encodeURIComponent(user.company_id)}/profile`, { cache: "no-store", headers: authHeaders() })
      .then((response) => {
        if (active) setMailboxCompanyId(response.ok ? user.company_id : "");
      })
      .catch(() => undefined);
    return () => {
      active = false;
    };
  }, [authLoading, user]);

  const companyConversations = useMemo(
    () => companyFilter === "all"
      ? conversations
      : conversations.filter((conversation) => conversation.company_id === companyFilter),
    [companyFilter, conversations],
  );
  const visibleConversations = useMemo(() => {
    const query = search.trim().toLowerCase();
    return companyConversations.filter((conversation) => {
      const channelMatch = filter === "all" || conversation.channel === filter;
      const searchMatch =
        !query ||
        `${conversation.name} ${conversation.email} ${conversation.company ?? ""} ${conversation.preview}`
          .toLowerCase()
          .includes(query);
      return channelMatch && searchMatch;
    });
  }, [companyConversations, filter, search]);

  const eligibleWhatsAppContacts = useMemo(
    () => companyConversations.filter(
      (conversation) =>
        conversation.channel === "whatsapp"
        && conversation.source === "provider"
        && conversation.company_id === user?.company_id,
    ),
    [companyConversations, user],
  );
  // On a Facebook or Instagram tab the open chat always belongs to that channel.
  const chatTab = filter === "facebook" || filter === "instagram" ? filter : null;
  const selectable = chatTab ? companyConversations.filter((conversation) => conversation.channel === chatTab) : companyConversations;
  const resolvedSelectedId = (companyFilter !== "all" || chatTab)
    && !selectable.some((conversation) => conversation.id === selectedId)
    ? selectable[0]?.id ?? ""
    : selectedId;
  const selected = conversations.find((conversation) => conversation.id === resolvedSelectedId);
  const selectedCompany = companies.find((company) => company.id === selected?.company_id);
  const selectedFilterCompany = companies.find((company) => company.id === companyFilter);
  const companyMessageCounts = useMemo(
    () => Object.fromEntries(
      companies.map((company) => [
        company.id,
        conversations
          .filter((conversation) => conversation.company_id === company.id)
          .reduce((count, conversation) => count + conversation.messages.length, 0),
      ]),
    ),
    [companies, conversations],
  );

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [selectedId, selected?.messages.length]);

  async function loadHistory() {
    if (!user || historyBusy) return;
    setHistoryBusy(true);
    setHistoryNotice("");
    try {
      const response = await fetch(`${API_BASE}/api/meta/history?company_id=${encodeURIComponent(user.company_id)}`, { method: "POST", headers: authHeaders() });
      const result = await response.json();
      if (!response.ok) throw new Error(result.detail || "Could not load history.");
      const listResponse = await fetch(`${API_BASE}/api/conversations`, { cache: "no-store", headers: authHeaders() });
      if (!listResponse.ok) throw new Error("History loaded. Refresh the page to see it.");
      setConversations(uniqueConversations((await listResponse.json()) as Conversation[]));
      setHistoryNotice(result.new_messages ? `${result.new_messages} older messages added.` : "No new messages found.");
    } catch (reason) {
      setHistoryNotice(reason instanceof Error ? reason.message : "Could not load history.");
    } finally {
      setHistoryBusy(false);
    }
  }

  async function deleteFromInbox(conversation: Conversation, messageId?: string) {
    const what = messageId ? "this message" : `the chat with ${conversation.name}`;
    if (!window.confirm(`Delete ${what} from your inbox? The customer keeps their copy.`)) return;
    setApiNotice("");
    try {
      const path = `/api/conversations/${conversation.id}${messageId ? `/messages/${messageId}` : ""}`;
      const response = await fetch(`${API_BASE}${path}`, { method: "DELETE", headers: authHeaders() });
      if (!response.ok) throw new Error((await response.json()).detail || "Could not delete.");
      setConversations((items) => messageId
        ? items.map((item) => {
          if (item.id !== conversation.id) return item;
          const messages = item.messages.filter((message) => message.id !== messageId);
          return { ...item, messages, preview: messages.at(-1)?.text ?? "No messages" };
        })
        : items.filter((item) => item.id !== conversation.id));
      if (!messageId) setMobileThread(false);
    } catch (reason) {
      setApiNotice(reason instanceof Error ? reason.message : "Could not delete.");
    }
  }

  function updateConversation(next: Conversation) {
    setConversations((items) => [next, ...items.filter((item) => item.id !== next.id)]);
  }

  function nextLocalId(prefix: string) {
    localIdSequence.current += 1;
    return `${prefix}-${localIdSequence.current}`;
  }

  function openNewConversation() {
    const companyId = companyFilter === "all" ? user?.company_id ?? "" : companyFilter;
    if (!companyId) return;
    setNewCompanyId(companyId);
    setShowNew(true);
  }

  async function sendMessage(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const text = draft.trim();
    if (!text || !selected || sending) return;
    setSending(true);
    const localMessage: Message = {
      id: nextLocalId("local"),
      conversation_id: selected.id,
      text,
      author: "agent",
      created_at: new Date().toISOString(),
    };
    const localConversation = {
      ...selected,
      preview: text,
      time: "now",
      messages: [...selected.messages, localMessage],
    };
    setDraft("");
    updateConversation(localConversation);
    setApiNotice("");

    try {
      const response = await fetch(`${API_BASE}/api/conversations/${selected.id}/messages`, {
        method: "POST",
        headers: { ...authHeaders(), "Content-Type": "application/json" },
        body: JSON.stringify({ text }),
      });
      if (!response.ok) {
        const failure = await response.json();
        setConversations((items) => items.map((item) => item.id === selected.id ? selected : item));
        setApiNotice(failure.detail || "The provider did not accept the message.");
        return;
      }
      const saved = (await response.json()) as Conversation;
      updateConversation(saved);
    } catch {
      setConversations((items) => items.map((item) => item.id === selected.id ? selected : item));
      setApiState("offline");
      setApiNotice("Message not sent. Check the API and channel connection, then try again.");
    } finally {
      setSending(false);
    }
  }

  async function generateAIReply() {
    if (!selected || generatingReply) return;
    setGeneratingReply(true);
    setApiNotice("");
    try {
      const response = await fetch(`${API_BASE}/api/conversations/${selected.id}/ai-reply`, {
        method: "POST",
        headers: authHeaders(),
      });
      const result = await response.json();
      if (!response.ok) throw new Error(result.detail || "AI reply generation failed.");
      setDraft(result.text as string);
    } catch (reason) {
      setApiNotice(reason instanceof Error ? reason.message : "AI reply generation failed.");
    } finally {
      setGeneratingReply(false);
    }
  }

  // Without a conversation this is the main switch, which sets every chat.
  async function setAutoReply(enabled: boolean, conversation?: Conversation) {
    if (autoReplyBusy || !user) return;
    setAutoReplyBusy(true);
    setApiNotice("");
    try {
      const path = conversation ? `/api/conversations/${conversation.id}/auto-reply` : `/api/features/${encodeURIComponent(user.company_id)}`;
      const response = await fetch(`${API_BASE}${path}`, {
        method: "PUT",
        headers: { ...authHeaders(), "Content-Type": "application/json" },
        body: JSON.stringify(conversation ? { enabled } : { ai_auto_reply_enabled: enabled }),
      });
      const result = await response.json();
      if (!response.ok) throw new Error(result.detail || "Could not update AI auto-reply.");
      setWorkspaceSettings((settings) => ({ ...settings, ai_auto_reply_enabled: Boolean(result.ai_auto_reply_enabled), ai_auto_reply_chats: result.ai_auto_reply_chats ?? {} }));
    } catch (reason) {
      setApiNotice(reason instanceof Error ? reason.message : "Could not update AI auto-reply.");
    } finally {
      setAutoReplyBusy(false);
    }
  }

  async function createConversation(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const name = newName.trim();
    const email = newEmail.trim();
    if (!name || !email) return;
    const conversation: Conversation = {
      id: nextLocalId("conv"),
      company_id: newCompanyId,
      name,
      email,
      channel: newChannel,
      avatar: name.split(/\s+/).slice(0, 2).map((part) => part[0]).join("").toUpperCase(),
      preview: "New conversation",
      time: "now",
      unread: 0,
      status: "open",
      source: "manual",
      messages: [],
    };
    let created = conversation;
    try {
      const response = await fetch(`${API_BASE}/api/conversations`, {
        method: "POST",
        headers: { ...authHeaders(), "Content-Type": "application/json" },
        body: JSON.stringify({ name, email, channel: newChannel, company_id: newCompanyId }),
      });
      if (!response.ok) throw new Error("The conversation could not be saved.");
      created = (await response.json()) as Conversation;
      updateConversation(created);
    } catch {
      updateConversation(conversation);
      setApiState("offline");
      setApiNotice("Conversation created locally. Start the Python API to save it to your workspace.");
    }
    setSelectedId(created.id);
    setMobileThread(true);
    setNewName("");
    setNewEmail("");
    setShowNew(false);
  }

  function openCampaign() {
    setCampaignRecipientIds([]);
    setCampaignTemplateName("");
    setCampaignLanguage("en_US");
    setCampaignParameters("");
    setCampaignOptInConfirmed(false);
    setCampaignError("");
    setCampaignResults(null);
    setShowCampaign(true);
  }

  async function sendWhatsAppTemplates(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!campaignRecipientIds.length || !campaignTemplateName.trim() || !campaignOptInConfirmed) return;
    setCampaignBusy(true);
    setCampaignError("");
    try {
      const bodyParameters = campaignParameters
        .split(/\r?\n/)
        .map((parameter) => parameter.trim())
        .filter(Boolean);
      const response = await fetch(`${API_BASE}/api/whatsapp/templates/send`, {
        method: "POST",
        headers: { ...authHeaders(), "Content-Type": "application/json" },
        body: JSON.stringify({
          conversation_ids: campaignRecipientIds,
          template_name: campaignTemplateName.trim(),
          language_code: campaignLanguage.trim(),
          body_parameters: bodyParameters,
          confirmed_opt_in: campaignOptInConfirmed,
        }),
      });
      const result = await response.json();
      if (!response.ok) throw new Error(result.detail || "WhatsApp template send failed.");
      const results = result.results as WhatsAppTemplateResult[];
      setCampaignResults(results);
      setConversations((items) => items.map((item) => {
        const updated = results.find(
          (entry) => entry.sent && entry.conversation_id === item.id && entry.conversation,
        );
        return updated?.conversation ?? item;
      }));
    } catch (reason) {
      setCampaignError(reason instanceof Error ? reason.message : "WhatsApp template send failed.");
    } finally {
      setCampaignBusy(false);
    }
  }

  function resetCampaignResults() {
    setCampaignResults(null);
    setCampaignError("");
  }

  function selectConversation(conversation: Conversation) {
    setSelectedId(conversation.id);
    setMobileThread(true);
    if (conversation.unread) {
      setConversations((items) =>
        items.map((item) => item.id === conversation.id ? { ...item, unread: 0 } : item),
      );
    }
  }

  // The Email tab turns into the full mailbox for the company that has one.
  const showMailbox = filter === "email" && Boolean(mailboxCompanyId) && companyFilter === mailboxCompanyId;
  const canManageWorkspaceFeatures = user?.role === "manager" || user?.role === "admin";
  const autoReplyLocked = autoReplyBusy || !canManageWorkspaceFeatures || !workspaceSettings.ai_auto_reply_allowed;
  const autoReplyLockedReason = workspaceSettings.ai_auto_reply_allowed ? undefined : "Not enabled by your super administrator";
  const chatAutoReply = workspaceSettings.ai_auto_reply_chats[selected?.id ?? ""] ?? workspaceSettings.ai_auto_reply_enabled;
  const chatOverrideCount = conversations.filter((conversation) => conversation.id in workspaceSettings.ai_auto_reply_chats).length;
  const todayLabel = new Intl.DateTimeFormat("en", {
    weekday: "long",
    month: "long",
    day: "numeric",
  }).format(new Date());
  const connectionLabel = {
    connecting: "Connecting to inbox…",
    connected: "Connected to database",
    demo: "Demo data · resets when API stops",
    offline: "Offline · showing local preview",
  }[apiState];

  if (authLoading) return <div className="integration-loading">Loading account…</div>;
  if (!user) return null;
  if (user.role === "super_admin" || user.role === "owner") return <div className="integration-loading">Opening super admin panel…</div>;

  const workspaceHeader = (
        <header className="inbox-header">
          <div className="workspace-picker">
            <div className="workspace-identity">
              {selectedFilterCompany?.logo_url
                ? <Image className="workspace-company-logo" src={companyLogoUrl(selectedFilterCompany)} width={40} height={40} alt="" unoptimized />
                : <span className="workspace-product-mark" aria-label="Omni Channel Desk"><X size={18} strokeWidth={2.5} /></span>}
              <span>{selectedFilterCompany ? `${selectedFilterCompany.name} customer support inbox` : "Customer support inbox"}</span>
            </div>
            <select
              className="company-filter-select"
              aria-label="Filter inbox by company"
              value={companyFilter}
              onChange={(event) => setCompanyFilter(event.target.value)}
            >
              {workspaceSettings.shared_inbox_enabled && <option value="all">All companies</option>}
              {companies.map((company) => <option value={company.id} key={company.id}>{company.name}</option>)}
            </select>
          </div>
        </header>
  );
  const channelTabs = (
        <div className="inbox-tabs" role="tablist" aria-label="Filter by channel">
          {filterItems.map((item) => (
            <button
              key={item.key}
              className={filter === item.key ? "inbox-tab selected" : "inbox-tab"}
              onClick={() => setFilter(item.key)}
              role="tab"
              aria-label={item.label}
              aria-selected={filter === item.key}
              data-tooltip={item.label}
            >
              <FilterIcon channel={item.key} />
              <span aria-hidden="true">{item.key === "all" ? companyConversations.length : companyConversations.filter((conversation) => conversation.channel === item.key).length}</span>
            </button>
          ))}
        </div>
  );

  return (
    <main className="app-shell">
      <aside className="icon-rail">
        <div className="brand-mark" title="Omni Channel Desk" aria-label="Omni Channel Desk">
          <X size={20} strokeWidth={2.5} />
        </div>
        <div className="rail-group">
          <button
            className={`rail-button ${workspaceView === "dashboard" ? "active" : ""}`}
            aria-label="Dashboard"
            title="Dashboard"
            onClick={() => setWorkspaceView("dashboard")}
          >
            <Image className="dashboard-rail-icon" src="/dashboard-icon.png" width={24} height={24} alt="" unoptimized />
          </button>
          <button
            className={`rail-button ${workspaceView === "inbox" ? "active" : ""}`}
            aria-label="Customer support inbox"
            title="Customer support inbox"
            onClick={() => setWorkspaceView("inbox")}
          >
            <AtSign size={19} />
          </button>
          {companies.map((company) => (
            <button
              key={company.id}
              className={`rail-button company-rail-button ${companyFilter === company.id ? "active" : ""}`}
              aria-label={`${company.name} customer support inbox`}
              title={`${company.name} · ${companyMessageCounts[company.id] ?? 0} messages`}
              onClick={() => {
                setCompanyFilter(company.id);
                setWorkspaceView("inbox");
              }}
            >
              {company.logo_url
                ? <Image src={companyLogoUrl(company)} width={28} height={28} alt="" unoptimized />
                : <Building2 size={18} />}
              <span className="rail-count">{companyMessageCounts[company.id] ?? 0}</span>
            </button>
          ))}
          {canManageWorkspaceFeatures && <button className="rail-button" aria-label="Team" title="Team" onClick={() => router.push("/team")}><Users size={19} /></button>}
          <button className="rail-button" aria-label="Companies" title="Companies" onClick={() => router.push("/settings/companies")}><Building2 size={19} /></button>
          <button className="rail-button" aria-label="Channels" title="Channels & integrations" onClick={() => router.push("/settings/integrations")}><Link2 size={19} /></button>
        </div>
        <div className="rail-footer">
          <SignOutButton />
        </div>
      </aside>

      {workspaceView === "dashboard" ? (
        <DashboardView key={`${user?.id ?? "anonymous"}:${user?.company_id ?? ""}:${user?.role ?? ""}`} />
      ) : showMailbox ? (
        <MailView
          key={mailboxCompanyId}
          companyId={mailboxCompanyId}
          panelHeader={<>
            {workspaceHeader}
            <div className="inbox-title-row">
              <div><p className="eyebrow">{todayLabel.toUpperCase()}</p><h1>Inbox</h1></div>
            </div>
            {channelTabs}
          </>}
        />
      ) : (
        <>
      <section className={`inbox-panel ${mobileThread ? "mobile-hidden" : ""}`}>
        {workspaceHeader}
        <div className="inbox-title-row">
          <div><p className="eyebrow">{todayLabel.toUpperCase()}</p><h1>Inbox <span className="inbox-total">{companyConversations.length}</span></h1></div>
          <div className="inbox-title-actions">
            {eligibleWhatsAppContacts.length > 0 && <button className="secondary-button whatsapp-campaign-button" onClick={openCampaign} title={`${eligibleWhatsAppContacts.length} eligible WhatsApp contacts`}><MessageCircle size={14} /> WhatsApp</button>}
            <button className="primary-button new-conversation" onClick={openNewConversation}><Plus size={16} /> New</button>
          </div>
        </div>
        <div className="inbox-search">
          <Search size={16} />
          <input value={search} onChange={(event) => setSearch(event.target.value)} placeholder="Search conversations..." aria-label="Search conversations" />
          {search && <button type="button" className="search-clear" onClick={() => setSearch("")} aria-label="Clear search"><X size={14} /></button>}
        </div>
        {channelTabs}
        <div className="conversation-list">
          {user.company_id && (companyFilter === "all" || companyFilter === user.company_id) && (
            <div className="auto-reply-main">
              <button
                className={`auto-reply-toggle ${workspaceSettings.ai_auto_reply_enabled ? "enabled" : ""}`}
                type="button"
                role="switch"
                aria-checked={workspaceSettings.ai_auto_reply_enabled}
                onClick={() => void setAutoReply(!workspaceSettings.ai_auto_reply_enabled)}
                disabled={autoReplyLocked}
                title={autoReplyLockedReason}
              >
                <Bot size={14} />
                <span>AI auto-reply · all chats</span>
                <strong>{workspaceSettings.ai_auto_reply_enabled ? "ON" : "OFF"}</strong>
                <i aria-hidden="true" />
              </button>
              {chatOverrideCount > 0 && (
                <span className="auto-reply-note">
                  {chatOverrideCount} {chatOverrideCount === 1 ? "chat is" : "chats are"} {workspaceSettings.ai_auto_reply_enabled ? "off" : "on"}
                  <button type="button" className="text-button" onClick={() => void setAutoReply(workspaceSettings.ai_auto_reply_enabled)} disabled={autoReplyLocked}>Turn all {workspaceSettings.ai_auto_reply_enabled ? "on" : "off"}</button>
                </span>
              )}
            </div>
          )}
          {chatTab && companyFilter === user.company_id && (
            <div className="history-row">
              <button type="button" className="text-button" onClick={() => void loadHistory()} disabled={historyBusy}>{historyBusy ? "Loading history…" : "Load older messages"}</button>
              {historyNotice && <span role="status">{historyNotice}</span>}
            </div>
          )}
          <div className="list-section-label"><span>OPEN</span><ChevronDown size={14} /><span className="list-section-count">{visibleConversations.length}</span></div>
          {visibleConversations.map((conversation) => (
            <button key={conversation.id} className={`conversation-row ${resolvedSelectedId === conversation.id ? "conversation-selected" : ""}`} onClick={() => selectConversation(conversation)}>
              <span className={`avatar avatar-${conversation.avatar.toLowerCase()}`}>{conversation.avatar}</span>
              <span className="conversation-copy">
                <span className="conversation-name">{conversation.name}<span className={`channel-mark channel-${conversation.channel}`}><ChannelIcon channel={conversation.channel} size={12} /></span></span>
                <span className="conversation-company-label">{companies.find((company) => company.id === conversation.company_id)?.name ?? "Company"}</span>
                <span className="conversation-preview">{conversation.preview}</span>
              </span>
              <span className="conversation-meta"><span>{listTime(conversation.time)}</span>{conversation.unread > 0 && <b>{conversation.unread}</b>}</span>
            </button>
          ))}
          {visibleConversations.length === 0 && <div className="empty-list">No conversations found.</div>}
        </div>
        <div className="inbox-footer"><span className={`connection-dot ${apiState}`} />{connectionLabel}</div>
      </section>

      <section className={`thread-panel ${mobileThread ? "mobile-visible" : ""}`}>
        {selected ? (
          <>
            <header className="thread-header">
              <button className="back-button" onClick={() => setMobileThread(false)} aria-label="Back to conversations"><ArrowLeft size={18} /></button>
              <span className={`avatar avatar-${selected.avatar.toLowerCase()}`}>{selected.avatar}</span>
              <div className="thread-contact"><strong>{selected.name}</strong><span><span className={`channel-mark channel-${selected.channel}`}><ChannelIcon channel={selected.channel} size={11} /></span> {selected.channel[0].toUpperCase() + selected.channel.slice(1)} <span className="header-separator">·</span> {selected.company || selected.email} <span className="header-separator">·</span> {selectedCompany?.name ?? "Company"}{selected.source === "demo" && <span className="demo-thread-label"> · Sample thread · replies stay in demo</span>}</span></div>
            </header>
            <div className="thread-toolbar">
              <div className="toolbar-left"><span className="open-status"><i /> {selected.status}</span></div>
              {(selected.channel === "facebook" || selected.channel === "instagram") && selected.company_id === user.company_id && (
                <button type="button" className="chat-delete" onClick={() => void deleteFromInbox(selected)}><Trash2 size={13} /> Delete chat</button>
              )}
              {selected.company_id === user.company_id && <button
                className={`auto-reply-toggle chat-auto-reply ${chatAutoReply ? "enabled" : ""}`}
                type="button"
                role="switch"
                aria-checked={chatAutoReply}
                onClick={() => void setAutoReply(!chatAutoReply, selected)}
                disabled={autoReplyLocked}
                title={autoReplyLockedReason}
              >
                {autoReplyBusy ? <LoaderCircle size={14} className="spinning" /> : <Bot size={14} />}
                <span>AI auto-reply · this chat</span>
                <strong>{chatAutoReply ? "ON" : "OFF"}</strong>
                <i aria-hidden="true" />
              </button>}
            </div>
            <div className="message-stream">
              {selected.messages.map((message, index) => {
                const sentByAgent = message.author === "agent";
                const previous = selected.messages[index - 1];
                const day = dayLabel(message.created_at);
                const newDay = !previous || dayLabel(previous.created_at) !== day;
                const showAvatar = !sentByAgent && (newDay || previous.author !== message.author);
                return (
                  <Fragment key={`${message.conversation_id}-${message.id}-${index}`}>
                  {newDay && <div className="date-divider"><span />{day}<span /></div>}
                  <div className={`message-row ${sentByAgent ? "message-outgoing" : "message-incoming"}`}>
                    {!sentByAgent && (showAvatar ? <span className={`avatar message-avatar avatar-${selected.avatar.toLowerCase()}`}>{selected.avatar}</span> : <span className="message-avatar-spacer" />)}
                    <div className="message-content">
                      {showAvatar && <div className="message-author">{selected.name} <span>· {formatTime(message.created_at)}</span></div>}
                      {sentByAgent && <div className="message-author agent-author">You <span>· {formatTime(message.created_at)}</span></div>}
                      <div className="message-bubble">{message.text}</div>
                      {(selected.channel === "facebook" || selected.channel === "instagram") && selected.company_id === user.company_id && !message.id.startsWith("local") && (
                        <button type="button" className="message-delete" aria-label="Delete message" title="Delete message" onClick={() => void deleteFromInbox(selected, message.id)}><Trash2 size={12} /></button>
                      )}
                      {sentByAgent && selected.channel !== "facebook" && selected.channel !== "instagram" && index === selected.messages.length - 1 && <div className="read-receipt"><CheckCheck size={13} /> Seen</div>}
                    </div>
                  </div>
                  </Fragment>
                );
              })}
              <div ref={bottomRef} />
            </div>
            <div className="composer-wrap">
              {apiNotice && <div className="inline-notice"><span>{apiNotice}</span><button onClick={() => setApiNotice("")} aria-label="Dismiss"><X size={14} /></button></div>}
              <form className="composer" onSubmit={sendMessage}>
                <textarea value={draft} onChange={(event) => setDraft(event.target.value)} onKeyDown={(event) => { if (event.key === "Enter" && !event.shiftKey) { event.preventDefault(); event.currentTarget.form?.requestSubmit(); } }} placeholder={`Reply to ${selected.name}…`} rows={2} aria-label="Write a reply" disabled={sending} />
                <div className="composer-controls">
                  <div className="send-controls">
                    <span className="send-channel"><ChannelIcon channel={selected.channel} size={13} /></span>
                    <button className="ai-reply-button" type="button" onClick={() => void generateAIReply()} disabled={generatingReply || sending}>
                      {generatingReply ? <LoaderCircle size={14} className="spinning" /> : <Sparkles size={14} />}
                      <span>{generatingReply ? "Drafting…" : "AI reply"}</span>
                    </button>
                    <button className="send-button" type="submit" disabled={!draft.trim() || sending}>{sending ? <LoaderCircle size={14} className="spinning" /> : <Send size={14} />}<span>{sending ? "Sending…" : "Send"}</span></button>
                  </div>
                </div>
              </form>
              <div className="composer-hint">Press <kbd>↵</kbd> to send <span>·</span> <kbd>⇧ ↵</kbd> for a new line</div>
            </div>
          </>
        ) : (
          <div className="thread-empty"><div className="empty-icon"><AtSign size={22} /></div><h2>Your inbox is all yours</h2><p>Choose a conversation to view the thread, or start a new one.</p><button className="primary-button" onClick={openNewConversation}><Plus size={16} /> New conversation</button></div>
        )}
      </section>

      <aside className="details-panel">
        {selected ? (
          <>
            <div className="details-header"><h2>Contact details</h2></div>
            <div className="contact-card">
              <span className={`avatar avatar-large avatar-${selected.avatar.toLowerCase()}`}>{selected.avatar}</span>
              <h3>{selected.name}</h3><span className="contact-company">{selected.company || "Customer"}</span>
            </div>
            <div className="detail-section">
              <div className="detail-section-title"><span>ABOUT</span></div>
              <div className="detail-row"><span className="detail-icon"><AtSign size={15} /></span><span><small>Email</small><strong>{selected.email}</strong></span></div>
              <div className="detail-row"><span className="detail-icon"><Users size={15} /></span><span><small>Company</small><strong>{selected.company || "—"}</strong></span></div>
              <div className="detail-row"><span className="detail-icon"><Building2 size={15} /></span><span><small>Inbox owner</small><strong>{selectedCompany?.name ?? "Company"}</strong></span></div>
            </div>
          </>
        ) : <div className="details-placeholder"><Users size={20} /><span>Contact details will appear here</span></div>}
      </aside>
        </>
      )}

      {showNew && (
        <div className="modal-backdrop" onMouseDown={(event) => { if (event.target === event.currentTarget) setShowNew(false); }}>
          <form className="new-modal" onSubmit={createConversation}>
            <div className="modal-heading"><div><span className="modal-icon"><Plus size={17} /></span><h2>New conversation</h2><p>Create an inbox thread. Replies to new threads stay in this workspace unless the customer messages through a connected channel.</p></div><button type="button" className="icon-button" onClick={() => setShowNew(false)} aria-label="Close"><X size={18} /></button></div>
            <label>Customer name<input required value={newName} onChange={(event) => setNewName(event.target.value)} placeholder="e.g. Alex Morgan" autoFocus /></label>
            <label>Email address<input required type="email" value={newEmail} onChange={(event) => setNewEmail(event.target.value)} placeholder="alex@example.com" /></label>
            <label>Company<select value={newCompanyId} onChange={(event) => setNewCompanyId(event.target.value)}>{companies.map((company) => <option key={company.id} value={company.id}>{company.name}</option>)}</select></label>
            <label>Channel<select value={newChannel} onChange={(event) => setNewChannel(event.target.value as Channel)}><option value="email">Email</option><option value="instagram">Instagram</option><option value="whatsapp">WhatsApp</option><option value="facebook">Facebook</option></select></label>
            <div className="modal-actions"><button type="button" className="secondary-button" onClick={() => setShowNew(false)}>Cancel</button><button type="submit" className="primary-button"><Plus size={15} /> Create conversation</button></div>
          </form>
        </div>
      )}
      {showCampaign && (
        <div className="modal-backdrop" onMouseDown={(event) => { if (event.target === event.currentTarget && !campaignBusy) setShowCampaign(false); }}>
          <form className="new-modal campaign-modal" onSubmit={sendWhatsAppTemplates}>
            <div className="modal-heading">
              <div><span className="modal-icon"><MessageCircle size={17} /></span><h2>Send WhatsApp template</h2><p>Send an approved template to one or more existing WhatsApp contacts.</p></div>
              <button type="button" className="icon-button" onClick={() => setShowCampaign(false)} aria-label="Close" disabled={campaignBusy}><X size={18} /></button>
            </div>
            {campaignError && <div className="campaign-error" role="alert">{campaignError}</div>}
            <div className="campaign-field">
              <div className="campaign-section-heading"><strong>Recipients</strong><span>{campaignRecipientIds.length} selected / {eligibleWhatsAppContacts.length} eligible</span></div>
              {eligibleWhatsAppContacts.length ? (
                <>
                  <div className="campaign-recipient-actions">
                    <button type="button" className="text-button" onClick={() => { setCampaignRecipientIds(eligibleWhatsAppContacts.map((item) => item.id)); resetCampaignResults(); }}>Select all</button>
                    <button type="button" className="text-button" onClick={() => { setCampaignRecipientIds([]); resetCampaignResults(); }}>Clear</button>
                  </div>
                  <div className="campaign-recipient-list">
                    {eligibleWhatsAppContacts.map((contact) => (
                      <label className="campaign-recipient" key={contact.id}>
                        <input
                          type="checkbox"
                          checked={campaignRecipientIds.includes(contact.id)}
                          onChange={(event) => {
                            setCampaignRecipientIds((ids) => event.target.checked
                              ? [...ids, contact.id]
                              : ids.filter((id) => id !== contact.id));
                            resetCampaignResults();
                          }}
                        />
                        <span><strong>{contact.name}</strong><small>{companies.find((company) => company.id === contact.company_id)?.name ?? contact.email}</small></span>
                      </label>
                    ))}
                  </div>
                </>
              ) : <p className="campaign-empty">No provider-linked WhatsApp contacts are available yet. Connect WhatsApp and receive an inbound message first.</p>}
            </div>
            <label>Approved template name<input required value={campaignTemplateName} onChange={(event) => { setCampaignTemplateName(event.target.value); resetCampaignResults(); }} placeholder="e.g. appointment_reminder" pattern="[a-z0-9_]+" /></label>
            <label>Template language code<input required value={campaignLanguage} onChange={(event) => { setCampaignLanguage(event.target.value); resetCampaignResults(); }} placeholder="en_US" pattern="[a-z]{2,3}(_[A-Z]{2,4})?" /></label>
            <label>Body parameters, one per line (optional)<textarea className="campaign-parameters" value={campaignParameters} onChange={(event) => { setCampaignParameters(event.target.value); resetCampaignResults(); }} placeholder={"Hello {{name}}\nYour appointment is tomorrow"} rows={3} /></label>
            <p className="campaign-help">Use the same approved template configured in WhatsApp Manager. Body values are shared across recipients; <code>{"{{name}}"}</code> is replaced with each contact’s name. Header and button parameters are not supported here.</p>
            <label className="campaign-opt-in"><input type="checkbox" checked={campaignOptInConfirmed} onChange={(event) => { setCampaignOptInConfirmed(event.target.checked); resetCampaignResults(); }} /><span>I confirm every selected person explicitly opted in to receive WhatsApp messages from this business. I will follow WhatsApp’s template and messaging policies.</span></label>
            {campaignResults && (
              <div className="campaign-results" aria-live="polite">
                <strong>{campaignResults.filter((item) => item.sent).length} sent · {campaignResults.filter((item) => !item.sent).length} failed</strong>
                {campaignResults.map((item) => (
                  <div className={`campaign-result ${item.sent ? "sent" : "failed"}`} key={item.conversation_id}>
                    <span>{item.name}</span><small>{item.sent ? "Accepted by WhatsApp" : item.error || "Provider rejected the message"}</small>
                  </div>
                ))}
              </div>
            )}
            <div className="modal-actions">
              <button type="button" className="secondary-button" onClick={() => setShowCampaign(false)} disabled={campaignBusy}>Close</button>
              <button type="submit" className="primary-button" disabled={campaignBusy || !campaignRecipientIds.length || !campaignTemplateName.trim() || !campaignOptInConfirmed || Boolean(campaignResults)}>
                {campaignBusy ? <LoaderCircle size={15} className="spinning" /> : <Send size={14} />}
                {campaignBusy ? "Sending…" : `Send to ${campaignRecipientIds.length}`}
              </button>
            </div>
          </form>
        </div>
      )}
      <div className="screen-reader-status" aria-live="polite">{connectionLabel}</div>
    </main>
  );
}
