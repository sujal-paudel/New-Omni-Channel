## Backend setup

The backend requires Python 3.12 or newer and RushDB credentials. Run these
commands from `backend` in PowerShell:

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
Copy-Item .env.example .env
```

Set the required values in `.env` before using authenticated or database-backed
routes:

- `RUSHDB_API_KEY`
- `JWT_SECRET_KEY` (at least 32 characters)
- `ADMIN_EMAIL`
- `ADMIN_PASSWORD` (at least 12 characters)

Configure `CORS_ORIGINS` for the frontend origin. Cloudinary and Meta credentials
are required only for their corresponding upload and messaging integrations.
Never commit `.env`.

RushDB creates labels when records are written. Before enabling search, create
and wait for the customer/message text indexes:

```powershell
python -m app.bootstrap
```

Start the API from `backend`:

```powershell
python -m uvicorn app.main:app --reload
```

The liveness endpoint is `GET /api/v1/health/live`. Authentication uses
HttpOnly cookies; configure frontend and backend on the same site in production.
The installed RushDB 3.x SDK is synchronous, so database calls are run in
AnyIO's worker thread pool.

## Frontend

The Next.js 15 frontend requires Node.js and npm. From `frontend`:

```powershell
npm install
Copy-Item .env.example .env.local
npm run dev
```

Set `NEXT_PUBLIC_API_URL` in `.env.local` if the API is not at
`http://localhost:8000/api/v1`. The dashboard uses the API's HttpOnly auth
cookies; it does not store bearer tokens in browser storage.

Validate the frontend with `npm run typecheck` and `npm run build`. The inbox
supports Instagram, Messenger, and Live Chat conversation views, text/media
replies, customer lookup, realtime updates, browser and sound notifications, and
a persisted dark-mode preference.

The standalone visitor widget is available at `/widget`; it can be embedded on
a customer website in an iframe. Add the frontend origin to `CORS_ORIGINS` so
the widget can create sessions and open its authenticated WebSocket.

## Production rollout notes

The RushDB SDK is synchronous and is offloaded to worker threads. Run the
bootstrap command against the target database before enabling text search.
Provider delivery and webhook verification still require testing with the
actual Meta and Cloudinary credentials and provider callback configuration.

The current WebSocket manager and refresh-token rotation lock are process-local.
Before running multiple API workers or instances, use shared realtime
pub/sub and transactional refresh-token rotation. Add deployment-level
rate-limiting for authentication endpoints and verify cookie, CSRF, TLS, and
allowed-origin policies for the production domains.

## Configuration

See `.env.example` for supported environment variable names. API tokens, webhook
secrets, and cloud credentials must be supplied through the environment and are
never returned by the API.