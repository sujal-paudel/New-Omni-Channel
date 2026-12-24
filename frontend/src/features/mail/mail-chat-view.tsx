"use client";

import { FormEvent, Fragment, ReactNode, useCallback, useEffect, useRef, useState } from "react";
import { ArrowLeft, AtSign, Bold, Bot, ChevronDown, Archive, Download, Forward, Inbox, Italic, Mail as MailIcon, ReplyAll, Star, Tag, ShieldAlert, Undo2, Pencil, Link2, List, ListOrdered, LoaderCircle, Mail, Paperclip, Plus, RemoveFormatting, Search, Send, Sparkles, Trash2, MoreVertical, Copy, Reply, Type, Underline, Users, X } from "lucide-react";
import { useAuth } from "@/contexts/auth-context";
import { Attachment, AutoReply, ComposeData, MailLabel, MailMessage, NewAttachment, ThreadSummary, mailApi } from "./api";
import { ComposeWindow, MAX_BYTES, emptyCompose, formatSize, readFile } from "./compose-window";
import { draftData, forwardData, otherRecipients, replyData } from "./reply";
import { sanitizeHtml, textToHtml } from "./html";
import "./mail.css";

const POLL_MS = 30000;
const UNDO_MS = 5000;
const BASE_QUERY = "(in:inbox OR in:sent)";

const FOLDER_UNREAD: Record<string, string> = { "": "INBOX", SPAM: "SPAM" };

const FOLDERS = [
  { id: "", name: "Chats" }, { id: "STARRED", name: "Starred" }, { id: "SENT", name: "Sent" },
  { id: "DRAFT", name: "Drafts" }, { id: "SPAM", name: "Spam" }, { id: "TRASH", name: "Trash" },
];

const IMAGE_PREVIEW_MAX = 5 * 1024 * 1024;

/** An image attachment shown in the chat; the file is fetched with the session token, so a plain <img src> would not work. */
function AttachmentImage({ api, message, attachment, onOpen }: { api: ReturnType<typeof mailApi>; message: MailMessage; attachment: Attachment; onOpen: () => void }) {
  const [url, setUrl] = useState("");
  useEffect(() => {
    let active = true;
    let created = "";
    api.attachment(message.id, attachment.part_id).then((blob) => {
      if (!active) return;
      created = URL.createObjectURL(new Blob([blob], { type: attachment.mime_type }));
      setUrl(created);
    }).catch(() => undefined);
    return () => {
      active = false;
      if (created) URL.revokeObjectURL(created);
    };
  }, [api, message.id, attachment.part_id, attachment.mime_type]);
  if (!url) return <span className="chat-image chat-image-loading" aria-hidden="true" />;
  // eslint-disable-next-line @next/next/no-img-element
  return <img className="chat-image" src={url} alt={attachment.filename} title={`Download ${attachment.filename}`} onClick={onOpen} />;
}

type OpenThread = { id: string; messages: MailMessage[] };

const isPreviewable = (item: Attachment) => /^image\/(png|jpe?g|gif|webp)$/i.test(item.mime_type) && item.size <= IMAGE_PREVIEW_MAX;

function initials(name: string) {
  const words = name.replace(/[^\p{L}\p{N}\s]/gu, " ").split(/\s+/).filter(Boolean);
  return ((words[0]?.[0] ?? "?") + (words[1]?.[0] ?? words[0]?.[1] ?? "")).toUpperCase();
}

function chatName(thread: ThreadSummary) {
  const others = thread.participants.filter((name) => name !== "me");
  return (others.length ? others : thread.to.length ? thread.to : ["Me"]).join(", ");
}

function listTime(value: number) {
  const date = new Date(value);
  return date.toDateString() === new Date().toDateString()
    ? date.toLocaleTimeString([], { hour: "numeric", minute: "2-digit" })
    : date.toLocaleDateString("en", { month: "short", day: "numeric" });
}

function dayLabel(value: number) {
  const date = new Date(value);
  const label = new Intl.DateTimeFormat("en", { month: "long", day: "numeric", year: date.getFullYear() === new Date().getFullYear() ? undefined : "numeric" }).format(date);
  return date.toDateString() === new Date().toDateString() ? `Today, ${label}` : label;
}

/** The new part of a message, without the earlier mail it quotes, so threads read like a chat. */
function bodyHtml(message: MailMessage) {
  if (message.html) {
    const doc = new DOMParser().parseFromString(message.html, "text/html");
    doc.querySelectorAll("blockquote, .gmail_quote, .gmail_attr, .yahoo_quoted").forEach((node) => node.remove());
    return sanitizeHtml(doc.body.innerHTML);
  }
  const kept: string[] = [];
  for (const line of message.text.split(/\r?\n/)) {
    if (/^(on .{5,200} wrote:|-{2,} ?original message ?-{2,})$/i.test(line.trim())) break;
    if (!line.trimStart().startsWith(">")) kept.push(line);
  }
  return textToHtml(kept.join("\n").trim());
}

