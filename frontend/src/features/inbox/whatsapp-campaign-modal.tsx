"use client";

import { FormEvent, useState } from "react";
import { LoaderCircle, MessageCircle, Send, X } from "lucide-react";
import type { Company, Conversation, WhatsAppTemplateResult } from "./types";
import { API_BASE, authHeaders } from "./utils";

type Props = {
  contacts: Conversation[];
  companies: Company[];
  onClose: () => void;
  /** Conversations updated by messages that WhatsApp accepted. */
  onSent: (conversations: Conversation[]) => void;
};

export function WhatsAppCampaignModal({ contacts, companies, onClose, onSent }: Props) {
  const [campaignRecipientIds, setCampaignRecipientIds] = useState<string[]>([]);
  const [campaignTemplateName, setCampaignTemplateName] = useState("");
  const [campaignLanguage, setCampaignLanguage] = useState("en_US");
  const [campaignParameters, setCampaignParameters] = useState("");
  const [campaignOptInConfirmed, setCampaignOptInConfirmed] = useState(false);
  const [campaignBusy, setCampaignBusy] = useState(false);
  const [campaignError, setCampaignError] = useState("");
  const [campaignResults, setCampaignResults] = useState<WhatsAppTemplateResult[] | null>(null);

  async function sendWhatsAppTemplates(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!campaignRecipientIds.length || !campaignTemplateName.trim() || !campaignOptInConfirmed) return;
    setCampaignBusy(true);
    setCampaignError("");
    try {
      const bodyParameters = campaignParameters
        .split(/\r?\n/)
        .map((parameter) => parameter.trim())
        .filter(Boolean);
      const response = await fetch(`${API_BASE}/api/whatsapp/templates/send`, {
        method: "POST",
        headers: { ...authHeaders(), "Content-Type": "application/json" },
        body: JSON.stringify({
          conversation_ids: campaignRecipientIds,
          template_name: campaignTemplateName.trim(),
          language_code: campaignLanguage.trim(),
          body_parameters: bodyParameters,
          confirmed_opt_in: campaignOptInConfirmed,
        }),
      });
      const result = await response.json();
      if (!response.ok) throw new Error(result.detail || "WhatsApp template send failed.");
      const results = result.results as WhatsAppTemplateResult[];
      setCampaignResults(results);
      onSent(results.flatMap((entry) => (entry.sent && entry.conversation ? [entry.conversation] : [])));
    } catch (reason) {
      setCampaignError(reason instanceof Error ? reason.message : "WhatsApp template send failed.");
    } finally {
      setCampaignBusy(false);
    }
  }

  function resetCampaignResults() {
    setCampaignResults(null);
    setCampaignError("");
  }

  return (
    <div className="modal-backdrop" onMouseDown={(event) => { if (event.target === event.currentTarget && !campaignBusy) onClose(); }}>
      <form className="new-modal campaign-modal" onSubmit={sendWhatsAppTemplates}>
        <div className="modal-heading">
          <div><span className="modal-icon"><MessageCircle size={17} /></span><h2>Send WhatsApp template</h2><p>Send an approved template to one or more existing WhatsApp contacts.</p></div>
          <button type="button" className="icon-button" onClick={() => onClose()} aria-label="Close" disabled={campaignBusy}><X size={18} /></button>
        </div>
        {campaignError && <div className="campaign-error" role="alert">{campaignError}</div>}
        <div className="campaign-field">
          <div className="campaign-section-heading"><strong>Recipients</strong><span>{campaignRecipientIds.length} selected / {contacts.length} eligible</span></div>
          {contacts.length ? (
            <>
              <div className="campaign-recipient-actions">
                <button type="button" className="text-button" onClick={() => { setCampaignRecipientIds(contacts.map((item) => item.id)); resetCampaignResults(); }}>Select all</button>
                <button type="button" className="text-button" onClick={() => { setCampaignRecipientIds([]); resetCampaignResults(); }}>Clear</button>
              </div>
              <div className="campaign-recipient-list">
                {contacts.map((contact) => (
                  <label className="campaign-recipient" key={contact.id}>
                    <input
                      type="checkbox"
                      checked={campaignRecipientIds.includes(contact.id)}
                      onChange={(event) => {
                        setCampaignRecipientIds((ids) => event.target.checked
                          ? [...ids, contact.id]
                          : ids.filter((id) => id !== contact.id));
                        resetCampaignResults();
                      }}
                    />
                    <span><strong>{contact.name}</strong><small>{companies.find((company) => company.id === contact.company_id)?.name ?? contact.email}</small></span>
                  </label>
                ))}
              </div>
            </>
          ) : <p className="campaign-empty">No provider-linked WhatsApp contacts are available yet. Connect WhatsApp and receive an inbound message first.</p>}
        </div>
        <label>Approved template name<input required value={campaignTemplateName} onChange={(event) => { setCampaignTemplateName(event.target.value); resetCampaignResults(); }} placeholder="e.g. appointment_reminder" pattern="[a-z0-9_]+" /></label>
        <label>Template language code<input required value={campaignLanguage} onChange={(event) => { setCampaignLanguage(event.target.value); resetCampaignResults(); }} placeholder="en_US" pattern="[a-z]{2,3}(_[A-Z]{2,4})?" /></label>
        <label>Body parameters, one per line (optional)<textarea className="campaign-parameters" value={campaignParameters} onChange={(event) => { setCampaignParameters(event.target.value); resetCampaignResults(); }} placeholder={"Hello {{name}}\nYour appointment is tomorrow"} rows={3} /></label>
        <p className="campaign-help">Use the same approved template configured in WhatsApp Manager. Body values are shared across recipients; <code>{"{{name}}"}</code> is replaced with each contact’s name. Header and button parameters are not supported here.</p>
        <label className="campaign-opt-in"><input type="checkbox" checked={campaignOptInConfirmed} onChange={(event) => { setCampaignOptInConfirmed(event.target.checked); resetCampaignResults(); }} /><span>I confirm every selected person explicitly opted in to receive WhatsApp messages from this business. I will follow WhatsApp’s template and messaging policies.</span></label>
        {campaignResults && (
          <div className="campaign-results" aria-live="polite">
            <strong>{campaignResults.filter((item) => item.sent).length} sent · {campaignResults.filter((item) => !item.sent).length} failed</strong>
            {campaignResults.map((item) => (
              <div className={`campaign-result ${item.sent ? "sent" : "failed"}`} key={item.conversation_id}>
                <span>{item.name}</span><small>{item.sent ? "Accepted by WhatsApp" : item.error || "Provider rejected the message"}</small>
              </div>
            ))}
          </div>
        )}
        <div className="modal-actions">
          <button type="button" className="secondary-button" onClick={() => onClose()} disabled={campaignBusy}>Close</button>
          <button type="submit" className="primary-button" disabled={campaignBusy || !campaignRecipientIds.length || !campaignTemplateName.trim() || !campaignOptInConfirmed || Boolean(campaignResults)}>
            {campaignBusy ? <LoaderCircle size={15} className="spinning" /> : <Send size={14} />}
            {campaignBusy ? "Sending…" : `Send to ${campaignRecipientIds.length}`}
          </button>
        </div>
      </form>
    </div>
  );
}
