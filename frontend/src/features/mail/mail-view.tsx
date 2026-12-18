"use client";

import { FormEvent, ReactNode, useCallback, useEffect, useRef, useState } from "react";
import {
  AlertOctagon, Archive, ArrowLeft, ChevronLeft, ChevronRight, File, FolderInput, Inbox, Mail, MailOpen, Menu, Pencil, Plus,
  RefreshCw, Search, Send, ShieldCheck, SlidersHorizontal, Star, Tag, Tags, Trash2, Undo2, X,
} from "lucide-react";
import { Attachment, ComposeData, MailError, MailLabel, MailMessage, ThreadSummary, mailApi } from "./api";
import { ComposeWindow, emptyCompose } from "./compose-window";
import { sanitizeHtml, textToHtml } from "./html";
import { ReplyKind, ThreadView, replyData } from "./thread-view";
import "./mail.css";

const FOLDERS = [
  { id: "INBOX", name: "Inbox", icon: Inbox },
  { id: "STARRED", name: "Starred", icon: Star },
  { id: "IMPORTANT", name: "Important", icon: Tag },
  { id: "SENT", name: "Sent", icon: Send },
  { id: "DRAFT", name: "Drafts", icon: File },
  { id: "", name: "All Mail", icon: Mail },
  { id: "SPAM", name: "Spam", icon: AlertOctagon },
  { id: "TRASH", name: "Trash", icon: Trash2 },
];
const CATEGORIES = [
  { id: "primary", name: "Primary" },
  { id: "promotions", name: "Promotions" },
  { id: "social", name: "Social" },
  { id: "updates", name: "Updates" },
];
const SHORTCUTS = [
  ["c", "Compose"], ["/", "Search"], ["j / k", "Next / previous conversation"], ["o or Enter", "Open"], ["u", "Back to list"],
  ["x", "Select"], ["s", "Star"], ["e", "Archive"], ["#", "Delete"], ["!", "Report spam"], ["Shift + i", "Mark as read"],
  ["Shift + u", "Mark as unread"], ["r / a / f", "Reply / reply all / forward"], ["Ctrl + Enter", "Send"], ["?", "Show shortcuts"],
];
const SEARCH_FIELDS = [
  { key: "from", label: "From" }, { key: "to", label: "To" }, { key: "subject", label: "Subject" },
  { key: "words", label: "Has the words" }, { key: "without", label: "Doesn't have" },
  { key: "after", label: "After", type: "date" }, { key: "before", label: "Before", type: "date" },
];
const EMPTY_PAGE = { key: "", threads: [] as ThreadSummary[], next: "" };

type OpenThread = { id: string; messages: MailMessage[] };
type ComposeSlot = { key: number; data: ComposeData; restored?: boolean };
type Toast = { text: string; undo?: () => void };

function shortDate(value: number) {
  const date = new Date(value);
  const now = new Date();
  if (date.toDateString() === now.toDateString()) return new Intl.DateTimeFormat(undefined, { hour: "numeric", minute: "2-digit" }).format(date);
  return new Intl.DateTimeFormat(undefined, date.getFullYear() === now.getFullYear() ? { month: "short", day: "numeric" } : { dateStyle: "short" }).format(date);
}

type Props = {
  companyId: string;
  /** The inbox's company header and channel tabs, shown above the mail folders. */
  panelHeader: ReactNode;
};

