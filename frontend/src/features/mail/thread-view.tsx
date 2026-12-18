"use client";

import { useState } from "react";
import { Download, Forward, ImageOff, MoreVertical, Paperclip, Reply, ReplyAll, Star } from "lucide-react";
import type { Attachment, ComposeData, MailMessage, Person } from "./api";
import { emptyCompose, formatSize } from "./compose-window";
import { frameDocument, hasRemoteImages, sanitizeHtml, textToHtml } from "./html";

export type ReplyKind = "reply" | "replyAll" | "forward";

const label = (person: Person) => person.name || person.email;
const address = (person: Person) => (person.name ? `"${person.name.replace(/["\\]/g, "")}" <${person.email}>` : person.email);
const fullDate = (value: number) => new Intl.DateTimeFormat(undefined, { dateStyle: "medium", timeStyle: "short" }).format(value);

/** Readable, script-free version of a message body, used when quoting it. */
function quotable(message: MailMessage) {
  return message.html ? sanitizeHtml(message.html) : textToHtml(message.text);
}

export function replyData(message: MailMessage, kind: ReplyKind, ownAddress: string): ComposeData {
  const own = ownAddress.toLowerCase();
  const prefixed = (prefix: string) => (message.subject.toLowerCase().startsWith(`${prefix.toLowerCase()}:`) ? message.subject : `${prefix}: ${message.subject}`);
  if (kind === "forward") {
    const header = [
      "---------- Forwarded message ---------",
      `From: ${address(message.from)}`,
      `Date: ${fullDate(message.date)}`,
      `Subject: ${message.subject}`,
      `To: ${message.to.map(address).join(", ")}`,
    ].join("\n");
    return emptyCompose({
      subject: prefixed("Fwd"),
      html: `<div><br></div><div>${textToHtml(header)}</div><br>${quotable(message)}`,
      existing_attachments: message.attachments.map((item) => ({ message_id: message.id, part_id: item.part_id, filename: item.filename, size: item.size })),
    });
  }
  // Replying to your own message goes to the people you wrote to.
  const sentByMe = message.from.email.toLowerCase() === own;
  const primary = sentByMe ? message.to : message.reply_to.length ? message.reply_to : [message.from];
  const used = new Set(primary.map((person) => person.email.toLowerCase()));
  const others = kind === "replyAll"
    ? [...(sentByMe ? [] : message.to), ...message.cc].filter((person) => {
        const email = person.email.toLowerCase();
        if (email === own || used.has(email)) return false;
        used.add(email);
        return true;
      })
    : [];
  return emptyCompose({
    to: primary.map(address).join(", "),
    cc: others.map(address).join(", "),
    subject: prefixed("Re"),
    reply_to_message_id: message.id,
    html: `<div><br></div><div>On ${textToHtml(fullDate(message.date))}, ${textToHtml(address(message.from))} wrote:</div><blockquote>${quotable(message)}</blockquote>`,
  });
}

type Props = {
  messages: MailMessage[];
  ownAddress: string;
  onReply: (message: MailMessage, kind: ReplyKind) => void;
  onStar: (message: MailMessage) => void;
  onDownload: (message: MailMessage, attachment: Attachment) => void;
  onEditDraft: (message: MailMessage) => void;
};

export function ThreadView({ messages, ownAddress, ...actions }: Props) {
  // Unread messages and the latest one start open, as in Gmail.
  const [open, setOpen] = useState(() => new Set(messages.filter((item, index) => item.labels.includes("UNREAD") || index === messages.length - 1).map((item) => item.id)));
  const last = [...messages].reverse().find((item) => !item.labels.includes("DRAFT"));

  return (
    <div className="gm-thread">
      {messages.map((message) => (
        <MessageCard key={message.id} message={message} expanded={open.has(message.id)} ownAddress={ownAddress} {...actions}
          onToggle={() => setOpen((current) => {
            const next = new Set(current);
            if (!next.delete(message.id)) next.add(message.id);
            return next;
          })} />
      ))}
      {last && (
        <div className="gm-reply-row">
          <button type="button" onClick={() => actions.onReply(last, "reply")}><Reply size={14} /> Reply</button>
          <button type="button" onClick={() => actions.onReply(last, "replyAll")}><ReplyAll size={14} /> Reply all</button>
          <button type="button" onClick={() => actions.onReply(last, "forward")}><Forward size={14} /> Forward</button>
        </div>
      )}
    </div>
  );
}

