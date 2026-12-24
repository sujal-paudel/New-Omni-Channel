# Omni Channel Desk

A shared customer-support inbox built with Next.js, FastAPI, and RushDB. Bytecode Developers and Brandcode Digital are onboarded by default; their conversations appear together in one inbox and can be filtered by company. Each company's Gmail and Meta channel credentials are stored separately. Gmail uses OAuth and periodic inbox sync; Facebook Messenger, Instagram messaging, and WhatsApp Cloud API use Meta OAuth and signed webhooks.

## Run the web app

```powershell
npm.cmd install
npm.cmd run dev
```

Open [http://localhost:3000](http://localhost:3000). Without the API, the interface stays usable with local demo data.

## Run the Python API

Use Python 3.10 or later:

```powershell
py -3 -m venv backend\.venv
.\backend\.venv\Scripts\python.exe -m pip install -r backend\requirements.txt
.\backend\.venv\Scripts\python.exe -m uvicorn app.main:app --app-dir backend --reload --host 127.0.0.1 --port 8000
```

The API starts with sample conversations in memory. Configure RushDB in `backend\.env` to persist them:

- RushDB Cloud: set `RUSHDB_API_KEY`.
- Self-hosted RushDB: set `RUSHDB_ENGINE_URL` and `RUSHDB_ENGINE_TOKEN`. The default local engine token is `local-token`.

## Manage companies

Open [Companies](http://localhost:3000/settings/companies) to onboard another company with its name, website, and logo URL, or use [Channels & integrations](http://localhost:3000/settings/integrations) to connect channels for a selected company. New companies automatically appear as logo buttons in the customer support inbox rail with their message count. The inbox shows all companies by default; select a company logo to filter conversations. The registry is stored in the git-ignored `backend\.data\companies.json` file.

## Merchant features

**Shared customer support workspace** and **AI auto-reply** are switched per merchant in two steps, and both are off by default:

1. The super administrator allows the feature for a merchant under **Features** in the super admin panel.
2. That merchant's administrator turns it on or off in **Workspace settings** (`/settings/companies`). Operators can see the switches but cannot change them.

Withdrawing permission also turns the feature off, so allowing it again does not resume it. The switches are stored in `backend\.data\features.json`.

Inbox sharing is mutual: the inbox and dashboard pool only the merchants that have sharing turned on, and their users can read and reply to each other's conversations. WhatsApp template campaigns stay limited to the sender's own company. All conversation and dashboard endpoints require a signed-in user.

## Connect real messaging channels

Copy `backend\.env.example` to `backend\.env`. Do not commit this file or share its secrets.

### Secure token storage

OAuth access and refresh tokens are encrypted in `backend\.data\provider_tokens.enc`. If `TOKEN_ENCRYPTION_KEY` is not set, the API generates and reuses a local key in the git-ignored `backend\.data` directory. Back up this directory securely: deleting or losing the key makes stored provider tokens unreadable. You can instead provide a stable Fernet key through `TOKEN_ENCRYPTION_KEY` in `backend\.env`.

### Gmail / Google Workspace

1. In Google Cloud Console, enable the Gmail API and configure the OAuth consent screen.
2. Create an OAuth client with application type **Web application**.
3. Add this exact redirect URI to the OAuth client: `http://localhost:8000/api/integrations/gmail/callback`.
4. Put the client ID and secret in `GOOGLE_CLIENT_ID` and `GOOGLE_CLIENT_SECRET`.
5. Start/restart the API, open [Channels & integrations](http://localhost:3000/settings/integrations), select the company that owns the mailbox, and choose **Connect Gmail**.

The app requests Gmail read and send scopes. New inbound messages sync for all connected companies when the inbox is open (30-second polling), or for the selected company when **Sync now** is used in channel settings.

### Facebook Messenger, Instagram, and WhatsApp

1. In Meta for Developers, create/configure an app with Facebook Login, Messenger, Instagram Messaging, and WhatsApp products as needed.
2. Add this exact Facebook Login redirect URI: `http://localhost:8000/api/integrations/meta/callback`.
3. Set `META_APP_ID` and `META_APP_SECRET` in `backend\.env`. The OAuth request asks for business management, Page messaging, Instagram messaging, and WhatsApp Business permissions; Meta App Review may be required for production use.
4. Open [channel settings](http://localhost:3000/settings/integrations), select the company, choose **Connect WhatsApp Business**, and authorize that company's Meta business account. Then choose **Add mobile number** and select a registered WhatsApp Business phone number from the account. To use a new number, register it in WhatsApp Manager first, then reauthorize Meta so the app refreshes the available numbers. The app discovers accessible WABAs and registered phone numbers; no WABA or phone number ID needs to be copied into `.env`.
5. Generate a random `META_WEBHOOK_VERIFY_TOKEN`, put it in `backend\.env`, and set the same value in the Meta webhook configuration.
6. Expose the backend through a public HTTPS URL with a valid certificate. Set `META_WEBHOOK_PUBLIC_URL` to `https://YOUR_HOST/api/webhooks/meta`, then configure that callback in the Meta Developer dashboard. Subscribe Page webhooks to `messages` and `messaging_postbacks`, and subscribe the WhatsApp Business Account to the app.
7. Restart the API after changing `.env`. The OAuth callback discovers accessible Pages and linked Instagram accounts; selecting a WhatsApp number subscribes its WABA to the app's webhook events.

The Meta webhook endpoint checks `X-Hub-Signature-256` against the app secret. Localhost is not publicly reachable by Meta; use a trusted HTTPS tunnel for development. Meta messaging rules and conversation windows still apply.

Connected channels send replies through their provider APIs. The app only adds a message to the thread after the provider accepts it. Disconnecting an integration removes its encrypted local token.

For WhatsApp, free-form replies are accepted only within 24 hours of the customer's latest inbound message. Outside that window, use the inbox's **WhatsApp** action to send an approved WhatsApp Manager template to one or more existing WhatsApp conversations. Template sends are limited to 100 recipients per request and require confirmation that each recipient opted in. Template names and language codes must match Meta; optional body parameters are shared across recipients, and `{{name}}` is replaced with each contact's name. Header and button parameters are not supported by this UI. Demo conversations and manually created contacts are not eligible recipients.

The API health endpoint (`/health`) reports whether RushDB or demo memory is in use. Install RushDB using the official instructions at [docs.rushdb.com](https://docs.rushdb.com/).

## Facebook and Instagram chats

The Facebook and Instagram tabs of the inbox show each conversation as a chat where you can read, reply, and delete single messages or whole chats. **Load older messages** imports the 25 most recent conversations per Page and account, with up to 20 messages each, from Meta. Attachments show as a placeholder.

Deleting hides content in this app only: Meta does not let a business unsend it, so the customer keeps their copy. A deleted chat returns when the customer writes again. Deletions are recorded in `backend\.data\hidden.json`.

## Mail

In the inbox, the **Email** tab of the company that has a mailbox shows that mailbox as chats. Other companies' Email tabs keep listing their support conversations. It reads the mailbox in `SMTP_USERNAME` / `SMTP_PASSWORD` in `backend\.env` over IMAP and SMTP, so it needs a Gmail or Google Workspace **app password** and no Google Cloud project. `MAIL_COMPANY_ID` names the one company whose users may read and send from that mailbox; if it is empty, nobody can. All Mail, Drafts, Sent, Spam and Trash must be set to "Show in IMAP" (the default). Gmail stays the source of truth; no mail is stored by the app.

- **Chats:** every email thread is a conversation. Messages appear as bubbles with earlier quoted mail hidden, image attachments are previewed, and other files download from the bubble.
- **Sending:** the composer sends a reply into the thread. It has attachments (also by drag and drop), formatting, Cc/Bcc, **AI reply** (drafts text for you to edit) and **Undo** for five seconds after sending. **New** opens a full compose window, and drafts autosave.
- **Organising:** folders (Chats, Starred, Sent, Drafts, Spam, Trash and your labels), star, archive, mark unread, report spam, labels, restore from Trash, forward, reply all, search and paging. **Delete chat** moves the thread to Gmail's Trash.
- **Not included:** snooze, scheduled send, confidential mode, filters, signatures and deleting for good.

A mailbox is open only to that company's users. The shared customer support workspace does not share mail.

### Mail AI auto-reply

A manager can switch AI auto-reply on for all email chats or for one chat, once the super administrator has allowed it for the company. A background loop on the API server (every `MAIL_WORKER_INTERVAL` seconds, default 60; `0` turns it off) answers new customer mail, so no browser tab needs to be open. It is deliberately cautious:

- Only mail that arrived after the switch was turned on, and within the last 24 hours, is answered, and each message is answered once.
- Mail from `noreply`-style senders, lists and other machines (`Auto-Submitted`, `Precedence`, `List-Unsubscribe` headers), spam and your own messages is never answered.
- Each reply ends with a notice that an AI wrote it (change it with `MAIL_AUTO_REPLY_FOOTER`, or set it empty to remove it) and carries an `Auto-Submitted: auto-replied` header so other auto-responders stay quiet.
- At most 5 replies are sent per check and `MAIL_AUTO_REPLY_DAILY_LIMIT` (default 50) per company per day.
- A company with a mailbox is answered from the mailbox only; the OAuth Gmail sync does not auto-reply for it, so a customer never gets two answers.

Settings are kept in `backend\.data\mail_auto_reply.json`.

## AI replies

The inbox composer includes an **AI reply** action powered by [OmniRoute](http://localhost:20128) with the `auto` model. It generates a draft from the latest 20 messages but does not send it automatically; review or edit the draft before choosing **Send**. Configure `OMNIROUTE_BASE_URL` (default `http://localhost:20128/v1`), `OMNIROUTE_MODEL` (default `auto`), optionally `OMNIROUTE_API_KEY`, and the `AI_*` limits listed in `backend\.env.example`. The old `OMNI_ROUTER_*` names still work. Keep OmniRoute running and its providers connected; provider keys live in OmniRoute, never in this app. Failed or timed-out requests are retried once.

Turn on **AI auto-reply** (see Merchant features) to send AI-generated responses automatically for new Gmail, Messenger, Instagram, and WhatsApp messages to that merchant. Email for a company with its own mailbox is covered by the Mail section above. Auto-reply answers only a customer's newest message, once, on every channel, and stays quiet for 2 hours after a team member replies in that chat. Echoes of our own messages are ignored and the webhook is acknowledged before the AI runs. Incoming messages are saved first; provider or AI failures are logged and do not remove the customer message.

In the inbox, **AI auto-reply · all chats** switches every conversation on or off at once. The **this chat** switch above a conversation changes only that conversation, until the main switch is used again. Only the company's managers can change either one.

The dashboard shows country, city, coordinates, and IP address where available. Direct app-created conversations capture the request IP and optionally resolve it through `IP_GEOLOCATION_URL`. Gmail and Meta provider APIs do not expose customer IP addresses, so those messages show “Unavailable” rather than using the provider server’s IP.

## Gmail SMTP email delivery

The shared inbox includes an Email workspace for SMTP composition and delivery history. Configure Gmail SMTP with a Google App Password (not the normal Gmail password):

```env
SMTP_HOST=smtp.gmail.com
SMTP_PORT=587
SMTP_USERNAME=your-address@gmail.com
SMTP_PASSWORD=your-gmail-app-password
MAIL_FROM=your-address@gmail.com
MAIL_FROM_NAME=Omni Channel Desk
```

1. Enable 2-Step Verification on the Gmail account.
2. Open Google Account security settings, create an App Password, and copy it into `SMTP_PASSWORD`.
3. Restart the FastAPI API after changing `backend\.env`.
4. Open `Channels & integrations` or the Email workspace and use **Test SMTP connection**.

The sender username and App Password are server-side environment secrets and are never returned by API responses or stored in email history records. Email attachments are limited to 10 MB each and 25 MB total; executable and arbitrary binary file types are rejected.

Email API endpoints:

- `POST /api/email/send` — send a multipart email with `to`, `cc`, `bcc`, `subject`, `text`, `html`, `company_id`, and optional `attachments` fields.
- `GET /api/email/{email_id}?company_id=...` — retrieve delivery status for an organization.
- `GET /api/email?company_id=...&status_filter=sent&search=...` — retrieve filtered sending history.
- `GET /api/email/config` — read non-secret SMTP configuration status.
- `POST /api/email/config/validate` — validate environment configuration without connecting.
- `POST /api/email/test` — authenticate to Gmail SMTP and test the STARTTLS connection.

All email endpoints require an authenticated user. Managers, operators, and super administrators can access them; super administrators must select a company. Records are tenant-isolated by organization. With RushDB configured, delivery metadata is stored under the `EMAIL` label; otherwise it is stored locally in `backend\.data\email_history.json`.

Troubleshooting:

- `SMTPAuthenticationError` usually means 2-Step Verification/App Password setup is incomplete or the App Password was revoked.
- Confirm `SMTP_HOST=smtp.gmail.com` and `SMTP_PORT=587` for STARTTLS.
- Allow outbound TCP port 587 and verify DNS/network access from the API host.
- Gmail may block sign-in if the account security policy or workspace administrator disables App Passwords.
- The API does not expose internal SMTP errors or credentials; inspect structured backend logs for failure type details.

## Structure

- `src\app\` — Next.js app and responsive shared-inbox UI
- `backend\app\` — FastAPI endpoints and RushDB data access

## Production and tests

Set `APP_ENV=production` and a long random `AUTH_SECRET` in `backend\.env`; the API refuses to start in production without one. Run the backend tests with `pip install -r backend\requirements-dev.txt` and `python -m pytest` from `backend\`.
