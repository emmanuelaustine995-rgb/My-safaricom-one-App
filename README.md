# My One App

My One App is a wallet-interface demonstration. The sample front end does not move real money. Daraja is configured for sandbox use only.

## Render services

### Frontend static site
- Branch: `full-stack-foundation`
- Runtime: Static Site
- Publish directory: repository root (`.`)
- Existing URL: https://my-safaricom-one-app-mdm4.onrender.com

### Python API (separate Web Service)
- Repository: `emmanuelaustine995-rgb/My-safaricom-one-App`
- Branch: `full-stack-foundation`
- Runtime: Docker
- Root Directory: `backend/python`
- Dockerfile Path: `Dockerfile`
- Health check path: `/health`
- Start command is supplied by the Dockerfile.

The API Dockerfile is located at `backend/python/Dockerfile`. If Render logs say it cannot find `Dockerfile` at the repository root, the API service Root Directory has not been set to `backend/python`.

## API environment

Set the variables listed in [backend/python/.env.example](backend/python/.env.example) on the API Web Service, not on the static site. Use a strong random `JWT_SECRET` of at least 32 characters and the Render PostgreSQL internal connection string for `DATABASE_URL`. Never commit API keys, passwords, or database URLs.

For TalkSasa transaction alerts, configure these variables on the Python API Web Service:
- `TALKSASA_API_KEY`: private TalkSasa API token
- `TALKSASA_BASE_URL`: `https://bulksms.talksasa.com/api/v3`
- `TALKSASA_SENDER_ID`: approved sender ID from TalkSasa

There is no fixed notification-phone environment variable. The API uses the authenticated user's registered phone number from the database for that user's SMS test and transfer notification. The destination is never accepted from a browser-supplied field. A repeated idempotent transfer does not send a duplicate alert. The API reports whether TalkSasa accepted the notification; gateway acceptance is not proof of handset delivery.

## Database

Apply `database/schema.sql` to the Render PostgreSQL database before using registration, wallet, transfer, or payment endpoints. Registration requires a name, Kenyan phone number, account password, and a separate 4–6 digit My One App transaction PIN. The transaction PIN is Argon2-hashed in the database; the original PIN is never stored. Wallet transfer requests must include the registered transaction PIN, which the API verifies before posting a transfer. This is not the customer's real M-PESA PIN. The browser frontend is still a local demo and must be connected to the deployed API before its registration and payment screens can use these account endpoints.

## Health checks

- `GET /health`: API process health
- `GET /health/database`: database connectivity (requires `DATABASE_URL`)

A successful Daraja STK request is only a sandbox request acceptance. It is not proof of payment and does not credit a wallet.
