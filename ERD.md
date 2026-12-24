# Omni Channel Desk ER Diagram

Built from the current backend models (`backend/app/modules/*`). Not every entity is a database table: the
"Storage" section below says where each one actually lives.

```mermaid
erDiagram
    COMPANY {
        uuid id PK
        string name
        string website
        string logo_url
    }

    USER {
        uuid id PK
        uuid company_id FK "empty for super admin"
        string name
        string email
        string password_hash
        enum role "super_admin or manager or operator"
        boolean active
        datetime created_at
    }

    MERCHANT_FEATURES {
        uuid company_id PK
        boolean ai_auto_reply_allowed "set by super admin"
        boolean ai_auto_reply_enabled "set by company manager"
        json ai_auto_reply_chats "per chat override"
        boolean shared_inbox_allowed
        boolean shared_inbox_enabled
    }

    CONVERSATION {
        uuid id PK
        uuid company_id FK
        string name
        string email
        string channel "facebook instagram whatsapp email"
        string avatar
        string preview
        datetime last_message_at "newest message time"
        int unread
        string status
        string source "demo manual provider"
        string provider_thread_id
        string provider_account_id
        string provider_recipient_id
        string subject
        string ip_address
        string country
        string city
        string location
    }

    MESSAGE {
        uuid id PK
        uuid conversation_id FK
        string text
        string author "customer or agent"
        boolean ai_generated "true when AI sent it"
        datetime created_at "stored UTC"
        string provider_id "id at Meta or Gmail"
        string reply_to_header
        string ip_address
        string country
        string city
        string location
    }

    HIDDEN_ITEM {
        string key PK "provider id or message uuid"
        string kind "message or conversation"
    }

    PROVIDER_CREDENTIAL {
        string vault_key PK "company uuid and provider"
        uuid company_id FK
        string provider "gmail or meta"
        encrypted_json credentials "OAuth tokens"
    }

    MAIL_AUTO_REPLY {
        uuid company_id PK
        boolean enabled
        int since "epoch ms"
        json threads "per thread override"
        json replied "answered message ids"
        json daily "replies per day"
    }

    EMAIL_RECORD {
        uuid app_id PK
        uuid organization_id FK
        string sender
        json recipients
        json cc
        json bcc
        string subject
        json attachments
        string status
        datetime created_at
        datetime sent_at
        string failure_reason
    }

    COMPANY ||--o{ USER : "employs"
    COMPANY ||--o| MERCHANT_FEATURES : "has switches"
    COMPANY ||--o{ CONVERSATION : "owns"
    COMPANY ||--o{ PROVIDER_CREDENTIAL : "connects"
    COMPANY ||--o| MAIL_AUTO_REPLY : "has mailbox auto-reply"
    COMPANY ||--o{ EMAIL_RECORD : "sends"
    CONVERSATION ||--o{ MESSAGE : "contains"
    CONVERSATION ||--o{ HIDDEN_ITEM : "deleted chats"
    MESSAGE ||--o{ HIDDEN_ITEM : "deleted messages"
```

## Storage

| Entity | Where it lives |
|---|---|
| `CONVERSATION`, `MESSAGE` | RushDB records labeled `CONVERSATION` and `MESSAGE`. They stay in memory with demo data when no RushDB key is set. |
| `EMAIL_RECORD` | RushDB label `EMAIL`, or `backend/.data/email_history.json` without RushDB. |
| `COMPANY` | `backend/.data/companies.json` |
| `USER` | `backend/.data/users.json` |
| `MERCHANT_FEATURES` | `backend/.data/features.json` |
| `HIDDEN_ITEM` | `backend/.data/hidden.json` (two lists: messages and conversations) |
| `MAIL_AUTO_REPLY` | `backend/.data/mail_auto_reply.json` |
| `PROVIDER_CREDENTIAL` | `backend/.data/provider_tokens.enc`, encrypted with `TOKEN_ENCRYPTION_KEY` or the generated local key |

## Data types

- **Our own ids are `uuid`.** Users, companies, conversations, messages and email records get a random UUID
  when they are created (`backend/app/core/ids.py`). The default companies and the demo chats use fixed
  UUIDs derived from a name, so they are the same on every install. RushDB and the JSON files have no uuid
  type, so a UUID is stored as its 36-character text (`af27656e-a4f9-5c0b-9088-18f3214dcfca`).
- **Ids from other systems stay text.** `MESSAGE.provider_id`, `provider_thread_id` and the provider account
  ids come from Meta or Gmail. They are long numbers or opaque strings that we do not control, and they
  do not fit a normal integer.
- **Why not bigint.** A bigint id needs one central counter. RushDB and the JSON files have none, so two
  servers could hand out the same number. A UUID can be made anywhere without clashing.
- **Times are `datetime`, always UTC.** `MESSAGE.created_at` and `CONVERSATION.last_message_at` are parsed
  into timezone-aware datetimes by the backend and sent to the browser as ISO 8601 text. RushDB stores them
  as ISO strings.
- Older records holding free text ("now", "10:24") load as 1970-01-01, because they never had a date.
- `MAIL_AUTO_REPLY.since` is still epoch milliseconds in its JSON file.

## Notes

- Relationships through `company_id` are enforced by the application, not by database foreign keys. Only
  RushDB holds conversations and messages, and it has no constraint linking them to the file-based tables.
- `MESSAGE.author = "agent"` covers both people and the AI. `ai_generated` tells them apart, and the
  auto-reply logic uses it to stop replying for 2 hours after a human answers.
- `MERCHANT_FEATURES.ai_auto_reply_chats` and `MAIL_AUTO_REPLY.threads` store per-chat overrides of the
  company-wide switch.
- `MESSAGE.provider_id` is what stops the same Meta or Gmail message being saved twice.