type Props = {
  companyId: string;
  /** The inbox's company header and channel tabs, shown above the conversation list. */
  panelHeader: ReactNode;
  /** Reports the real number of unread messages in the mailbox inbox. */
  onUnreadChange?: (count: number) => void;
  /** Conversation to open first, e.g. when picked from the all-channels list. */
  initialThreadId?: string;
};

export function MailChatView({ companyId, panelHeader, onUnreadChange, initialThreadId }: Props) {
  const { user } = useAuth();
  const [api] = useState(() => mailApi(companyId));
  const [own, setOwn] = useState("");
  const [threads, setThreads] = useState<ThreadSummary[]>([]);
  const [selectedId, setSelectedId] = useState("");
  const [open, setOpen] = useState<OpenThread | null>(null);
  const [search, setSearch] = useState("");
  const [query, setQuery] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [hasText, setHasText] = useState(false);
  const [files, setFiles] = useState<NewAttachment[]>([]);
  const [cc, setCc] = useState("");
  const [bcc, setBcc] = useState("");
  const [showCc, setShowCc] = useState(false);
  const [showFormat, setShowFormat] = useState(false);
  const [dragging, setDragging] = useState(false);
  const [toast, setToast] = useState<{ text: string; undo?: () => void } | null>(null);
  const [drafting, setDrafting] = useState(false);
  const [mobileThread, setMobileThread] = useState(false);
  const [autoReply, setAutoReply] = useState<AutoReply>({ allowed: false, enabled: false, threads: {} });
  const [autoReplyBusy, setAutoReplyBusy] = useState(false);
  const [folder, setFolder] = useState("");
  const [nextToken, setNextToken] = useState("");
  const [labels, setLabels] = useState<MailLabel[]>([]);
  const [openMenu, setOpenMenu] = useState("");
  const [checked, setChecked] = useState<string[]>([]);
  const [unreadCounts, setUnreadCounts] = useState<Record<string, number>>({});
  useEffect(() => {
    if (unreadCounts.INBOX !== undefined) onUnreadChange?.(unreadCounts.INBOX);
  }, [unreadCounts.INBOX, onUnreadChange]);

  const [labelMenu, setLabelMenu] = useState(false);
  const [compose, setCompose] = useState<{ key: number; data: ComposeData } | null>(null);
  const bottomRef = useRef<HTMLDivElement>(null);
  const editor = useRef<HTMLDivElement>(null);
  const mounted = useRef(true);
  const loadToken = useRef(0);
  const selectedRef = useRef("");
  const initialUsed = useRef(false);
  const composeKey = useRef(0);

  const fail = useCallback((reason: unknown) => setError(reason instanceof Error ? reason.message : "Something went wrong."), []);
  const canManage = user?.role === "manager" || user?.role === "admin";

  const openCompose = useCallback((data: ComposeData) => setCompose({ key: ++composeKey.current, data }), []);

  const loadThread = useCallback(async (id: string) => {
    const token = ++loadToken.current;
    try {
      const thread = await api.thread(id);
      if (!mounted.current || token !== loadToken.current) return;
      setOpen({ id: thread.id, messages: folder === "DRAFT" ? thread.messages : thread.messages.filter((item) => !item.labels.includes("DRAFT")) });
    } catch (reason) {
      if (mounted.current && token === loadToken.current) fail(reason);
    }
  }, [api, fail, folder]);

  const clearComposer = useCallback(() => {
    if (editor.current) editor.current.innerHTML = "";
    setHasText(false);
    setFiles([]);
    setCc("");
    setBcc("");
    setShowCc(false);
  }, []);

  const selectThread = useCallback((id: string, unread = false) => {
    selectedRef.current = id;
    setSelectedId(id);
    setOpen(null);
    clearComposer();
    if (!id) return;
    void loadThread(id);
    if (unread) {
      setThreads((items) => items.map((item) => item.id === id ? { ...item, labels: item.labels.filter((label) => label !== "UNREAD") } : item));
      setUnreadCounts((counts) => ({ ...counts, INBOX: Math.max(0, (counts.INBOX ?? 0) - 1) }));
      void api.modify([id], [], ["UNREAD"]).catch(() => undefined);
    }
  }, [api, loadThread, clearComposer]);

  const refresh = useCallback(async () => {
    try {
      const page = folder ? await api.threads(folder, query, "") : await api.threads("", `${BASE_QUERY} ${query}`.trim(), "");
      if (!mounted.current) return;
      setThreads(page.threads);
      setNextToken(page.next_page_token);
      setError("");
      if (selectedRef.current) void loadThread(selectedRef.current);
      else if (initialThreadId && !initialUsed.current) { initialUsed.current = true; selectThread(initialThreadId, page.threads.find((thread) => thread.id === initialThreadId)?.labels.includes("UNREAD") ?? false); }
      else if (page.threads[0]) selectThread(page.threads[0].id, page.threads[0].labels.includes("UNREAD"));
    } catch (reason) {
      if (mounted.current) fail(reason);
    } finally {
      if (mounted.current) setLoading(false);
    }
  }, [api, query, folder, loadThread, selectThread, fail, initialThreadId]);

  useEffect(() => {
    mounted.current = true;
    void api.profile().then((profile) => mounted.current && setOwn(profile.email)).catch(fail);
    const loadCounts = () => api.labels().then((all) => {
      if (!mounted.current) return;
      setLabels(all.filter((item) => item.type === "user"));
      setUnreadCounts(Object.fromEntries(all.map((item) => [item.id, item.unread])));
    }).catch(() => undefined);
    void loadCounts();
    const timer = window.setInterval(() => void loadCounts(), 60000);
    void api.autoReply().then((state) => mounted.current && setAutoReply(state)).catch(() => undefined);
    return () => { mounted.current = false; window.clearInterval(timer); };
  }, [api, fail]);

  useEffect(() => {
    const timer = window.setTimeout(() => setQuery(search.trim()), 350);
    return () => window.clearTimeout(timer);
  }, [search]);

  // The server answers new mail on its own; this only keeps the screen fresh.
  useEffect(() => {
    // eslint-disable-next-line react-hooks/set-state-in-effect -- loads the mailbox, then keeps it fresh
    void refresh();
    const timer = window.setInterval(() => { if (!document.hidden) void refresh(); }, POLL_MS);
    return () => window.clearInterval(timer);
  }, [refresh]);

  const selected = threads.find((thread) => thread.id === selectedId);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [open?.id, open?.messages.length]);

  const syncEditor = () => {
    const node = editor.current;
    if (node && !node.textContent?.trim() && !node.querySelector("img,li")) node.innerHTML = "";
    setHasText(Boolean(node?.textContent?.trim()));
  };

  /** Holds a message for a few seconds so it can be taken back; `restore` puts it back where it came from. */
  function queueSend(data: ComposeData, restore: () => void) {
    const timer = window.setTimeout(async () => {
      setToast(null);
      try {
        await api.send(data);
        // Gmail takes a moment to file the sent message.
        await new Promise((resolve) => window.setTimeout(resolve, 1500));
        if (mounted.current) await refresh();
      } catch (reason) {
        restore();
        fail(reason);
      }
    }, UNDO_MS);
    setToast({ text: "Sending…", undo: () => { window.clearTimeout(timer); setToast(null); restore(); } });
  }

  function send(event?: FormEvent) {
    event?.preventDefault();
    const last = open?.messages[open.messages.length - 1];
    if (!last || (!hasText && files.length === 0)) return;
    const html = editor.current?.innerHTML ?? "";
    const sent = { files, cc, bcc };
    const base = replyData(last, own);
    setError("");
    clearComposer();
    queueSend({ ...base, cc, bcc, html: `<div>${html}</div>`, attachments: files }, () => {
      if (selectedRef.current !== last.thread_id) return openCompose({ ...base, cc: sent.cc, bcc: sent.bcc, html, attachments: sent.files });
      if (editor.current) editor.current.innerHTML = html;
      setHasText(Boolean(editor.current?.textContent?.trim()));
      setFiles(sent.files);
      setCc(sent.cc);
      setBcc(sent.bcc);
      setShowCc(Boolean(sent.cc || sent.bcc));
    });
  }

  async function addFiles(list: FileList | null) {
    if (!list?.length) return;
    const added = Array.from(list);
    if ([...files, ...added].reduce((sum, item) => sum + item.size, 0) > MAX_BYTES) {
      setError("Attachments are limited to 25 MB in total.");
      return;
    }
    try {
      const read = await Promise.all(added.map(readFile));
      setFiles((items) => [...items, ...read]);
    } catch {
      setError("That file could not be read.");
    }
  }

  function format(command: string, value?: string) {
    editor.current?.focus();
    document.execCommand(command, false, value);
    syncEditor();
  }

  function addLink() {
    const url = window.prompt("Link address", "https://");
    if (url && /^(https?:|mailto:)/i.test(url)) format("createLink", url);
  }

  async function draftWithAI() {
    if (!selectedId || drafting) return;
    setDrafting(true);
    setError("");
    try {
      const { text } = await api.aiReply(selectedId);
      if (mounted.current && editor.current) {
        editor.current.innerHTML = textToHtml(text);
        setHasText(true);
      }
    } catch (reason) {
      fail(reason);
    } finally {
      if (mounted.current) setDrafting(false);
    }
  }

  function changeFolder(id: string) {
    if (id === folder) return;
    setFolder(id);
    setThreads([]); setChecked([]);
    setNextToken("");
    setLoading(true);
    selectThread("");
  }

  async function loadMore() {
    if (!nextToken) return;
    try {
      const page = folder ? await api.threads(folder, query, nextToken) : await api.threads("", `${BASE_QUERY} ${query}`.trim(), nextToken);
      setThreads((items) => [...items, ...page.threads.filter((thread) => !items.some((item) => item.id === thread.id))]);
      setNextToken(page.next_page_token);
    } catch (reason) {
      fail(reason);
    }
  }

  function toggleChecked(id: string) {
    setChecked((items) => items.includes(id) ? items.filter((item) => item !== id) : [...items, id]);
  }

  async function bulkChange(add: string[], remove: string[]) {
    const ids = checked;
    if (!ids.length) return;
    try {
      await api.modify(ids, add, remove);
      setThreads((items) => items.map((item) => ids.includes(item.id) ? { ...item, labels: [...item.labels.filter((label) => !remove.includes(label)), ...add.filter((label) => !item.labels.includes(label))] } : item));
      setChecked([]);
      void api.labels().then((all) => mounted.current && setUnreadCounts(Object.fromEntries(all.map((item) => [item.id, item.unread])))).catch(() => undefined);
    } catch (reason) {
      fail(reason);
    }
  }

  function dropFromList(id: string) {
    const next = threads.find((thread) => thread.id !== id);
    setThreads((items) => items.filter((thread) => thread.id !== id));
    selectThread(next?.id ?? "");
    setMobileThread(false);
  }

  /** Change Gmail labels on the open chat; `leaves` removes it from the current list. */
  async function change(add: string[], remove: string[], leaves = false) {
    if (!selected) return;
    const id = selected.id;
    try {
      await api.modify([id], add, remove);
      if (leaves) dropFromList(id);
      else setThreads((items) => items.map((item) => item.id === id ? { ...item, labels: [...item.labels.filter((label) => !remove.includes(label)), ...add.filter((label) => !item.labels.includes(label))] } : item));
    } catch (reason) {
      fail(reason);
    }
  }

  async function restore() {
    if (!selected) return;
    try {
      await api.untrash([selected.id]);
      dropFromList(selected.id);
    } catch (reason) {
      fail(reason);
    }
  }

  async function createLabel() {
    const name = window.prompt("New label name")?.trim();
    if (!name) return;
    try {
      await api.createLabel(name);
      setLabels((await api.labels()).filter((item) => item.type === "user"));
    } catch (reason) {
      fail(reason);
    }
  }

  async function editDraft(message: MailMessage) {
    try {
      const draft = await api.draftForMessage(message.id);
      openCompose(draftData(draft.draft_id, draft.message));
    } catch (reason) {
      fail(reason);
    }
  }

  useEffect(() => {
    if (!openMenu) return;
    const close = () => setOpenMenu("");
    document.addEventListener("click", close);
    return () => document.removeEventListener("click", close);
  }, [openMenu]);

  async function deleteChat() {
    if (!selected || !window.confirm(`Delete this conversation with ${chatName(selected)}? It moves to Trash in Gmail.`)) return;
    try {
      await api.trash([selected.id]);
      dropFromList(selected.id);
    } catch (reason) {
      fail(reason);
    }
  }

  function copyMessage(message: MailMessage) {
    const text = message.text || message.snippet;
    void navigator.clipboard?.writeText(text).catch(() => setError("Could not copy the message."));
  }

  function editSent(message: MailMessage) {
    openCompose(emptyCompose({
      to: message.to.map((person) => person.email).join(", "),
      cc: message.cc.map((person) => person.email).join(", "),
      subject: message.subject,
      html: message.html ? sanitizeHtml(message.html) : textToHtml(message.text),
    }));
  }

  function replyAll(message: MailMessage) {
    setCc(otherRecipients(message, own, replyData(message, own).to));
    setShowCc(true);
    editor.current?.focus();
  }

  async function toggleAutoReply(enabled: boolean, threadId?: string) {
    if (autoReplyBusy) return;
    setAutoReplyBusy(true);
    setError("");
    try {
      const state = await api.setAutoReply(enabled, threadId);
      if (mounted.current) setAutoReply(state);
      if (enabled) void api.runAutoReply().then(() => refresh()).catch(() => undefined);
    } catch (reason) {
      fail(reason);
    } finally {
      if (mounted.current) setAutoReplyBusy(false);
    }
  }

  async function download(message: MailMessage, attachment: Attachment) {
    try {
      const url = URL.createObjectURL(await api.attachment(message.id, attachment.part_id));
      const link = document.createElement("a");
      link.href = url;
      link.download = attachment.filename;
      link.click();
      window.setTimeout(() => URL.revokeObjectURL(url), 1000);
    } catch (reason) {
      fail(reason);
    }
  }

  const locked = autoReplyBusy || !canManage || !autoReply.allowed;
  const lockedReason = autoReply.allowed ? (canManage ? undefined : "Only managers can change this") : "Not enabled by your super administrator";
  const chatAutoReply = selected ? autoReply.threads[selected.id] ?? autoReply.enabled : false;
  const overrides = Object.keys(autoReply.threads).length;
  const messages = open?.messages ?? [];
  const contact = selected ? chatName(selected) : "";
  const contactEmail = [...messages].reverse().find((item) => item.from.email.toLowerCase() !== own.toLowerCase())?.from.email ?? "";

  return (
    <>
      <section className={`inbox-panel ${mobileThread ? "mobile-hidden" : ""}`}>
        {panelHeader}
        <div className="inbox-search">
          <Search size={16} />
          <input value={search} onChange={(event) => setSearch(event.target.value)} placeholder="Search conversations..." aria-label="Search conversations" />
          {search && <button type="button" className="search-clear" onClick={() => setSearch("")} aria-label="Clear search"><X size={14} /></button>}
        </div>
        <div className="mail-folders" role="tablist" aria-label="Mail folders">
          {FOLDERS.map((item) => <button key={item.id} type="button" role="tab" aria-selected={folder === item.id} className={folder === item.id ? "active" : ""} onClick={() => changeFolder(item.id)}>{item.name}{(unreadCounts[FOLDER_UNREAD[item.id] ?? ""] ?? 0) > 0 && <b className="folder-unread">{unreadCounts[FOLDER_UNREAD[item.id]]}</b>}</button>)}
          {labels.length > 0 && (
            <select aria-label="Label" value={labels.some((item) => item.id === folder) ? folder : ""} onChange={(event) => event.target.value && changeFolder(event.target.value)}>
              <option value="">Labels…</option>
              {labels.map((item) => <option key={item.id} value={item.id}>{item.name}</option>)}
            </select>
          )}
        </div>
        <div className="conversation-list">
          <div className="auto-reply-main">
            <button className={`auto-reply-toggle ${autoReply.enabled ? "enabled" : ""}`} type="button" role="switch" aria-checked={autoReply.enabled}
              onClick={() => void toggleAutoReply(!autoReply.enabled)} disabled={locked} title={lockedReason}>
              <Bot size={14} /><span>AI auto-reply · all chats</span><strong>{autoReply.enabled ? "ON" : "OFF"}</strong><i aria-hidden="true" />
            </button>
            {overrides > 0 && (
              <span className="auto-reply-note">
                {overrides} {overrides === 1 ? "chat is" : "chats are"} {autoReply.enabled ? "off" : "on"}
                <button type="button" className="text-button" onClick={() => void toggleAutoReply(autoReply.enabled)} disabled={locked}>Turn all {autoReply.enabled ? "on" : "off"}</button>
              </span>
            )}
          </div>
          {checked.length > 0 ? (
            <div className="list-section-label mail-bulk-bar">
              <input type="checkbox" aria-label="Select all" checked={checked.length === threads.length} onChange={() => setChecked(checked.length === threads.length ? [] : threads.map((thread) => thread.id))} />
              <span>{checked.length} selected</span>
              <button type="button" className="text-button" onClick={() => void bulkChange([], ["UNREAD"])}>Mark read</button>
              <button type="button" className="text-button" onClick={() => void bulkChange(["UNREAD"], [])}>Mark unread</button>
              <button type="button" className="text-button" onClick={() => void bulkChange(["STARRED"], [])}><Star size={12} /> Star</button>
              <button type="button" className="text-button" style={{ marginLeft: "auto" }} onClick={() => setChecked([])}>Clear</button>
            </div>
          ) : null}
          <div className="list-section-label"><input type="checkbox" aria-label="Select all" checked={false} onChange={() => setChecked(threads.map((thread) => thread.id))} disabled={!threads.length} /><span>{(FOLDERS.find((item) => item.id === folder)?.name ?? labels.find((item) => item.id === folder)?.name ?? "EMAIL").toUpperCase()}</span><ChevronDown size={14} /><span className="list-section-count">{threads.length}</span>
            <button type="button" className="text-button" style={{ marginLeft: "auto" }} onClick={() => openCompose(emptyCompose())}><Plus size={12} /> New</button></div>
          {threads.map((thread) => {
            const name = chatName(thread);
            return (
              <div key={thread.id} className="mail-row-wrap">
              <input type="checkbox" className="mail-row-check" aria-label={`Select ${name}`} checked={checked.includes(thread.id)} onChange={() => toggleChecked(thread.id)} />
              <button className={`conversation-row ${selectedId === thread.id ? "conversation-selected" : ""}`} onClick={() => { selectThread(thread.id, thread.labels.includes("UNREAD")); setMobileThread(true); }}>
                <span className="avatar">{initials(name)}</span>
                <span className="conversation-copy">
                  <span className="conversation-name">{name}<span className="channel-mark channel-email"><AtSign size={12} /></span></span>
                  <span className="conversation-company-label">{thread.subject || "(no subject)"}</span>
                  <span className="conversation-preview">{thread.snippet}</span>
                </span>
                <span className="conversation-meta"><span>{listTime(thread.date)}</span>{thread.labels.includes("UNREAD") && <b>•</b>}</span>
              </button>
              </div>
            );
          })}
          {nextToken && <div className="history-row"><button type="button" className="text-button" onClick={() => void loadMore()}>Load older conversations</button></div>}
          {loading && <div className="empty-list">Loading mail…</div>}
          {!loading && threads.length === 0 && <div className="empty-list">No conversations found.</div>}
        </div>
        <div className="inbox-footer"><span className="connection-dot connected" />{own || "Connecting to Gmail…"}</div>
      </section>

      <section className={`thread-panel ${mobileThread ? "mobile-visible" : ""}`}>
        {selected ? (
          <>
            <header className="thread-header">
              <button className="back-button" onClick={() => setMobileThread(false)} aria-label="Back to conversations"><ArrowLeft size={18} /></button>
              <span className="avatar">{initials(contact)}</span>
              <div className="thread-contact"><strong>{contact}</strong><span><span className="channel-mark channel-email"><AtSign size={11} /></span> Email <span className="header-separator">·</span> {selected.subject || "(no subject)"}</span></div>
              {folder !== "TRASH" && <div className="more-menu-wrap">
                <button type="button" className="icon-button" aria-label="Chat options" aria-haspopup="menu" onClick={(event) => { event.stopPropagation(); setOpenMenu(openMenu === "thread" ? "" : "thread"); }}><MoreVertical size={17} /></button>
                {openMenu === "thread" && <div className="more-menu" role="menu" style={{ right: 0, top: 34 }}>
                  <button type="button" role="menuitem" className="danger" onClick={() => void deleteChat()}><Trash2 size={13} /> Delete chat</button>
                </div>}
              </div>}
            </header>
            <div className="thread-toolbar">
              <div className="toolbar-left"><span className="open-status"><i /> {selected.count} {selected.count === 1 ? "message" : "messages"}</span></div>
              <div className="chat-actions">
                <button type="button" className={`composer-tool ${selected.labels.includes("STARRED") ? "starred" : ""}`} title={selected.labels.includes("STARRED") ? "Remove star" : "Star"} onClick={() => void change(selected.labels.includes("STARRED") ? [] : ["STARRED"], selected.labels.includes("STARRED") ? ["STARRED"] : [])}><Star size={15} /></button>
                {selected.labels.includes("INBOX")
                  ? <button type="button" className="composer-tool" title="Archive" onClick={() => void change([], ["INBOX"], folder === "")}><Archive size={15} /></button>
                  : folder !== "TRASH" && <button type="button" className="composer-tool" title="Move to inbox" onClick={() => void change(["INBOX"], [])}><Inbox size={15} /></button>}
                <button type="button" className="composer-tool" title="Mark as unread" onClick={() => void change(["UNREAD"], [])}><MailIcon size={15} /></button>
                <button type="button" className="composer-tool" title={folder === "SPAM" ? "Not spam" : "Report spam"} onClick={() => void change(folder === "SPAM" ? [] : ["SPAM"], folder === "SPAM" ? ["SPAM"] : [], true)}><ShieldAlert size={15} /></button>
                <span className="chat-menu">
                  <button type="button" className={`composer-tool ${labelMenu ? "active" : ""}`} title="Labels" aria-expanded={labelMenu} onClick={() => setLabelMenu((value) => !value)}><Tag size={15} /></button>
                  {labelMenu && (
                    <div className="chat-menu-list" onMouseLeave={() => setLabelMenu(false)}>
                      {labels.map((item) => {
                        const on = selected.labels.includes(item.id);
                        return <button key={item.id} type="button" onClick={() => void change(on ? [] : [item.id], on ? [item.id] : [])}>{on ? "✓ " : ""}{item.name}</button>;
                      })}
                      <button type="button" onClick={() => { setLabelMenu(false); void createLabel(); }}>+ Create label</button>
                    </div>
                  )}
                </span>
              </div>
              {folder === "TRASH" && <button type="button" className="chat-delete chat-restore" onClick={() => void restore()}><Undo2 size={13} /> Restore</button>}
              <button className={`auto-reply-toggle chat-auto-reply ${chatAutoReply ? "enabled" : ""}`} type="button" role="switch" aria-checked={chatAutoReply}
                onClick={() => void toggleAutoReply(!chatAutoReply, selected.id)} disabled={locked} title={lockedReason}>
                {autoReplyBusy ? <LoaderCircle size={14} className="spinning" /> : <Bot size={14} />}
                <span>AI auto-reply · this chat</span><strong>{chatAutoReply ? "ON" : "OFF"}</strong><i aria-hidden="true" />
              </button>
            </div>
            <div className="message-stream">
              {!open && <div className="empty-list">Loading messages…</div>}
              {messages.map((message, index) => {
                const mine = message.from.email.toLowerCase() === own.toLowerCase();
                const previous = messages[index - 1];
                const newDay = !previous || dayLabel(previous.date) !== dayLabel(message.date);
                const sender = message.from.name || message.from.email;
                const showAuthor = newDay || previous.from.email !== message.from.email;
                const time = new Date(message.date).toLocaleTimeString([], { hour: "numeric", minute: "2-digit" });
                return (
                  <Fragment key={message.id}>
                    {newDay && <div className="date-divider"><span />{dayLabel(message.date)}<span /></div>}
                    <div className={`message-row ${mine ? "message-outgoing" : "message-incoming"}`}>
                      {!mine && (showAuthor ? <span className="avatar message-avatar">{initials(sender)}</span> : <span className="message-avatar-spacer" />)}
                      <div className="message-content">
                        {showAuthor && <div className={`message-author ${mine ? "agent-author" : ""}`}>{mine ? "You" : sender} <span>· {time}</span></div>}
                        <div className="bubble-line">
                        <div className="message-bubble">
                          {previous === undefined && message.subject && <strong style={{ display: "block", marginBottom: 4 }}>{message.subject}</strong>}
                          <div dangerouslySetInnerHTML={{ __html: bodyHtml(message) || textToHtml(message.snippet) }} />
                          {message.attachments.filter(isPreviewable).map((item) => (
                            <AttachmentImage key={item.part_id} api={api} message={message} attachment={item} onOpen={() => void download(message, item)} />
                          ))}
                          {message.attachments.filter((item) => !isPreviewable(item)).map((item) => (
                            <button key={item.part_id} type="button" className="text-button" style={{ display: "flex", gap: 5, marginTop: 6 }} onClick={() => void download(message, item)}>
                              <Download size={12} /> {item.filename}
                            </button>
                          ))}
                        </div>
                        <div className="more-menu-wrap message-menu">
                          <button type="button" className="message-delete" aria-label="Message options" aria-haspopup="menu" title="More" onClick={(event) => { event.stopPropagation(); setOpenMenu(openMenu === message.id ? "" : message.id); }}><MoreVertical size={13} /></button>
                          {openMenu === message.id && <div className="more-menu" role="menu" style={mine ? { right: 0 } : { left: 0 }}>
                            {message.labels.includes("DRAFT")
                              ? <button type="button" role="menuitem" onClick={() => void editDraft(message)}><Pencil size={13} /> Edit draft</button>
                              : <>
                                  <button type="button" role="menuitem" onClick={() => { if (!mine) replyAll(message); editor.current?.focus(); }}><Reply size={13} /> {mine ? "Reply" : "Reply all"}</button>
                                  <button type="button" role="menuitem" onClick={() => copyMessage(message)}><Copy size={13} /> Copy</button>
                                  <button type="button" role="menuitem" onClick={() => openCompose(forwardData(message))}><Forward size={13} /> Forward</button>
                                  {mine && <button type="button" role="menuitem" onClick={() => editSent(message)}><Pencil size={13} /> Edit</button>}
                                </>}
                          </div>}
                        </div>
                        </div>
                      </div>
                    </div>
                  </Fragment>
                );
              })}
              <div ref={bottomRef} />
            </div>
            {folder !== "DRAFT" && <div className="composer-wrap">
              {error && <div className="inline-notice"><span>{error}</span><button onClick={() => setError("")} aria-label="Dismiss"><X size={14} /></button></div>}
              <form className={`composer ${dragging ? "drop" : ""}`} onSubmit={send}
                onDragOver={(event) => { if (event.dataTransfer.types.includes("Files")) { event.preventDefault(); setDragging(true); } }}
                onDragLeave={() => setDragging(false)}
                onDrop={(event) => { event.preventDefault(); setDragging(false); void addFiles(event.dataTransfer.files); }}>
                {showCc && <>
                  <label className="composer-field"><span>Cc</span><input value={cc} onChange={(event) => setCc(event.target.value)} aria-label="Cc" /></label>
                  <label className="composer-field"><span>Bcc</span><input value={bcc} onChange={(event) => setBcc(event.target.value)} aria-label="Bcc" /></label>
                </>}
                {files.length > 0 && (
                  <div className="composer-files">
                    {files.map((item, index) => (
                      <span key={`${item.filename}-${index}`}><Paperclip size={11} /><b>{item.filename}</b><small>{formatSize(item.size)}</small>
                        <button type="button" aria-label={`Remove ${item.filename}`} onClick={() => setFiles((items) => items.filter((entry) => entry !== item))}><X size={11} /></button></span>
                    ))}
                  </div>
                )}
                <div className="chat-editor" ref={editor} contentEditable={Boolean(open)} suppressContentEditableWarning role="textbox" aria-multiline="true"
                  aria-label="Write a reply" data-placeholder={`Reply to ${contact}…`} onInput={syncEditor}
                  onPaste={(event) => { event.preventDefault(); document.execCommand("insertText", false, event.clipboardData.getData("text/plain")); }}
                  onKeyDown={(event) => { if (event.key === "Enter" && !event.shiftKey) { event.preventDefault(); event.currentTarget.closest("form")?.requestSubmit(); } }} />
                {showFormat && (
                  <div className="composer-format" onMouseDown={(event) => event.preventDefault()}>
                    <button type="button" className="composer-tool" title="Bold" onClick={() => format("bold")}><Bold size={14} /></button>
                    <button type="button" className="composer-tool" title="Italic" onClick={() => format("italic")}><Italic size={14} /></button>
                    <button type="button" className="composer-tool" title="Underline" onClick={() => format("underline")}><Underline size={14} /></button>
                    <span className="composer-divider" />
                    <button type="button" className="composer-tool" title="Numbered list" onClick={() => format("insertOrderedList")}><ListOrdered size={14} /></button>
                    <button type="button" className="composer-tool" title="Bulleted list" onClick={() => format("insertUnorderedList")}><List size={14} /></button>
                    <button type="button" className="composer-tool" title="Insert link" onClick={addLink}><Link2 size={14} /></button>
                    <button type="button" className="composer-tool" title="Remove formatting" onClick={() => format("removeFormat")}><RemoveFormatting size={14} /></button>
                  </div>
                )}
                <div className="composer-controls">
                  <div className="composer-tools">
                    <label className="composer-tool" title="Attach files" aria-label="Attach files"><Paperclip size={16} />
                      <input type="file" multiple onChange={(event) => { void addFiles(event.target.files); event.target.value = ""; }} /></label>
                    <button type="button" className={`composer-tool ${showFormat ? "active" : ""}`} title="Formatting" aria-pressed={showFormat} onClick={() => setShowFormat((value) => !value)}><Type size={16} /></button>
                    <button type="button" className={`composer-tool ${showCc ? "active" : ""}`} title="Cc / Bcc" aria-pressed={showCc} onClick={() => setShowCc((value) => !value)}><Users size={16} /></button>
                  </div>
                  <div className="send-controls">
                    <button className="ai-reply-button" type="button" onClick={() => void draftWithAI()} disabled={drafting || !open}>
                      {drafting ? <LoaderCircle size={14} className="spinning" /> : <Sparkles size={14} />}<span>{drafting ? "Drafting…" : "AI reply"}</span>
                    </button>
                    <button className="send-button" type="submit" disabled={(!hasText && files.length === 0) || !open}>
                      <Send size={14} /><span>Send</span>
                    </button>
                  </div>
                </div>
              </form>
              <div className="composer-hint">Press <kbd>↵</kbd> to send <span>·</span> <kbd>⇧ ↵</kbd> for a new line</div>
            </div>}
          </>
        ) : (
          <div className="thread-empty">
            <div className="empty-icon"><Mail size={22} /></div>
            <h2>{error || "Your inbox is all yours"}</h2>
            <p>Choose an email conversation to read it, or write a new message.</p>
            <button className="primary-button" onClick={() => openCompose(emptyCompose())}><Plus size={16} /> New email</button>
          </div>
        )}
      </section>

      <aside className="details-panel">
        {selected ? (
          <>
            <div className="details-header"><h2>Contact details</h2></div>
            <div className="contact-card"><span className="avatar avatar-large">{initials(contact)}</span><h3>{contact}</h3><span className="contact-company">Email contact</span></div>
            <div className="detail-section">
              <div className="detail-section-title"><span>ABOUT</span></div>
              <div className="detail-row"><span className="detail-icon"><AtSign size={15} /></span><span><small>Email</small><strong>{contactEmail || "—"}</strong></span></div>
              <div className="detail-row"><span className="detail-icon"><Users size={15} /></span><span><small>Subject</small><strong>{selected.subject || "(no subject)"}</strong></span></div>
              <div className="detail-row"><span className="detail-icon"><Mail size={15} /></span><span><small>Mailbox</small><strong>{own}</strong></span></div>
            </div>
          </>
        ) : <div className="details-placeholder"><Users size={20} /><span>Contact details will appear here</span></div>}
      </aside>

      {toast && (
        <div className="chat-toast" role="status">{toast.text}{toast.undo && <button type="button" onClick={toast.undo}>Undo</button>}<button type="button" aria-label="Dismiss" onClick={() => setToast(null)}><X size={13} /></button></div>
      )}

      {compose && (
        <div className="gm-compose-dock">
          <ComposeWindow key={compose.key} api={api} initial={compose.data} onClose={() => setCompose(null)} onDraftsChanged={() => void refresh()}
            onSend={(data) => {
              setCompose(null);
              queueSend(data, () => openCompose(data));
            }} />
        </div>
      )}
    </>
  );
}
