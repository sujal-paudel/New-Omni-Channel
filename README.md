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

In **Workspace settings**, enable **Shared customer support workspace** to expose all company inboxes and aggregate reports. Disable it and choose an active company to restrict the inbox, dashboard, and conversation creation to that company. The dashboard reports message totals by company and channel, integration status, and the ten latest messages. Workspace settings are stored in the git-ignored `backend\.data\workspace.json` file.

This version uses one shared admin workspace without separate company logins or roles. Connect a provider from that company's channel settings; OAuth tokens and inbound conversations are scoped to the owning company.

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

## AI replies

The inbox composer includes an **AI reply** action powered by Omni Router's `free` model. It generates a draft from the latest 20 messages but does not send it automatically; review or edit the draft before choosing **Send**. Configure `OMNI_ROUTER_BASE_URL`, `OMNI_ROUTER_MODEL`, and optionally `OMNI_ROUTER_API_KEY` in `backend\.env`.

Enable **AI auto-reply** in Workspace settings to send AI-generated responses automatically for new Gmail, Messenger, Instagram, and WhatsApp messages. The setting is off by default. Incoming messages are saved first; provider or AI failures are logged and do not remove the customer message.

The dashboard shows country, city, coordinates, and IP address where available. Direct app-created conversations capture the request IP and optionally resolve it through `IP_GEOLOCATION_URL`. Gmail and Meta provider APIs do not expose customer IP addresses, so those messages show “Unavailable” rather than using the provider server’s IP.

## Structure

- `src\app\` — Next.js app and responsive shared-inbox UI
- `backend\app\` — FastAPI endpoints and RushDB data access
