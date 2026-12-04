import type {
  Attachment,
  Conversation,
  Customer,
  Message,
  MessageType,
  LiveChatSession,
  Tag,
  User,
} from "@/types/api";

const API_BASE =
  process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000/api/v1";

export class ApiError extends Error {
  constructor(
    message: string,
    public readonly status: number,
  ) {
    super(message);
    this.name = "ApiError";
  }
}

async function request<T>(
  path: string,
  init: RequestInit = {},
): Promise<T> {
  const headers = new Headers(init.headers);
  if (init.body && !(init.body instanceof FormData)) {
    headers.set("Content-Type", "application/json");
  }

  const response = await fetch(`${API_BASE}${path}`, {
    ...init,
    headers,
    credentials: "include",
  });
  if (!response.ok) {
    let message = `Request failed (${response.status})`;
    try {
      const body: unknown = await response.json();
      if (
        typeof body === "object" &&
        body !== null &&
        "detail" in body &&
        typeof body.detail === "string"
      ) {
        message = body.detail;
      }
    } catch {
      // The response body may not be JSON.
    }
    throw new ApiError(message, response.status);
  }
  if (response.status === 204) {
    return undefined as T;
  }
  return (await response.json()) as T;
}

export const api = {
  currentUser: () => request<User>("/auth/me"),
  login: (email: string, password: string) =>
    request<User>("/auth/login", {
      method: "POST",
      body: JSON.stringify({ email, password }),
    }),
  logout: () => request<void>("/auth/logout", { method: "POST" }),
  conversations: () => request<Conversation[]>("/conversations?limit=500"),
  customers: (query?: string) => {
    const params = new URLSearchParams({ limit: "500" });
    if (query) params.set("search", query);
    return request<Customer[]>(`/customers?${params.toString()}`);
  },
  messages: (conversationId: string) =>
    request<Message[]>(
      `/conversations/${encodeURIComponent(conversationId)}/messages?limit=500`,
    ),
  markRead: (conversationId: string) =>
    request<Message[]>(
      `/conversations/${encodeURIComponent(conversationId)}/read`,
      { method: "POST" },
    ),
  sendMessage: (
    conversationId: string,
    body: { content?: string; type?: MessageType; attachment_url?: string },
  ) =>
    request<Message>(
      `/conversations/${encodeURIComponent(conversationId)}/messages`,
      { method: "POST", body: JSON.stringify(body) },
    ),
  upload: (file: File) => {
    const form = new FormData();
    form.set("file", file);
    return request<Attachment>("/attachments", { method: "POST", body: form });
  },
  searchMessages: (query: string) =>
    request<Message[]>(`/messages/search?query=${encodeURIComponent(query)}`),
  createLiveChatSession: (visitor: {
    name: string;
    email: string;
    phone?: string;
  }) =>
    request<LiveChatSession>("/livechat/sessions", {
      method: "POST",
      body: JSON.stringify(visitor),
    }),
  tags: () => request<Tag[]>("/tags"),
  customerTags: (customerId: string) =>
    request<Tag[]>(`/customers/${encodeURIComponent(customerId)}/tags`),
  assignTag: (customerId: string, tagId: string) =>
    request<void>(
      `/customers/${encodeURIComponent(customerId)}/tags/${encodeURIComponent(tagId)}`,
      { method: "PUT" },
    ),
  removeTag: (customerId: string, tagId: string) =>
    request<void>(
      `/customers/${encodeURIComponent(customerId)}/tags/${encodeURIComponent(tagId)}`,
      { method: "DELETE" },
    ),
};

export function websocketUrl(): string {
  return `${API_BASE.replace(/^http/, "ws")}/ws`;
}

export function liveChatWebsocketUrl(
  conversationId: string,
  token: string,
): string {
  return `${API_BASE.replace(/^http/, "ws")}/livechat/ws/${encodeURIComponent(conversationId)}?token=${encodeURIComponent(token)}`;
}