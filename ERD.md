# Omni Channel Desk ER Diagram

```mermaid
erDiagram
    COMPANY {
        string id PK
        string name
        string website
        string logo_url
    }

    WORKSPACE_SETTINGS {
        boolean shared_inbox_enabled
        string active_company_id FK
        boolean ai_auto_reply_enabled
    }

    CONVERSATION {
        string id PK
        string company_id FK
        string name
        string email
        string channel
        string avatar
        string preview
        string time
        int unread
        string status
        string source
        string company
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
        string id PK
        string conversation_id FK
        string text
        string author
        string created_at
        string provider_id
        string reply_to_header
        string ip_address
        string country
        string city
        string location
    }

    PROVIDER_CREDENTIAL {
        string vault_key PK
        string provider
        string company_id FK
        encrypted_json credentials
    }

    COMPANY ||--o{ CONVERSATION : "has"
    CONVERSATION ||--o{ MESSAGE : "contains"
    COMPANY ||--o{ PROVIDER_CREDENTIAL : "configures"
    COMPANY ||--o| WORKSPACE_SETTINGS : "can_be_active_in"
```

## Storage mapping

- `CONVERSATION` and `MESSAGE` are RushDB records labeled `CONVERSATION` and `MESSAGE`.
- `COMPANY` is stored in `backend/.data/companies.json`.
- `WORKSPACE_SETTINGS` is stored in `backend/.data/workspace.json`.
- `PROVIDER_CREDENTIAL` is stored encrypted in `backend/.data/provider_tokens.enc`.
