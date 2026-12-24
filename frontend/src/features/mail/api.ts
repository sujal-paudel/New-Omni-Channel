const API_BASE = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

export type Person = { name: string; email: string };
export type Attachment = { part_id: string; filename: string; mime_type: string; size: number };
export type MailLabel = { id: string; name: string; type: string; unread: number; total: number };
export type ThreadSummary = { id: string; subject: string; participants: string[]; to: string[]; snippet: string; date: number; count: number; labels: string[] };
export type MailMessage = {
  id: string; thread_id: string; from: Person; to: Person[]; cc: Person[]; bcc: Person[]; reply_to: Person[];
  subject: string; date: number; snippet: string; labels: string[]; html: string; text: string; attachments: Attachment[];
};
export type NewAttachment = { filename: string; content_type: string; data: string; size: number };
export type ExistingAttachment = { message_id: string; part_id: string; filename: string; size: number };
export type ComposeData = {
  to: string; cc: string; bcc: string; subject: string; html: string;
  draft_id: string | null; reply_to_message_id: string | null;
  attachments: NewAttachment[]; existing_attachments: ExistingAttachment[];
};
export type AutoReply = { allowed: boolean; enabled: boolean; threads: Record<string, boolean> };
export type Draft = { draft_id: string; message: MailMessage };

export class MailError extends Error {
  constructor(message: string, readonly status: number) {
    super(message);
  }
}

async function request(companyId: string, path: string, init?: RequestInit): Promise<Response> {
  const token = window.localStorage.getItem("omni_auth_token") ?? "";
  let response: Response;
  try {
    response = await fetch(`${API_BASE}/api/mail/${encodeURIComponent(companyId)}${path}`, {
      ...init,
      cache: "no-store",
      headers: { Authorization: `Bearer ${token}`, ...(init?.body ? { "Content-Type": "application/json" } : {}) },
    });
  } catch {
    throw new MailError("Could not reach the mail service.", 0);
  }
  if (!response.ok) {
    const detail = (await response.json().catch(() => null))?.detail;
    throw new MailError(typeof detail === "string" ? detail : "The mail request failed.", response.status);
  }
  return response;
}

export function mailApi(companyId: string) {
  const json = async <T>(path: string, init?: RequestInit) => (await request(companyId, path, init)).json() as Promise<T>;
  const send = async (path: string, method: string, body?: unknown) => {
    await request(companyId, path, { method, body: body === undefined ? undefined : JSON.stringify(body) });
  };
  const id = encodeURIComponent;
  return {
    profile: () => json<{ email: string }>("/profile"),
    labels: () => json<MailLabel[]>("/labels"),
    createLabel: (name: string) => send("/labels", "POST", { name }),
    renameLabel: (labelId: string, name: string) => send(`/labels/${id(labelId)}`, "PATCH", { name }),
    deleteLabel: (labelId: string) => send(`/labels/${id(labelId)}`, "DELETE"),
    threads: (label: string, q: string, pageToken: string) =>
      json<{ threads: ThreadSummary[]; next_page_token: string }>(`/threads?${new URLSearchParams({ label, q, page_token: pageToken })}`),
    thread: (threadId: string) => json<{ id: string; messages: MailMessage[] }>(`/threads/${id(threadId)}`),
    modify: (threadIds: string[], add: string[], remove: string[]) =>
      send("/threads/modify", "POST", { thread_ids: threadIds, add_labels: add, remove_labels: remove }),
    trash: (threadIds: string[]) => send("/threads/trash", "POST", { thread_ids: threadIds }),
    untrash: (threadIds: string[]) => send("/threads/untrash", "POST", { thread_ids: threadIds }),
    attachment: async (messageId: string, partId: string) => (await request(companyId, `/messages/${id(messageId)}/attachments/${id(partId)}`)).blob(),
    send: (data: ComposeData) => send("/send", "POST", data),
    saveDraft: (data: ComposeData) => json<Draft>("/drafts", { method: "POST", body: JSON.stringify(data) }),
    draftForMessage: (messageId: string) => json<Draft>(`/drafts/by-message/${id(messageId)}`),
    aiReply: (threadId: string) => json<{ text: string }>(`/threads/${id(threadId)}/ai-reply`, { method: "POST" }),
    autoReply: () => json<AutoReply>("/auto-reply"),
    setAutoReply: (enabled: boolean, threadId?: string) =>
      json<AutoReply>("/auto-reply", { method: "PUT", body: JSON.stringify({ enabled, thread_id: threadId ?? null }) }),
    runAutoReply: () => json<{ sent: number }>("/auto-reply/run", { method: "POST" }),
    deleteDraft: (draftId: string) => send(`/drafts/${id(draftId)}`, "DELETE"),
  };
}

export type MailApi = ReturnType<typeof mailApi>;