function MessageCard({ message, expanded, ownAddress, onToggle, onReply, onStar, onDownload, onEditDraft }: Omit<Props, "messages"> & { message: MailMessage; expanded: boolean; onToggle: () => void }) {
  const [showImages, setShowImages] = useState(false);
  const [height, setHeight] = useState(120);
  const draft = message.labels.includes("DRAFT");
  const starred = message.labels.includes("STARRED");
  const body = message.html || `<div>${textToHtml(message.text || message.snippet)}</div>`;
  const recipients = [...message.to, ...message.cc].map((person) => (person.email.toLowerCase() === ownAddress.toLowerCase() ? "me" : label(person))).join(", ");

  return (
    <article className={`gm-message ${expanded ? "open" : ""}`}>
      <header onClick={onToggle}>
        <span className="gm-avatar">{(label(message.from) || "?").slice(0, 1).toUpperCase()}</span>
        <div className="gm-message-who">
          <p><strong>{draft ? "Draft" : label(message.from)}</strong>{expanded && !draft && <small>&lt;{message.from.email}&gt;</small>}</p>
          <small>{expanded ? `to ${recipients || "(no recipients)"}` : message.snippet}</small>
        </div>
        <time>{fullDate(message.date)}</time>
        <div className="gm-message-actions" onClick={(event) => event.stopPropagation()}>
          <button type="button" className={`gm-icon gm-star ${starred ? "on" : ""}`} aria-label={starred ? "Remove star" : "Star conversation"} onClick={() => onStar(message)}><Star size={15} /></button>
          {draft
            ? <button type="button" className="gm-link" onClick={() => onEditDraft(message)}>Edit draft</button>
            : <>
                <button type="button" className="gm-icon" title="Reply" onClick={() => onReply(message, "reply")}><Reply size={15} /></button>
                <details className="gm-menu"><summary className="gm-icon" title="More"><MoreVertical size={15} /></summary>
                  <div onClick={(event) => event.currentTarget.parentElement?.removeAttribute("open")}>
                    <button type="button" onClick={() => onReply(message, "replyAll")}>Reply all</button>
                    <button type="button" onClick={() => onReply(message, "forward")}>Forward</button>
                  </div>
                </details>
              </>}
        </div>
      </header>
      {expanded && (
        <div className="gm-message-body">
          {!showImages && hasRemoteImages(message.html) && <div className="gm-images-hidden"><ImageOff size={13} /> Images are hidden to stop senders tracking opens. <button type="button" className="gm-link" onClick={() => setShowImages(true)}>Display images</button></div>}
          {/* No allow-scripts: nothing in the message can run. Same-origin is only used to measure its height. */}
          <iframe title={`Message from ${label(message.from)}`} sandbox="allow-same-origin allow-popups allow-popups-to-escape-sandbox" srcDoc={frameDocument(body, showImages)} style={{ height }}
            onLoad={(event) => {
              const content = event.currentTarget.contentDocument?.body;
              if (content) setHeight(content.scrollHeight + 16);
            }} />
          {message.attachments.length > 0 && (
            <div className="gm-attachments">
              {message.attachments.map((item) => (
                <button type="button" key={item.part_id} onClick={() => onDownload(message, item)} title={`Download ${item.filename}`}>
                  <Paperclip size={14} /><span><strong>{item.filename}</strong><small>{formatSize(item.size)}</small></span><Download size={14} />
                </button>
              ))}
            </div>
          )}
        </div>
      )}
    </article>
  );
}
