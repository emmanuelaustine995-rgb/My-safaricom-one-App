# API contract (foundation)

The Python FastAPI service is the initial HTTP API. Browser access is restricted by the `CORS_ORIGINS` JSON-array environment variable; the defaults allow the GitHub Pages origin and local development origins. Run it locally with Docker Compose after copying `.env.example` to `.env` and replacing both database password and JWT secret with unique values.

## Endpoints

- `GET /health` — service health.
- `GET /health/database` — database connectivity check.
- `POST /api/auth/register` — create an account and a zero-balance KES wallet.
- `POST /api/auth/login` — issue a short-lived bearer token.
- `GET /api/auth/me` — return the signed-in account.
- `GET /api/wallet` — read the signed-in user's wallet balance in minor currency units.
- `GET /api/wallet/transactions?limit=20&offset=0` — read that wallet's transaction history.

Registration JSON:

```json
{
  "full_name": "Demo Customer",
  "phone": "0712345678",
  "password": "use-a-long-unique-password"
}
```

Login JSON:

```json
{
  "phone": "+254712345678",
  "password": "use-a-long-unique-password"
}
```

Send the returned token as `Authorization: Bearer <access_token>` for protected endpoints.


- `POST /api/wallet/transfers` — demo-only internal wallet transfer. It debits and credits two wallets in one PostgreSQL transaction and requires a caller-supplied idempotency key.

Transfer JSON (amount is in KES minor units, so 10000 means KSh 100.00):

```json
{
  "recipient_phone": "0712345678",
  "amount_minor": 10000,
  "idempotency_key": "a-unique-request-id-123",
  "description": "Demo transfer"
}
```

The transfer endpoint is an internal ledger simulation only. It does not move M-Pesa funds or communicate with Safaricom.

## Current limitations

This is an early development foundation. The transfer endpoint only moves demo balances between two registered app wallets. No deposit, withdrawal, M-PESA STK push, signed payment callback, reconciliation, OTP, bank integration, or production admin operation is implemented yet. Do not load real money or use real customer data. Payment integration requires authorized provider access, sandbox testing, signed callback verification, idempotency, reconciliation, and independent security review.
