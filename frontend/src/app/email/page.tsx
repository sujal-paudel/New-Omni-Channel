"use client";

import { ArrowLeft, CheckCircle2, LoaderCircle, Mail, Paperclip, Search, Send, Settings, XCircle } from "lucide-react";
import Link from "next/link";
import { FormEvent, useEffect, useRef, useState } from "react";
import { useAuth } from "@/contexts/auth-context";

const API_BASE = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

function authHeaders(): Record<string, string> {
  const token = window.localStorage.getItem("omni_auth_token") ?? "";
  return { Authorization: `Bearer ${token}` };
}

type SMTPConfig = {
  host: string;
  port: number;
  use_starttls: boolean;
  username_configured: boolean;
  username: string | null;
  mail_from: string | null;
  mail_from_name: string | null;
  password_configured: boolean;
  configured: boolean;
};

type EmailRecord = {
  id: string;
  organization_id: string;
  sender: string;
  recipients: string[];
  cc: string[];
  bcc: string[];
  subject: string;
  status: "queued" | "sent" | "failed";
  created_at: string;
  sent_at: string | null;
  failure_reason: string | null;
  attachments: { filename: string; content_type: string; size: number }[];
};

export default function EmailPage() {
  const { user } = useAuth();
  const editorRef = useRef<HTMLDivElement>(null);
  const [to, setTo] = useState("");
  const [cc, setCc] = useState("");
  const [bcc, setBcc] = useState("");
  const [subject, setSubject] = useState("");
  const [text, setText] = useState("");
  const [attachments, setAttachments] = useState<File[]>([]);
  const [history, setHistory] = useState<EmailRecord[]>([]);
  const [search, setSearch] = useState("");
  const [statusFilter, setStatusFilter] = useState("");
  const [config, setConfig] = useState<SMTPConfig | null>(null);
  const [busy, setBusy] = useState(false);
  const [testing, setTesting] = useState(false);
  const [notice, setNotice] = useState("");
  const [error, setError] = useState("");

  async function loadHistory() {
    const params = new URLSearchParams();
    if (statusFilter) params.set("status_filter", statusFilter);
    if (search) params.set("search", search);
    if (user?.role === "super_admin" && user.company_id) params.set("company_id", user.company_id);
    try {
      const response = await fetch(`${API_BASE}/api/email${params.size ? `?${params}` : ""}`, { cache: "no-store", headers: authHeaders() });
      const result = await response.json();
      if (!response.ok) throw new Error(result.detail || "Could not load email history.");
      setHistory(result.items as EmailRecord[]);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Could not load email history.");
    }
  }

  useEffect(() => {
    void Promise.all([
      fetch(`${API_BASE}/api/email/config`, { cache: "no-store", headers: authHeaders() }).then(async (response) => {
        const result = await response.json();
        if (!response.ok) throw new Error(result.detail || "Could not load SMTP settings.");
        setConfig(result as SMTPConfig);
      }),
      fetch(`${API_BASE}/api/email${search ? `?search=${encodeURIComponent(search)}` : ""}`, { cache: "no-store", headers: authHeaders() }).then(async (response) => {
        const result = await response.json();
        if (response.ok) setHistory(result.items as EmailRecord[]);
      }),
    ]).catch((reason) => setError(reason instanceof Error ? reason.message : "Could not load email data."));
  }, []); // eslint-disable-line react-hooks/exhaustive-hooks

  useEffect(() => {
    const timer = window.setTimeout(() => void loadHistory(), 250);
    return () => window.clearTimeout(timer);
  }, [search, statusFilter]); // eslint-disable-line react-hooks/exhaustive-hooks

  async function testSmtp() {
    setTesting(true);
    setError("");
    try {
      const response = await fetch(`${API_BASE}/api/email/test`, { method: "POST", headers: authHeaders() });
      const result = await response.json();
      if (!response.ok) throw new Error(result.detail || "SMTP test failed.");
      setNotice("Gmail SMTP connection succeeded.");
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "SMTP test failed.");
    } finally {
      setTesting(false);
    }
  }

  async function sendEmail(event: FormEvent) {
    event.preventDefault();
    setBusy(true);
    setError("");
    setNotice("");
    const html = editorRef.current?.innerHTML || "";
    const body = new FormData();
    body.set("to", to);
    body.set("cc", cc);
    body.set("bcc", bcc);
    body.set("subject", subject);
    body.set("text", text);
    body.set("html", html);
    if (user?.role === "super_admin") body.set("company_id", user.company_id);
    attachments.forEach((file) => body.append("attachments", file));

    try {
      const response = await fetch(`${API_BASE}/api/email/send`, { method: "POST", headers: authHeaders(), body });
      const result = await response.json();
      if (!response.ok) throw new Error(result.detail || "Email could not be sent.");
      setNotice(`Email sent to ${result.recipients.join(", ")}.`);
      setTo(""); setCc(""); setBcc(""); setSubject(""); setText(""); setAttachments([]);
      if (editorRef.current) editorRef.current.innerHTML = "";
      await loadHistory();
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Email could not be sent.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <main className="email-page">
      <header className="email-topbar">
        <Link className="settings-back" href="/"><ArrowLeft size={16} /> Back to inbox</Link>
        <div className="email-title"><div className="email-title-icon"><Mail size={20} /></div><div><p className="eyebrow">GMAIL SMTP</p><h1>Email</h1></div></div>
        <Link className="secondary-button" href="/settings/integrations"><Settings size={15} /> SMTP settings</Link>
      </header>

      <div className="email-layout">
        <section className="email-composer-card">
          <div className="email-section-heading"><div><h2>Compose email</h2><p>Send HTML or plain-text email from your configured Gmail account.</p></div>
            <span className={`smtp-badge ${config?.configured ? "ready" : ""}`}><i />{config?.configured ? "SMTP ready" : "SMTP needs setup"}</span>
          </div>
          {error && <div className="email-alert error"><XCircle size={16} /><span>{error}</span></div>}
          {notice && <div className="email-alert success"><CheckCircle2 size={16} /><span>{notice}</span></div>}
          <form onSubmit={sendEmail}>
            <label><span>To</span><input type="text" value={to} onChange={(event) => setTo(event.target.value)} placeholder="customer@example.com, another@example.com" required /></label>
            <div className="email-address-row">
              <label><span>CC</span><input type="text" value={cc} onChange={(event) => setCc(event.target.value)} placeholder="cc@example.com" /></label>
              <label><span>BCC</span><input type="text" value={bcc} onChange={(event) => setBcc(event.target.value)} placeholder="bcc@example.com" /></label>
            </div>
            <label><span>Subject</span><input value={subject} onChange={(event) => setSubject(event.target.value)} placeholder="Email subject" required /></label>
            <label><span>Plain-text message</span><textarea value={text} onChange={(event) => setText(event.target.value)} placeholder="Plain-text fallback" rows={4} /></label>
            <label><span>HTML message</span></label>
            <div ref={editorRef} className="email-rich-editor" contentEditable suppressContentEditableWarning role="textbox" aria-label="HTML email editor" data-placeholder="Write a formatted email…" />
            <div className="email-composer-footer">
              <label className="attachment-button"><Paperclip size={16} /><span>Add attachments</span><input type="file" multiple onChange={(event) => setAttachments(Array.from(event.target.files ?? []))} /></label>
              <div className="email-actions">
                <button type="button" className="secondary-button" disabled={testing || !config?.configured} onClick={() => void testSmtp()}>{testing ? <LoaderCircle size={15} /> : <Settings size={15} />} Test connection</button>
                <button type="submit" className="primary-button" disabled={busy || !config?.configured}>{busy ? <LoaderCircle size={15} /> : <Send size={15} />} {busy ? "Sending…" : "Send email"}</button>
              </div>
            </div>
            {attachments.length > 0 && <div className="attachment-list">{attachments.map((file) => <span key={`${file.name}-${file.size}`}><Paperclip size={13} />{file.name}<small>{Math.ceil(file.size / 1024)} KB</small></span>)}</div>}
          </form>
        </section>

        <section className="email-history-card">
          <div className="email-section-heading"><div><h2>Sent history</h2><p>{history.length} email(s)</p></div></div>
          <div className="email-history-filters">
            <label className="email-search"><Search size={15} /><input value={search} onChange={(event) => setSearch(event.target.value)} placeholder="Search recipient or subject" /></label>
            <select value={statusFilter} onChange={(event) => setStatusFilter(event.target.value)}>
              <option value="">All statuses</option><option value="sent">Sent</option><option value="queued">Queued</option><option value="failed">Failed</option>
            </select>
          </div>
          <div className="email-history-list">
            {history.length === 0 ? <div className="email-empty"><Mail size={24} /><strong>No emails found</strong><span>Sent and failed delivery attempts will appear here.</span></div> : history.map((item) => (
              <article className="email-history-row" key={item.id}>
                <div className="email-history-icon"><Mail size={16} /></div>
                <div className="email-history-copy"><strong>{item.subject}</strong><span>{item.recipients.join(", ")}</span><small>{new Date(item.sent_at || item.created_at).toLocaleString()}</small></div>
                <span className={`email-status ${item.status}`}>{item.status}</span>
              </article>
            ))}
          </div>
        </section>
      </div>
    </main>
  );
}
