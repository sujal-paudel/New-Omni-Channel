"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { Bold, Italic, Link2, List, ListOrdered, Maximize2, Minimize2, Minus, Paperclip, RemoveFormatting, Trash2, Underline, X } from "lucide-react";
import type { ComposeData, ExistingAttachment, MailApi, NewAttachment } from "./api";

const MAX_BYTES = 25 * 1024 * 1024;

export function emptyCompose(overrides: Partial<ComposeData> = {}): ComposeData {
  return { to: "", cc: "", bcc: "", subject: "", html: "", draft_id: null, reply_to_message_id: null, attachments: [], existing_attachments: [], ...overrides };
}

export function formatSize(bytes: number) {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${Math.round(bytes / 1024)} KB`;
  return `${(bytes / 1024 / 1024).toFixed(1)} MB`;
}

function readFile(file: File): Promise<NewAttachment> {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve({ filename: file.name, content_type: file.type || "application/octet-stream", size: file.size, data: String(reader.result).split(",", 2)[1] ?? "" });
    reader.onerror = () => reject(reader.error);
    reader.readAsDataURL(file);
  });
}

type Props = {
  api: MailApi;
  initial: ComposeData;
  onClose: () => void;
  onSend: (data: ComposeData) => void;
  onDraftsChanged: () => void;
  /** Set when the window is reopened after "Undo send". */
  restored?: boolean;
};

export function ComposeWindow({ api, initial, onClose, onSend, onDraftsChanged, restored = false }: Props) {
  const [to, setTo] = useState(initial.to);
  const [cc, setCc] = useState(initial.cc);
  const [bcc, setBcc] = useState(initial.bcc);
  const [subject, setSubject] = useState(initial.subject);
  const [showCc, setShowCc] = useState(Boolean(initial.cc));
  const [showBcc, setShowBcc] = useState(Boolean(initial.bcc));
  const [files, setFiles] = useState<NewAttachment[]>(initial.attachments);
  const [existing, setExisting] = useState<ExistingAttachment[]>(initial.existing_attachments);
  const [minimized, setMinimized] = useState(false);
  const [maximized, setMaximized] = useState(false);
  const [status, setStatus] = useState("");
  const [edits, setEdits] = useState(0);
  const editor = useRef<HTMLDivElement>(null);
  const draftId = useRef(initial.draft_id);
  const current = useRef<ComposeData>(initial);
  const saving = useRef<Promise<void>>(Promise.resolve());
  const dirty = useRef(restored);
  const finished = useRef(false);

  useEffect(() => {
    if (editor.current) editor.current.innerHTML = initial.html;
  }, [initial]);

  const touch = useCallback(() => {
    dirty.current = true;
    // Kept here too: the editor is already gone when the window saves itself on unmount.
    if (editor.current) current.current = { ...current.current, html: editor.current.innerHTML };
    setEdits((count) => count + 1);
  }, []);

  useEffect(() => {
    current.current = { ...current.current, to, cc, bcc, subject, attachments: files, existing_attachments: existing };
  }, [to, cc, bcc, subject, files, existing]);

  const snapshot = useCallback((): ComposeData => ({
    ...current.current,
    html: editor.current?.innerHTML ?? current.current.html,
    draft_id: draftId.current,
  }), []);

  // Saves are chained so that an older one can never overwrite a newer one.
  const save = useCallback(() => {
    saving.current = saving.current.then(async () => {
      if (!dirty.current || finished.current) return;
      dirty.current = false;
      const data = snapshot();
      setStatus("Saving…");
      try {
        const draft = await api.saveDraft(data);
        draftId.current = draft.draft_id;
        // Gmail now holds the files, so later saves refer to them instead of uploading again.
        const stored = draft.message.attachments.map((item) => ({ message_id: draft.message.id, part_id: item.part_id, filename: item.filename, size: item.size }));
        const added = current.current.attachments.filter((item) => !data.attachments.includes(item));
        current.current = { ...current.current, attachments: added, existing_attachments: stored };
        setFiles(added);
        setExisting(stored);
        setStatus("Draft saved");
        onDraftsChanged();
      } catch (reason) {
        dirty.current = true;
        setStatus(reason instanceof Error ? reason.message : "Draft not saved");
      }
    });
    return saving.current;
  }, [api, onDraftsChanged, snapshot]);

  useEffect(() => {
    if (!edits) return;
    const timer = window.setTimeout(() => void save(), 2000);
    return () => window.clearTimeout(timer);
  }, [edits, save]);

  // Keep what was typed when the window goes away without being sent or discarded.
  const latestSave = useRef(save);
  useEffect(() => {
    latestSave.current = save;
  }, [save]);
  useEffect(() => () => void latestSave.current(), []);

  async function addFiles(list: FileList | null) {
    if (!list?.length) return;
    const added = Array.from(list);
    const total = [...files, ...existing].reduce((sum, item) => sum + item.size, 0) + added.reduce((sum, item) => sum + item.size, 0);
    if (total > MAX_BYTES) {
      setStatus("Attachments are limited to 25 MB in total.");
      return;
    }
    try {
      const read = await Promise.all(added.map(readFile));
      setFiles((items) => [...items, ...read]);
      touch();
    } catch {
      setStatus("That file could not be read.");
    }
  }

  async function submit() {
    if (![to, cc, bcc].some((value) => value.trim())) {
      setStatus("Add at least one recipient.");
      return;
    }
    if (!subject.trim() && !window.confirm("Send this message without a subject?")) return;
    await save();
    const data = snapshot();
    finished.current = true;
    onSend(data);
  }

  async function close() {
    await save();
    // If the draft could not be saved, closing would lose the message.
    if (dirty.current && !window.confirm("This draft could not be saved. Close and discard it?")) return;
    finished.current = true;
    onClose();
  }

  async function discard() {
    finished.current = true;
    await saving.current;
    if (draftId.current) {
      try {
        await api.deleteDraft(draftId.current);
        onDraftsChanged();
      } catch (reason) {
        finished.current = false;
        setStatus(reason instanceof Error ? reason.message : "Could not discard the draft.");
        return;
      }
    }
    onClose();
  }

  function format(command: string, value?: string) {
    editor.current?.focus();
    document.execCommand(command, false, value);
    touch();
  }

  function addLink() {
    const url = window.prompt("Link address", "https://");
    if (url && /^(https?:|mailto:)/i.test(url)) format("createLink", url);
  }

  return (
    <div className={`gm-compose ${minimized ? "minimized" : ""} ${maximized ? "maximized" : ""}`} role="dialog" aria-label={subject || "New message"}
      onKeyDown={(event) => {
        if (event.key === "Enter" && (event.ctrlKey || event.metaKey)) { event.preventDefault(); void submit(); }
        if (event.key === "Escape") { event.stopPropagation(); void close(); }
      }}>
      <header onClick={() => setMinimized((value) => !value)}>
        <strong>{subject || "New message"}</strong>
        <button type="button" aria-label={minimized ? "Expand" : "Minimise"} onClick={(event) => { event.stopPropagation(); setMinimized((value) => !value); }}><Minus size={14} /></button>
        <button type="button" aria-label={maximized ? "Exit full screen" : "Full screen"} onClick={(event) => { event.stopPropagation(); setMaximized((value) => !value); setMinimized(false); }}>{maximized ? <Minimize2 size={13} /> : <Maximize2 size={13} />}</button>
        <button type="button" aria-label="Save and close" onClick={(event) => { event.stopPropagation(); void close(); }}><X size={15} /></button>
      </header>
      <div className="gm-compose-body" hidden={minimized}>
        <div className="gm-compose-field">
          <span>To</span>
          <input autoFocus={!initial.to} value={to} onChange={(event) => { setTo(event.target.value); touch(); }} aria-label="To" />
          {!showCc && <button type="button" onClick={() => setShowCc(true)}>Cc</button>}
          {!showBcc && <button type="button" onClick={() => setShowBcc(true)}>Bcc</button>}
        </div>
        {showCc && <div className="gm-compose-field"><span>Cc</span><input value={cc} onChange={(event) => { setCc(event.target.value); touch(); }} aria-label="Cc" /></div>}
        {showBcc && <div className="gm-compose-field"><span>Bcc</span><input value={bcc} onChange={(event) => { setBcc(event.target.value); touch(); }} aria-label="Bcc" /></div>}
        <div className="gm-compose-field"><input value={subject} placeholder="Subject" onChange={(event) => { setSubject(event.target.value); touch(); }} aria-label="Subject" /></div>
        <div className="gm-editor" ref={editor} contentEditable suppressContentEditableWarning role="textbox" aria-multiline="true" aria-label="Message body" onInput={touch} />
        {(files.length > 0 || existing.length > 0) && (
          <ul className="gm-compose-files">
            {existing.map((item) => <li key={`${item.message_id}:${item.part_id}`}><span>{item.filename} ({formatSize(item.size)})</span><button type="button" aria-label={`Remove ${item.filename}`} onClick={() => { setExisting((items) => items.filter((entry) => entry !== item)); touch(); }}><X size={12} /></button></li>)}
            {files.map((item, index) => <li key={`${item.filename}-${index}`}><span>{item.filename} ({formatSize(item.size)})</span><button type="button" aria-label={`Remove ${item.filename}`} onClick={() => { setFiles((items) => items.filter((entry) => entry !== item)); touch(); }}><X size={12} /></button></li>)}
          </ul>
        )}
        <footer>
          <button type="button" className="gm-send" onClick={() => void submit()}>Send</button>
          <div className="gm-format" onMouseDown={(event) => event.preventDefault()}>
            <button type="button" title="Bold" onClick={() => format("bold")}><Bold size={14} /></button>
            <button type="button" title="Italic" onClick={() => format("italic")}><Italic size={14} /></button>
            <button type="button" title="Underline" onClick={() => format("underline")}><Underline size={14} /></button>
            <button type="button" title="Numbered list" onClick={() => format("insertOrderedList")}><ListOrdered size={14} /></button>
            <button type="button" title="Bulleted list" onClick={() => format("insertUnorderedList")}><List size={14} /></button>
            <button type="button" title="Insert link" onClick={addLink}><Link2 size={14} /></button>
            <button type="button" title="Remove formatting" onClick={() => format("removeFormat")}><RemoveFormatting size={14} /></button>
          </div>
          <label className="gm-attach" title="Attach files"><Paperclip size={15} /><input type="file" multiple onChange={(event) => { void addFiles(event.target.files); event.target.value = ""; }} /></label>
          <span className="gm-compose-status" role="status">{status}</span>
          <button type="button" className="gm-icon" title="Discard draft" onClick={() => void discard()}><Trash2 size={15} /></button>
        </footer>
      </div>
    </div>
  );
}