export function MailView({ companyId, panelHeader }: Props) {
  const [api] = useState(() => mailApi(companyId));
  const [profile, setProfile] = useState<{ email: string } | null>(null);
  const [connectionError, setConnectionError] = useState("");
  const [labels, setLabels] = useState<MailLabel[]>([]);
  const [folder, setFolder] = useState("INBOX");
  const [category, setCategory] = useState("primary");
  const [query, setQuery] = useState("");
  const [searchText, setSearchText] = useState("");
  const [advanced, setAdvanced] = useState<Record<string, string> | null>(null);
  const [tokens, setTokens] = useState<string[]>([""]);
  const [page, setPage] = useState(EMPTY_PAGE);
  const [selected, setSelected] = useState<string[]>([]);
  const [cursor, setCursor] = useState(0);
  const [open, setOpen] = useState<OpenThread | null>(null);
  const [composes, setComposes] = useState<ComposeSlot[]>([]);
  const [toast, setToast] = useState<Toast | null>(null);
  const [error, setError] = useState("");
  const [showNav, setShowNav] = useState(false);
  const [showHelp, setShowHelp] = useState(false);
  const searchInput = useRef<HTMLInputElement>(null);
  const composeSequence = useRef(0);
  const pendingSends = useRef(0);
  const mounted = useRef(true);

  const listLabel = query ? "" : folder;
  const listQuery = query || (folder === "INBOX" ? `category:${category}` : "");
  const token = tokens[tokens.length - 1];
  const viewKey = JSON.stringify([listLabel, listQuery, token]);
  const viewKeyRef = useRef(viewKey);
  const loading = page.key !== viewKey && !connectionError;
  const threads = page.key === viewKey ? page.threads : [];

  const fail = useCallback((reason: unknown) => {
    setError(reason instanceof Error ? reason.message : "Something went wrong.");
  }, []);

  const loadThreads = useCallback(async () => {
    const [label, q, pageToken] = JSON.parse(viewKey) as string[];
    try {
      const result = await api.threads(label, q, pageToken);
      // A slower answer for a folder the user has left must not replace the current one.
      if (viewKeyRef.current === viewKey) setPage({ key: viewKey, threads: result.threads, next: result.next_page_token });
    } catch (reason) {
      if (viewKeyRef.current !== viewKey) return;
      setPage({ key: viewKey, threads: [], next: "" });
      fail(reason);
    }
  }, [api, viewKey, fail]);

  const loadLabels = useCallback(async () => {
    try {
      setLabels(await api.labels());
    } catch (reason) {
      fail(reason);
    }
  }, [api, fail]);

  const refresh = useCallback(() => {
    void loadThreads();
    void loadLabels();
  }, [loadThreads, loadLabels]);

  useEffect(() => {
    mounted.current = true;
    api.profile()
      .then(setProfile)
      .catch((reason: MailError) => setConnectionError(reason.message));
    return () => {
      mounted.current = false;
    };
  }, [api]);

  useEffect(() => {
    viewKeyRef.current = viewKey;
    if (!profile) return;
    const timer = window.setTimeout(() => void loadThreads(), 0);
    const interval = window.setInterval(() => void loadThreads(), 60000);
    return () => {
      window.clearTimeout(timer);
      window.clearInterval(interval);
    };
  }, [profile, viewKey, loadThreads]);

  useEffect(() => {
    if (!profile) return;
    const timer = window.setTimeout(() => void loadLabels(), 0);
    return () => window.clearTimeout(timer);
  }, [profile, loadLabels]);

  useEffect(() => {
    const warn = (event: BeforeUnloadEvent) => {
      if (pendingSends.current) event.preventDefault();
    };
    window.addEventListener("beforeunload", warn);
    return () => window.removeEventListener("beforeunload", warn);
  }, []);

  useEffect(() => {
    if (!toast) return;
    const timer = window.setTimeout(() => setToast(null), 6000);
    return () => window.clearTimeout(timer);
  }, [toast]);

  function resetView() {
    setTokens([""]);
    setSelected([]);
    setCursor(0);
    setOpen(null);
    setError("");
    setShowNav(false);
  }

  function openFolder(id: string) {
    resetView();
    setFolder(id);
    setQuery("");
    setSearchText("");
    setAdvanced(null);
  }

  function search(text: string) {
    resetView();
    setQuery(text.trim());
    setSearchText(text);
    setAdvanced(null);
  }

  function submitAdvanced(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const fields = advanced ?? {};
    const quoted = (value: string) => (/\s/.test(value) ? `(${value})` : value);
    const parts = ["from", "to", "subject"].filter((key) => fields[key]).map((key) => `${key}:${quoted(fields[key])}`);
    if (fields.words) parts.push(fields.words);
    if (fields.without) parts.push(`-{${fields.without}}`);
    if (fields.after) parts.push(`after:${fields.after.replaceAll("-", "/")}`);
    if (fields.before) parts.push(`before:${fields.before.replaceAll("-", "/")}`);
    if (fields.attachment) parts.push("has:attachment");
    search(parts.join(" "));
  }

  // ---------- compose ----------

  function compose(data: ComposeData = emptyCompose(), restored = false) {
    composeSequence.current += 1;
    const key = composeSequence.current;
    setComposes((items) => {
      if (data.draft_id && items.some((item) => item.data.draft_id === data.draft_id)) return items;
      if (items.length >= 3) {
        setError("Close a draft before opening another.");
        return items;
      }
      return [...items, { key, data, restored }];
    });
  }

  const closeCompose = (key: number) => setComposes((items) => items.filter((item) => item.key !== key));

  function queueSend(key: number, data: ComposeData) {
    closeCompose(key);
    pendingSends.current += 1;
    const timer = window.setTimeout(async () => {
      try {
        await api.send(data);
        if (mounted.current) {
          setToast({ text: "Message sent." });
          refresh();
        }
      } catch (reason) {
        const message = reason instanceof Error ? reason.message : "The message was not sent.";
        if (mounted.current) {
          setError(`Not sent: ${message}`);
          compose(data, true);
        } else {
          window.alert(`Your message "${data.subject}" was not sent: ${message} Check Drafts.`);
        }
      } finally {
        pendingSends.current -= 1;
      }
    }, 5000);
    setToast({
      text: "Sending…",
      undo: () => {
        window.clearTimeout(timer);
        pendingSends.current -= 1;
        compose(data, true);
      },
    });
  }

  async function editDraft(message: MailMessage) {
    try {
      const draft = await api.draftForMessage(message.id);
      const saved = draft.message;
      const format = (list: MailMessage["to"]) => list.map((person) => (person.name ? `"${person.name.replace(/["\\]/g, "")}" <${person.email}>` : person.email)).join(", ");
      compose(emptyCompose({
        draft_id: draft.draft_id,
        to: format(saved.to),
        cc: format(saved.cc),
        bcc: format(saved.bcc),
        subject: saved.subject,
        html: saved.html ? sanitizeHtml(saved.html) : textToHtml(saved.text),
        // Keeps a reply draft in its conversation when it is saved again.
        reply_to_message_id: open?.messages.filter((item) => !item.labels.includes("DRAFT")).at(-1)?.id ?? null,
        existing_attachments: saved.attachments.map((item) => ({ message_id: saved.id, part_id: item.part_id, filename: item.filename, size: item.size })),
      }));
    } catch (reason) {
      fail(reason);
    }
  }

  // ---------- reading and organising ----------

  async function openThread(summary: ThreadSummary) {
    setError("");
    try {
      const thread = await api.thread(summary.id);
      const draft = thread.messages.filter((message) => message.labels.includes("DRAFT")).at(-1);
      if (folder === "DRAFT" && !query && draft) {
        // A reply draft keeps its conversation; a new message has nothing else to reply to.
        const original = thread.messages.filter((message) => !message.labels.includes("DRAFT")).at(-1);
        if (!original) {
          await editDraft(draft);
          return;
        }
      }
      setOpen(thread);
      if (summary.labels.includes("UNREAD")) {
        await api.modify([summary.id], [], ["UNREAD"]);
        setPage((current) => ({ ...current, threads: current.threads.map((item) => (item.id === summary.id ? { ...item, labels: item.labels.filter((label) => label !== "UNREAD") } : item)) }));
        void loadLabels();
      }
    } catch (reason) {
      fail(reason);
    }
  }

  async function run(action: () => Promise<void>, done?: Toast) {
    setError("");
    try {
      await action();
      if (done) setToast(done);
    } catch (reason) {
      fail(reason);
    }
    refresh();
  }

  const hide = (ids: string[]) => {
    setPage((current) => ({ ...current, threads: current.threads.filter((item) => !ids.includes(item.id)) }));
    setSelected((items) => items.filter((id) => !ids.includes(id)));
    setOpen((current) => (current && ids.includes(current.id) ? null : current));
  };

  const count = (ids: string[]) => (ids.length === 1 ? "Conversation" : `${ids.length} conversations`);

  function modify(ids: string[], add: string[], remove: string[], message: string, leavesList = false) {
    if (!ids.length) return;
    if (leavesList) hide(ids);
    else setPage((current) => ({
      ...current,
      threads: current.threads.map((item) => (ids.includes(item.id) ? { ...item, labels: [...item.labels.filter((label) => !remove.includes(label)), ...add] } : item)),
    }));
    void run(() => api.modify(ids, add, remove), {
      text: message,
      undo: leavesList ? () => void run(() => api.modify(ids, remove, add)) : undefined,
    });
  }

  const archive = (ids: string[]) => modify(ids, [], ["INBOX"], `${count(ids)} archived.`, folder === "INBOX");
  const spam = (ids: string[]) => modify(ids, ["SPAM"], ["INBOX"], `${count(ids)} reported as spam.`, true);
  const notSpam = (ids: string[]) => modify(ids, ["INBOX"], ["SPAM"], `${count(ids)} moved to Inbox.`, true);
  const markRead = (ids: string[]) => modify(ids, [], ["UNREAD"], `${count(ids)} marked as read.`);
  const markUnread = (ids: string[]) => {
    modify(ids, ["UNREAD"], [], `${count(ids)} marked as unread.`);
    setOpen(null);
  };

  function trash(ids: string[]) {
    if (!ids.length) return;
    hide(ids);
    if (folder === "DRAFT" && !query) {
      // As in Gmail, deleting from Drafts discards only the drafts, not the conversation.
      void run(async () => {
        for (const id of ids) {
          const thread = await api.thread(id);
          for (const message of thread.messages.filter((item) => item.labels.includes("DRAFT"))) {
            await api.deleteDraft((await api.draftForMessage(message.id)).draft_id);
          }
        }
      }, { text: "Draft discarded." });
      return;
    }
    void run(() => api.trash(ids), { text: `${count(ids)} moved to Trash.`, undo: () => void run(() => api.untrash(ids)) });
  }

  function restore(ids: string[]) {
    hide(ids);
    void run(async () => {
      await api.untrash(ids);
      await api.modify(ids, ["INBOX"], []);
    }, { text: `${count(ids)} moved to Inbox.` });
  }

  function star(id: string, starred: boolean) {
    modify([id], starred ? [] : ["STARRED"], starred ? ["STARRED"] : [], starred ? "Star removed." : "Starred.");
    setOpen((current) => current && current.id === id ? {
      ...current,
      messages: current.messages.map((message) => ({ ...message, labels: [...message.labels.filter((label) => label !== "STARRED"), ...(starred ? [] : ["STARRED"])] })),
    } : current);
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

  function createLabel() {
    const name = window.prompt("New label name")?.trim();
    if (name) void run(() => api.createLabel(name), { text: `Label "${name}" created.` });
  }

  function renameLabel(label: MailLabel) {
    const name = window.prompt("Rename label", label.name)?.trim();
    if (name && name !== label.name) void run(() => api.renameLabel(label.id, name));
  }

  function deleteLabel(label: MailLabel) {
    if (!window.confirm(`Delete the label "${label.name}" from Gmail? Messages with it are kept.`)) return;
    if (folder === label.id) openFolder("INBOX");
    void run(() => api.deleteLabel(label.id), { text: "Label deleted." });
  }

  // ---------- keyboard ----------

  const targetIds = open ? [open.id] : selected.length ? selected : threads[cursor] ? [threads[cursor].id] : [];
  const lastMessage = open?.messages.filter((message) => !message.labels.includes("DRAFT")).at(-1);
  const reply = (message: MailMessage, kind: ReplyKind) => compose(replyData(message, kind, profile?.email ?? ""));

  const shortcut = useRef<(event: KeyboardEvent) => void>(() => undefined);
  useEffect(() => {
    shortcut.current = (event) => {
      const target = event.target as HTMLElement;
      if (event.ctrlKey || event.metaKey || event.altKey || !profile) return;
      if (target.isContentEditable || ["INPUT", "TEXTAREA", "SELECT"].includes(target.tagName)) return;
      // Enter on a focused button must keep activating that button.
      if (event.key === "Enter" && ["BUTTON", "A", "SUMMARY"].includes(target.tagName)) return;
      const current = threads[cursor];
      const actions: Record<string, () => void> = {
        c: () => compose(),
        "/": () => searchInput.current?.focus(),
        j: () => setCursor((value) => Math.min(value + 1, Math.max(threads.length - 1, 0))),
        k: () => setCursor((value) => Math.max(value - 1, 0)),
        o: () => { if (current) void openThread(current); },
        Enter: () => { if (current && !open) void openThread(current); },
        u: () => setOpen(null),
        Escape: () => { setOpen(null); setShowHelp(false); },
        x: () => { if (current) setSelected((items) => (items.includes(current.id) ? items.filter((id) => id !== current.id) : [...items, current.id])); },
        s: () => { if (current) star(current.id, current.labels.includes("STARRED")); },
        e: () => archive(targetIds),
        "#": () => trash(targetIds),
        "!": () => spam(targetIds),
        I: () => markRead(targetIds),
        U: () => markUnread(targetIds),
        r: () => { if (lastMessage) reply(lastMessage, "reply"); },
        a: () => { if (lastMessage) reply(lastMessage, "replyAll"); },
        f: () => { if (lastMessage) reply(lastMessage, "forward"); },
        "?": () => setShowHelp((value) => !value),
      };
      const action = actions[event.key];
      if (action) {
        event.preventDefault();
        action();
      }
    };
  });
  useEffect(() => {
    const listen = (event: KeyboardEvent) => shortcut.current(event);
    window.addEventListener("keydown", listen);
    return () => window.removeEventListener("keydown", listen);
  }, []);

  // ---------- rendering ----------

  if (connectionError) {
    return (
      <section className="gm-root">
        <aside className="gm-side gm-side-fixed">{panelHeader}</aside>
        <div className="gm-blocked">
          <Mail size={30} />
          <h2>Mail is not available</h2>
          <p>{connectionError}</p>
        </div>
      </section>
    );
  }

  const userLabels = labels.filter((label) => label.type === "user").sort((a, b) => a.name.localeCompare(b.name));
  const current = labels.find((label) => label.id === folder);
  const title = query ? "Search results" : FOLDERS.find((item) => item.id === folder)?.name ?? current?.name ?? "Mail";
  const start = (tokens.length - 1) * 50 + (threads.length ? 1 : 0);
  const end = (tokens.length - 1) * 50 + threads.length;
  const total = page.next ? "many" : String(end);
  const allSelected = threads.length > 0 && threads.every((item) => selected.includes(item.id));
  const openIndex = open ? threads.findIndex((item) => item.id === open.id) : -1;
  const openSummary = open ? threads[openIndex] : undefined;
  const labelled = (id: string) => targetIds.every((target) => (target === open?.id
    ? open.messages.some((message) => message.labels.includes(id))
    : threads.find((item) => item.id === target)?.labels.includes(id)));

  const actionButton = (name: string, icon: ReactNode, onClick: () => void) => (
    <button type="button" className="gm-icon" title={name} aria-label={name} onClick={onClick}>{icon}</button>
  );

  const bulkActions = (
    <>
      {folder === "TRASH" && !query
        ? actionButton("Move to Inbox", <Undo2 size={16} />, () => restore(targetIds))
        : <>
            {folder !== "DRAFT" && actionButton("Archive", <Archive size={16} />, () => archive(targetIds))}
            {folder === "SPAM" && !query
              ? actionButton("Not spam", <ShieldCheck size={16} />, () => notSpam(targetIds))
              : folder !== "DRAFT" && actionButton("Report spam", <AlertOctagon size={16} />, () => spam(targetIds))}
            {actionButton(folder === "DRAFT" && !query ? "Discard drafts" : "Delete", <Trash2 size={16} />, () => trash(targetIds))}
          </>}
      {actionButton("Mark as read", <MailOpen size={16} />, () => markRead(targetIds))}
      {actionButton("Mark as unread", <Mail size={16} />, () => markUnread(targetIds))}
      {[
        { name: "Move to", icon: <FolderInput size={16} />, pick: (label: MailLabel) => modify(targetIds, [label.id], ["INBOX"], `Moved to ${label.name}.`, folder === "INBOX") },
        {
          name: "Labels", icon: <Tags size={16} />, pick: (label: MailLabel) => (labelled(label.id)
            ? modify(targetIds, [], [label.id], `Removed ${label.name}.`)
            : modify(targetIds, [label.id], [], `Added ${label.name}.`)),
        },
      ].map((menu) => (
        <details className="gm-menu" key={menu.name}>
          <summary className="gm-icon" title={menu.name}>{menu.icon}</summary>
          <div onClick={(event) => event.currentTarget.parentElement?.removeAttribute("open")}>
            {userLabels.map((label) => <button type="button" key={label.id} onClick={() => menu.pick(label)}>{menu.name === "Labels" && labelled(label.id) ? "✓ " : ""}{label.name}</button>)}
            <button type="button" onClick={createLabel}><Plus size={12} /> Create new label</button>
          </div>
        </details>
      ))}
    </>
  );

  return (
    <section className="gm-root">
      <aside className={`gm-side ${showNav ? "show" : ""}`}>
        {panelHeader}
        <nav className="gm-nav" aria-label="Mail folders">
          <button type="button" className="gm-compose-button" onClick={() => compose()} disabled={!profile}><Pencil size={15} /> Compose</button>
          {FOLDERS.map((item) => {
            const Icon = item.icon;
            const info = labels.find((label) => label.id === item.id);
            const number = item.id === "DRAFT" ? info?.total : ["INBOX", "SPAM"].includes(item.id) ? info?.unread : 0;
            return <button type="button" key={item.name} className={`gm-folder ${!query && folder === item.id ? "active" : ""}`} onClick={() => openFolder(item.id)}><Icon size={15} /><span>{item.name}</span>{number ? <b>{number}</b> : null}</button>;
          })}
          <div className="gm-labels-title"><span>Labels</span><button type="button" className="gm-icon" title="Create new label" onClick={createLabel}><Plus size={14} /></button></div>
          {userLabels.map((label) => (
            <div key={label.id} className={`gm-folder ${!query && folder === label.id ? "active" : ""}`}>
              <button type="button" onClick={() => openFolder(label.id)}><Tag size={14} /><span>{label.name}</span>{label.unread ? <b>{label.unread}</b> : null}</button>
              <button type="button" className="gm-icon" title={`Rename ${label.name}`} onClick={() => renameLabel(label)}><Pencil size={11} /></button>
              <button type="button" className="gm-icon" title={`Delete ${label.name}`} onClick={() => deleteLabel(label)}><Trash2 size={11} /></button>
            </div>
          ))}
        </nav>
      </aside>

      <div className="gm-content">
      <header className="gm-topbar">
        <button type="button" className="gm-icon gm-menu-button" aria-label="Show folders" onClick={() => setShowNav((value) => !value)}><Menu size={18} /></button>
        <div className="gm-search">
          <form onSubmit={(event) => { event.preventDefault(); search(searchText); }}>
            <Search size={15} />
            <input ref={searchInput} value={searchText} onChange={(event) => setSearchText(event.target.value)} placeholder="Search mail" aria-label="Search mail" />
            {(searchText || query) && <button type="button" className="gm-icon" aria-label="Clear search" onClick={() => openFolder(folder)}><X size={14} /></button>}
            <button type="button" className="gm-icon" title="Search options" aria-expanded={Boolean(advanced)} onClick={() => setAdvanced((value) => (value ? null : {}))}><SlidersHorizontal size={14} /></button>
          </form>
          {advanced && (
            <form className="gm-advanced" onSubmit={submitAdvanced}>
              {SEARCH_FIELDS.map((field) => <label key={field.key}>{field.label}<input type={field.type ?? "text"} value={advanced[field.key] ?? ""} onChange={(event) => setAdvanced((value) => ({ ...value, [field.key]: event.target.value }))} /></label>)}
              <label className="gm-check"><input type="checkbox" checked={Boolean(advanced.attachment)} onChange={(event) => setAdvanced((value) => ({ ...value, attachment: event.target.checked ? "1" : "" }))} /> Has attachment</label>
              <button type="submit" className="gm-send">Search</button>
            </form>
          )}
        </div>
        <small className="gm-address">{profile?.email ?? "Connecting…"}</small>
        <button type="button" className="gm-icon" title="Keyboard shortcuts" onClick={() => setShowHelp(true)}>?</button>
      </header>

      {error && <div className="gm-banner error" role="alert">{error}<button type="button" className="gm-icon" aria-label="Dismiss" onClick={() => setError("")}><X size={14} /></button></div>}


        <div className="gm-main">
          <div className="gm-toolbar">
            {open ? actionButton("Back to list", <ArrowLeft size={16} />, () => setOpen(null)) : (
              <input type="checkbox" aria-label="Select all" checked={allSelected} onChange={() => setSelected(allSelected ? [] : threads.map((item) => item.id))} />
            )}
            {open || selected.length ? bulkActions : actionButton("Refresh", <RefreshCw size={15} />, refresh)}
            <span className="gm-spacer" />
            {open ? (
              openIndex >= 0 && <>
                <small>{openIndex + 1} of {threads.length}</small>
                <button type="button" className="gm-icon" title="Newer" disabled={openIndex === 0} onClick={() => void openThread(threads[openIndex - 1])}><ChevronLeft size={16} /></button>
                <button type="button" className="gm-icon" title="Older" disabled={openIndex >= threads.length - 1} onClick={() => void openThread(threads[openIndex + 1])}><ChevronRight size={16} /></button>
              </>
            ) : <>
              <small>{start}–{end} of {total}</small>
              <button type="button" className="gm-icon" title="Newer" disabled={tokens.length === 1} onClick={() => { setTokens((items) => items.slice(0, -1)); setSelected([]); setCursor(0); }}><ChevronLeft size={16} /></button>
              <button type="button" className="gm-icon" title="Older" disabled={!page.next || loading} onClick={() => { setTokens((items) => [...items, page.next]); setSelected([]); setCursor(0); }}><ChevronRight size={16} /></button>
            </>}
          </div>

          {open ? (
            <div className="gm-scroll">
              <h2 className="gm-subject">
                {open.messages[0]?.subject || "(no subject)"}
                {userLabels.filter((label) => openSummary?.labels.includes(label.id)).map((label) => <span className="gm-chip" key={label.id}>{label.name}</span>)}
              </h2>
              <ThreadView key={open.id} messages={open.messages} ownAddress={profile?.email ?? ""} onReply={reply} onDownload={(message, item) => void download(message, item)} onEditDraft={(message) => void editDraft(message)}
                onStar={(message) => star(open.id, message.labels.includes("STARRED"))} />
            </div>
          ) : (
            <div className="gm-scroll">
              {!query && folder === "INBOX" && (
                <div className="gm-tabs" role="tablist">
                  {CATEGORIES.map((item) => <button type="button" role="tab" aria-selected={category === item.id} className={category === item.id ? "active" : ""} key={item.id} onClick={() => { resetView(); setCategory(item.id); }}>{item.name}</button>)}
                </div>
              )}
              {!query && (folder === "TRASH" || folder === "SPAM") && <p className="gm-note">Gmail permanently deletes messages in {title} after 30 days.</p>}
              {loading && <p className="gm-empty">Loading…</p>}
              {!loading && threads.length === 0 && <p className="gm-empty">{query ? "No messages matched your search." : `Nothing in ${title}.`}</p>}
              <ul className="gm-list" aria-label={title}>
                {threads.map((thread, index) => {
                  const unread = thread.labels.includes("UNREAD");
                  const starred = thread.labels.includes("STARRED");
                  const important = thread.labels.includes("IMPORTANT");
                  const who = folder === "SENT" && !query ? `To: ${thread.to.join(", ")}` : thread.participants.join(", ");
                  return (
                    <li key={thread.id} className={`${unread ? "unread" : ""} ${selected.includes(thread.id) ? "selected" : ""} ${cursor === index ? "cursor" : ""}`} onClick={() => { setCursor(index); void openThread(thread); }}>
                      <input type="checkbox" aria-label={`Select ${thread.subject}`} checked={selected.includes(thread.id)} onClick={(event) => event.stopPropagation()} onChange={() => setSelected((items) => (items.includes(thread.id) ? items.filter((id) => id !== thread.id) : [...items, thread.id]))} />
                      <button type="button" className={`gm-icon gm-star ${starred ? "on" : ""}`} aria-label={starred ? "Remove star" : "Star"} onClick={(event) => { event.stopPropagation(); star(thread.id, starred); }}><Star size={14} /></button>
                      <button type="button" className={`gm-icon gm-important ${important ? "on" : ""}`} aria-label={important ? "Mark not important" : "Mark important"} onClick={(event) => { event.stopPropagation(); modify([thread.id], important ? [] : ["IMPORTANT"], important ? ["IMPORTANT"] : [], important ? "Marked not important." : "Marked important."); }}><Tag size={13} /></button>
                      <span className="gm-who">{who}{thread.count > 1 && <small> {thread.count}</small>}</span>
                      <button type="button" className="gm-summary">
                        {userLabels.filter((label) => thread.labels.includes(label.id)).map((label) => <span className="gm-chip" key={label.id}>{label.name}</span>)}
                        {thread.labels.includes("DRAFT") && <em>Draft</em>}
                        <strong>{thread.subject || "(no subject)"}</strong>
                        <span> – {new DOMParser().parseFromString(thread.snippet, "text/html").body.textContent}</span>
                      </button>
                      <time>{shortDate(thread.date)}</time>
                      <div className="gm-row-actions" onClick={(event) => event.stopPropagation()}>
                        {folder === "TRASH" && !query
                          ? actionButton("Move to Inbox", <Undo2 size={14} />, () => restore([thread.id]))
                          : <>
                              {folder !== "DRAFT" && actionButton("Archive", <Archive size={14} />, () => archive([thread.id]))}
                              {actionButton("Delete", <Trash2 size={14} />, () => trash([thread.id]))}
                              {actionButton(unread ? "Mark as read" : "Mark as unread", unread ? <MailOpen size={14} /> : <Mail size={14} />, () => (unread ? markRead([thread.id]) : markUnread([thread.id])))}
                            </>}
                      </div>
                    </li>
                  );
                })}
              </ul>
            </div>
          )}
        </div>
      </div>

      <div className="gm-compose-dock">
        {composes.map((slot) => <ComposeWindow key={slot.key} api={api} initial={slot.data} restored={slot.restored} onClose={() => closeCompose(slot.key)} onSend={(data) => queueSend(slot.key, data)} onDraftsChanged={refresh} />)}
      </div>

      {toast && <div className="gm-toast" role="status">{toast.text}{toast.undo && <button type="button" onClick={() => { toast.undo?.(); setToast(null); }}>Undo</button>}<button type="button" aria-label="Dismiss" onClick={() => setToast(null)}><X size={13} /></button></div>}

      {showHelp && (
        <div className="gm-help" role="dialog" aria-label="Keyboard shortcuts" onClick={() => setShowHelp(false)}>
          <div onClick={(event) => event.stopPropagation()}>
            <header><strong>Keyboard shortcuts</strong><button type="button" className="gm-icon" aria-label="Close" onClick={() => setShowHelp(false)}><X size={15} /></button></header>
            <dl>{SHORTCUTS.map(([key, meaning]) => <div key={key}><dt><kbd>{key}</kbd></dt><dd>{meaning}</dd></div>)}</dl>
          </div>
        </div>
      )}
    </section>
  );
}
