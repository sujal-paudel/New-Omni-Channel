export type Channel = "instagram" | "email" | "whatsapp" | "facebook";
export type Message = {
  id: string;
  conversation_id: string;
  text: string;
  author: "customer" | "agent";
  created_at: string;
};
export type Conversation = {
  id: string;
  company_id: string;
  name: string;
  email: string;
  channel: Channel;
  avatar: string;
  preview: string;
  last_message_at: string;
  unread: number;
  status: string;
  source?: "demo" | "manual" | "provider";
  company?: string;
  messages: Message[];
};
export type WhatsAppTemplateResult = {
  conversation_id: string;
  name: string;
  sent: boolean;
  error?: string;
  conversation?: Conversation;
};
export type FilterKey = "all" | Channel;
export type ApiState = "connecting" | "connected" | "demo" | "offline";
export type Company = {
  id: string;
  name: string;
  website: string;
  logo_url: string;
};
export type WorkspaceSettings = {
  shared_inbox_enabled: boolean;
  active_company_id: string;
  ai_auto_reply_enabled: boolean;
  ai_auto_reply_chats: Record<string, boolean>;
  shared_inbox_allowed: boolean;
  ai_auto_reply_allowed: boolean;
};
