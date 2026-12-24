"use client";

import {
  ArrowLeft,
  AtSign,
  Bot,
  Building2,
  CheckCheck,
  ChevronDown,
  Link2,
  LoaderCircle,
  MessageCircle,
  Plus,
  Search,
  Send,
  Sparkles,
  Users,
  X,
  Trash2,
  MoreVertical,
  Reply,
  Copy,
  Pencil,
} from "lucide-react";
import { Fragment, FormEvent, useEffect, useMemo, useRef, useState } from "react";
import { useRouter } from "next/navigation";
import Image from "next/image";
import { DashboardView } from "@/features/analytics/dashboard-view";
import { MailChatView } from "@/features/mail/mail-chat-view";
import { mailApi, type ThreadSummary } from "@/features/mail/api";
import { useAuth } from "@/contexts/auth-context";
import { SignOutButton } from "@/components/layout/sign-out-button";

import type { ApiState, Channel, Company, Conversation, FilterKey, Message, WorkspaceSettings } from "@/features/inbox/types";
import { ChannelIcon, FilterIcon, filterItems } from "@/features/inbox/channel-icons";
import { WhatsAppCampaignModal } from "@/features/inbox/whatsapp-campaign-modal";
import { API_BASE, authHeaders, companyLogoUrl, dayLabel, formatTime, listTime, uniqueConversations } from "@/features/inbox/utils";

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
  const [openMenu, setOpenMenu] = useState("");
  const [replyTo, setReplyTo] = useState<Message | null>(null);
  const composerRef = useRef<HTMLTextAreaElement>(null);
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
  const bottomRef = useRef<HTMLDivElement>(null);
  const [mailboxCompanyId, setMailboxCompanyId] = useState("");
  const [mailUnread, setMailUnread] = useState(0);
  const [mailThreads, setMailThreads] = useState<ThreadSummary[]>([]);
  const [pageInfo, setPageInfo] = useState({ key: "", page: 1 });
  const [initialMailThread, setInitialMailThread] = useState("");
  const [hiddenMail, setHiddenMail] = useState<string[]>(() => {
    if (typeof window === "undefined") return [];
    try { return JSON.parse(window.localStorage.getItem("omni_hidden_all_inbox_mail") ?? "[]") as string[]; } catch { return []; }
  });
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
    if (!mailboxCompanyId) return;
    const api = mailApi(mailboxCompanyId);
    let active = true;
    const load = () => {
      void api.threads("", "in:inbox", "").then((page) => { if (active) setMailThreads(page.threads); }).catch(() => undefined);
      return api.labels().then((all) => { if (active) setMailUnread(all.find((item) => item.id === "INBOX")?.unread ?? 0); }).catch(() => undefined);
    };
    void load();
    const timer = window.setInterval(() => void load(), 60000);
    return () => { active = false; window.clearInterval(timer); };
  }, [mailboxCompanyId]);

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
  const allMailRows = useMemo(() => {
    if (filter !== "all" || !mailboxCompanyId || (companyFilter !== "all" && companyFilter !== mailboxCompanyId)) return [];
    const query = search.trim().toLowerCase();
    return mailThreads.filter((thread) => thread.labels.includes("UNREAD") && !hiddenMail.includes(thread.id)).filter((thread) => !query || `${thread.participants.join(" ")} ${thread.subject} ${thread.snippet}`.toLowerCase().includes(query));
  }, [filter, mailboxCompanyId, companyFilter, mailThreads, hiddenMail, search]);
  const allRows = useMemo(() => {
    const rows: ({ kind: "chat"; at: number; conversation: Conversation } | { kind: "mail"; at: number; thread: ThreadSummary })[] = [
      ...visibleConversations.map((conversation) => ({ kind: "chat" as const, at: Date.parse(conversation.messages.at(-1)?.created_at ?? "") || 0, conversation })),
      ...allMailRows.map((thread) => ({ kind: "mail" as const, at: thread.date, thread })),
    ];
    return allMailRows.length ? rows.sort((a, b) => b.at - a.at) : rows;
  }, [visibleConversations, allMailRows]);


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
        // Same numbers as the channel tabs: one per chat, plus the mailbox's real unread count.
        conversations.filter((conversation) => conversation.company_id === company.id && conversation.channel !== "email").length
          + (company.id === mailboxCompanyId
            ? mailUnread
            : conversations.filter((conversation) => conversation.company_id === company.id && conversation.channel === "email").length),
      ]),
    ),
    [companies, conversations, mailboxCompanyId, mailUnread],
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

  useEffect(() => {
    if (!openMenu) return;
    const close = () => setOpenMenu("");
    document.addEventListener("click", close);
    return () => document.removeEventListener("click", close);
  }, [openMenu]);


  function copyMessage(message: Message) {
    void navigator.clipboard?.writeText(message.text).catch(() => setApiNotice("Could not copy the message."));
  }

  function replyToMessage(message: Message) {
    setReplyTo(message);
    composerRef.current?.focus();
  }

  function editMessage(message: Message) {
    setReplyTo(null);
    setDraft(message.text);
    setApiNotice("Edit the text and press send. Messages already delivered can't be changed, so this sends a new message.");
    composerRef.current?.focus();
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
    const typed = draft.trim();
    if (!typed || !selected || sending) return;
    const text = replyTo && replyTo.conversation_id === selected.id ? `↪ “${replyTo.text.replace(/\s+/g, " ").slice(0, 80)}”\n${typed}` : typed;
    setReplyTo(null);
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
      last_message_at: new Date().toISOString(),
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
      last_message_at: new Date().toISOString(),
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
    setShowCampaign(true);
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

  // The Email tab shows the company's Gmail mailbox as chats for the company that has one.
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
  const PAGE_SIZE = 20;
  const listKey = `${filter}|${companyFilter}|${search}`;
  const totalPages = Math.max(1, Math.ceil(allRows.length / PAGE_SIZE));
  const currentPage = Math.min(pageInfo.key === listKey ? pageInfo.page : 1, totalPages);
  const pageRows = allRows.slice((currentPage - 1) * PAGE_SIZE, currentPage * PAGE_SIZE);
  const goToPage = (page: number) => setPageInfo({ key: listKey, page: Math.min(Math.max(1, page), totalPages) });

  function removeMailFromAll(thread: ThreadSummary) {
    if (!window.confirm("Remove this email from All inbox? It stays in your mailbox and in the Email tab.")) return;
    const next = [...hiddenMail, thread.id];
    setHiddenMail(next);
    window.localStorage.setItem("omni_hidden_all_inbox_mail", JSON.stringify(next));
  }

  function openMailThread(thread: ThreadSummary) {
    setInitialMailThread(thread.id);
    setCompanyFilter(mailboxCompanyId);
    setFilter("email");
    setMobileThread(true);
  }

  const tabCount = (key: FilterKey) => {
    const mailShown = mailboxCompanyId && companyFilter === mailboxCompanyId ? mailUnread : 0;
    const others = companyConversations.filter((conversation) => conversation.channel !== "email").length;
    if (key === "email") return mailShown || companyConversations.filter((conversation) => conversation.channel === "email").length;
    if (key === "all") return others + (mailShown || companyConversations.filter((conversation) => conversation.channel === "email").length);
    return companyConversations.filter((conversation) => conversation.channel === key).length;
  };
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
              <span aria-hidden="true">{tabCount(item.key)}</span>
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
              title={`${company.name} · ${companyMessageCounts[company.id] ?? 0} conversations & unread mail`}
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
        <MailChatView
          key={mailboxCompanyId}
          companyId={mailboxCompanyId}
          onUnreadChange={setMailUnread}
          initialThreadId={initialMailThread}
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
          <div className="list-section-label"><span>OPEN</span><ChevronDown size={14} /><span className="list-section-count">{allRows.length}</span></div>
          {pageRows.map((row) => row.kind === "mail" ? (
            <div key={`mail-${row.thread.id}`} className="mail-row-wrap">
            <button className="conversation-row" onClick={() => openMailThread(row.thread)}>
              <span className="avatar">{(row.thread.participants.find((name) => name !== "me") ?? "M").slice(0, 2).toUpperCase()}</span>
              <span className="conversation-copy">
                <span className="conversation-name">{row.thread.participants.filter((name) => name !== "me").join(", ") || "Me"}<span className="channel-mark channel-email"><AtSign size={12} /></span></span>
                <span className="conversation-company-label">{row.thread.subject || "(no subject)"}</span>
                <span className="conversation-preview">{row.thread.snippet}</span>
              </span>
              <span className="conversation-meta"><span>{listTime(new Date(row.thread.date).toISOString())}</span><b>•</b></span>
            </button>
            <button type="button" className="message-delete" aria-label="Remove from All inbox" title="Remove from All inbox" onClick={() => removeMailFromAll(row.thread)}><Trash2 size={13} /></button>
            </div>
          ) : ((conversation) => (
            <button key={conversation.id} className={`conversation-row ${resolvedSelectedId === conversation.id ? "conversation-selected" : ""}`} onClick={() => selectConversation(conversation)}>
              <span className={`avatar avatar-${conversation.avatar.toLowerCase()}`}>{conversation.avatar}</span>
              <span className="conversation-copy">
                <span className="conversation-name">{conversation.name}<span className={`channel-mark channel-${conversation.channel}`}><ChannelIcon channel={conversation.channel} size={12} /></span></span>
                <span className="conversation-company-label">{companies.find((company) => company.id === conversation.company_id)?.name ?? "Company"}</span>
                <span className="conversation-preview">{conversation.preview}</span>
              </span>
              <span className="conversation-meta"><span>{listTime(conversation.last_message_at)}</span>{conversation.unread > 0 && <b>{conversation.unread}</b>}</span>
            </button>
          ))(row.conversation))}
          {allRows.length === 0 && <div className="empty-list">No conversations found.</div>}
          {totalPages > 1 && (
            <nav className="list-pagination" aria-label="Conversation pages">
              <button type="button" className="secondary-button" onClick={() => goToPage(currentPage - 1)} disabled={currentPage === 1}>Previous</button>
              <span>Page {currentPage} of {totalPages}</span>
              <button type="button" className="secondary-button" onClick={() => goToPage(currentPage + 1)} disabled={currentPage === totalPages}>Next</button>
            </nav>
          )}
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
              {(selected.channel === "facebook" || selected.channel === "instagram") && selected.company_id === user.company_id && (
                <div className="more-menu-wrap">
                  <button type="button" className="icon-button" aria-label="Chat options" aria-haspopup="menu" onClick={(event) => { event.stopPropagation(); setOpenMenu(openMenu === "thread" ? "" : "thread"); }}><MoreVertical size={17} /></button>
                  {openMenu === "thread" && <div className="more-menu" role="menu" style={{ right: 0, top: 34 }}>
                    <button type="button" role="menuitem" className="danger" onClick={() => void deleteFromInbox(selected)}><Trash2 size={13} /> Delete chat</button>
                  </div>}
                </div>
              )}
            </header>
            <div className="thread-toolbar">
              <div className="toolbar-left"><span className="open-status"><i /> {selected.status}</span></div>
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
                      <div className="bubble-line">
                      <div className="message-bubble">{message.text}</div>
                      {!message.id.startsWith("local") && (
                        <div className="more-menu-wrap message-menu">
                          <button type="button" className="message-delete" aria-label="Message options" aria-haspopup="menu" title="More" onClick={(event) => { event.stopPropagation(); setOpenMenu(openMenu === message.id ? "" : message.id); }}><MoreVertical size={13} /></button>
                          {openMenu === message.id && <div className="more-menu" role="menu" style={sentByAgent ? { right: 0 } : { left: 0 }}>
                            <button type="button" role="menuitem" onClick={() => replyToMessage(message)}><Reply size={13} /> Reply</button>
                            <button type="button" role="menuitem" onClick={() => copyMessage(message)}><Copy size={13} /> Copy</button>
                            {sentByAgent && <button type="button" role="menuitem" onClick={() => editMessage(message)}><Pencil size={13} /> Edit</button>}
                            {(selected.channel === "facebook" || selected.channel === "instagram") && selected.company_id === user.company_id && <button type="button" role="menuitem" className="danger" onClick={() => void deleteFromInbox(selected, message.id)}><Trash2 size={13} /> Delete</button>}
                          </div>}
                        </div>
                      )}
                      </div>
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
                {replyTo && replyTo.conversation_id === selected.id && <div className="reply-preview"><span>Replying to <strong>{replyTo.author === "agent" ? "yourself" : selected.name}</strong>: {replyTo.text.slice(0, 90)}</span><button type="button" onClick={() => setReplyTo(null)} aria-label="Cancel reply"><X size={13} /></button></div>}
                <textarea ref={composerRef} value={draft} onChange={(event) => setDraft(event.target.value)} onKeyDown={(event) => { if (event.key === "Enter" && !event.shiftKey) { event.preventDefault(); event.currentTarget.form?.requestSubmit(); } }} placeholder={`Reply to ${selected.name}…`} rows={2} aria-label="Write a reply" disabled={sending} />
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
        <WhatsAppCampaignModal
          contacts={eligibleWhatsAppContacts}
          companies={companies}
          onClose={() => setShowCampaign(false)}
          onSent={(updated) => setConversations((items) => items.map((item) => updated.find((entry) => entry.id === item.id) ?? item))}
        />
      )}
      <div className="screen-reader-status" aria-live="polite">{connectionLabel}</div>
    </main>
  );
}
