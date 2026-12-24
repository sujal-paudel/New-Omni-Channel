import type { ComposeData, MailMessage, Person } from "./api";
import { emptyCompose } from "./compose-window";
import { sanitizeHtml, textToHtml } from "./html";

export const formatAddress = (person: Person) => (person.name ? `"${person.name.replace(/["\\]/g, "")}" <${person.email}>` : person.email);
const fullDate = (value: number) => new Intl.DateTimeFormat(undefined, { dateStyle: "medium", timeStyle: "short" }).format(value);

/** Recipients and subject for answering a message; replying to your own message goes to the people you wrote to. */
export function replyData(message: MailMessage, ownAddress: string): ComposeData {
  const sentByMe = message.from.email.toLowerCase() === ownAddress.toLowerCase();
  const people = sentByMe ? message.to : message.reply_to.length ? message.reply_to : [message.from];
  return emptyCompose({
    to: people.map(formatAddress).join(", "),
    subject: /^re:/i.test(message.subject) ? message.subject : `Re: ${message.subject}`,
    reply_to_message_id: message.id,
  });
}

/** Everyone else on a message, for "reply all". */
export function otherRecipients(message: MailMessage, ownAddress: string, primary: string): string {
  const skip = new Set([ownAddress.toLowerCase(), ...primary.split(",").map((item) => (item.match(/<([^>]+)>/)?.[1] ?? item).trim().toLowerCase())]);
  return [...message.to, ...message.cc].filter((person) => !skip.has(person.email.toLowerCase())).map(formatAddress).join(", ");
}

export function forwardData(message: MailMessage): ComposeData {
  const header = [
    "---------- Forwarded message ---------",
    `From: ${formatAddress(message.from)}`,
    `Date: ${fullDate(message.date)}`,
    `Subject: ${message.subject}`,
    `To: ${message.to.map(formatAddress).join(", ")}`,
  ].join("\n");
  const body = message.html ? sanitizeHtml(message.html) : textToHtml(message.text);
  return emptyCompose({
    subject: /^fwd:/i.test(message.subject) ? message.subject : `Fwd: ${message.subject}`,
    html: `<div><br></div><div>${textToHtml(header)}</div><br>${body}`,
    existing_attachments: message.attachments.map((item) => ({ message_id: message.id, part_id: item.part_id, filename: item.filename, size: item.size })),
  });
}

/** A saved draft reopened for editing. */
export function draftData(draftId: string, message: MailMessage): ComposeData {
  return emptyCompose({
    to: message.to.map(formatAddress).join(", "),
    cc: message.cc.map(formatAddress).join(", "),
    bcc: message.bcc.map(formatAddress).join(", "),
    subject: message.subject,
    html: message.html ? sanitizeHtml(message.html) : textToHtml(message.text),
    draft_id: draftId,
    existing_attachments: message.attachments.map((item) => ({ message_id: message.id, part_id: item.part_id, filename: item.filename, size: item.size })),
  });
}
