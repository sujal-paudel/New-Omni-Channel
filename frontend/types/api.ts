export type Channel = "instagram" | "messenger" | "livechat";
export type ConversationStatus = "open" | "pending" | "closed";
export type MessageDirection = "inbound" | "outbound";
export type MessageType = "text" | "image" | "video" | "file";

export interface User {
  id: string;
  email: string;
  full_name: string;
  role: string;
  is_active: boolean;
}

export interface Customer {
  id: string;
  name: string;
  email: string | null;
  phone: string | null;
  external_ids: Record<string, string>;
  deleted: boolean;
}

export interface Conversation {
  id: string;
  customer_id: string;
  channel: Channel;
  status: ConversationStatus;
  assigned_to: string | null;
  last_message_at: string | null;
  unread_count: number;
}

export interface Message {
  id: string;
  conversation_id: string;
  channel: Channel;
  direction: MessageDirection;
  type: MessageType;
  content: string | null;
  attachment_url: string | null;
  read: boolean;
  deleted: boolean;
  created_at: string;
  delivery_status: "pending" | "sent" | "failed";
}

export interface Attachment {
  id: string;
  file_url: string;
  file_name: string;
  mime_type: string;
}

export interface Tag {
  id: string;
  name: string;
  color: string;
}

export interface LiveChatSession {
  customer: Customer;
  conversation: Conversation;
  visitor_token: string;
}

export interface RealtimeEvent {
  event: string;
  conversation_id?: string;
  message?: Message;
  message_id?: string;
  is_typing?: boolean;
  user_id?: string;
  sender?: string;
}

export function isMessage(value: unknown): value is Message {
  if (typeof value !== "object" || value === null) return false;
  const message = value as Record<string, unknown>;
  return (
    typeof message.id === "string" &&
    typeof message.conversation_id === "string" &&
    (message.channel === "instagram" ||
      message.channel === "messenger" ||
      message.channel === "livechat") &&
    (message.direction === "inbound" || message.direction === "outbound") &&
    (message.type === "text" ||
      message.type === "image" ||
      message.type === "video" ||
      message.type === "file") &&
    typeof message.created_at === "string" &&
    (message.content === null || typeof message.content === "string") &&
    (message.attachment_url === null ||
      typeof message.attachment_url === "string") &&
    typeof message.read === "boolean" &&
    typeof message.deleted === "boolean"
  );
}

export function isRealtimeEvent(value: unknown): value is RealtimeEvent {
  if (typeof value !== "object" || value === null) return false;
  const event = value as Record<string, unknown>;
  return (
    typeof event.event === "string" &&
    (event.message === undefined || isMessage(event.message)) &&
    (event.conversation_id === undefined ||
      typeof event.conversation_id === "string") &&
    (event.is_typing === undefined || typeof event.is_typing === "boolean") &&
    (event.user_id === undefined || typeof event.user_id === "string") &&
    (event.sender === undefined || typeof event.sender === "string")
  );
}
