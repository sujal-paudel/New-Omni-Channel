import { AtSign, Facebook, Inbox, Instagram, Mail, MessageCircle } from "lucide-react";
import type { Channel, FilterKey } from "./types";

export const filterItems: { key: FilterKey; label: string }[] = [
  { key: "all", label: "All inbox" },
  { key: "email", label: "Email" },
  { key: "instagram", label: "Instagram" },
  { key: "whatsapp", label: "WhatsApp" },
  { key: "facebook", label: "Facebook" },
];

export function ChannelIcon({ channel, size = 14 }: { channel: Channel; size?: number }) {
  if (channel === "instagram") return <Instagram size={size} />;
  if (channel === "facebook") return <Facebook size={size} />;
  if (channel === "whatsapp") return <MessageCircle size={size} />;
  return <AtSign size={size} />;
}

export function FilterIcon({ channel }: { channel: FilterKey }) {
  if (channel === "all") return <Inbox size={16} />;
  if (channel === "email") return <Mail size={16} />;
  if (channel === "instagram") return <Instagram size={16} />;
  if (channel === "whatsapp") return <MessageCircle size={16} />;
  return <Facebook size={16} />;
}
