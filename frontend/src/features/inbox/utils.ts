import type { Company, Conversation } from "./types";

export const API_BASE = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";
// Same id the backend gives the default company (backend/app/core/ids.py).
export const DEFAULT_COMPANY_ID = "af27656e-a4f9-5c0b-9088-18f3214dcfca";

export function authHeaders(): Record<string, string> {
  const token = window.localStorage.getItem("omni_auth_token") ?? "";
  return { Authorization: `Bearer ${token}` };
}

export function companyLogoUrl(company: Company) {
  return company.id === DEFAULT_COMPANY_ID
    ? "/bytecode-developers-mark.png"
    : company.logo_url;
}

export function dayLabel(value: string) {
  const parsed = new Date(value);
  const date = Number.isNaN(parsed.getTime()) ? new Date() : parsed;
  const today = new Date();
  const label = new Intl.DateTimeFormat("en", { month: "long", day: "numeric", year: date.getFullYear() === today.getFullYear() ? undefined : "numeric" }).format(date);
  return date.toDateString() === today.toDateString() ? `Today, ${label}` : label;
}

export function listTime(value: string) {
  if (!/^\d{4}-/.test(value)) return value;
  const date = new Date(value);
  return date.toDateString() === new Date().toDateString() ? formatTime(value) : date.toLocaleDateString("en", { month: "short", day: "numeric" });
}

export function formatTime(value: string) {
  if (/^\d{1,2}:\d{2}$/.test(value)) return value;
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return value;
  return date.toLocaleTimeString([], { hour: "numeric", minute: "2-digit" });
}

export function uniqueConversations(conversations: Conversation[]) {
  return Array.from(
    new Map(conversations.map((conversation) => [conversation.id, conversation])).values(),
  );
}
