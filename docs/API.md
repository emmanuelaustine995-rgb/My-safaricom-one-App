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

## Daraja sandbox STK Push

- `POST /api/payments/mpesa/stk-push` — authenticated sandbox STK Push request. JSON: `{"phone":"0712345678","amount_kes":1,"account_reference":"WALLET","description":"Wallet top up"}`.
- `POST /api/payments/mpesa/callback` — public Daraja callback endpoint. Configure the exact HTTPS URL in the Daraja app and `DARAJA_CALLBACK_URL`.
- `GET /api/payments/mpesa/{merchant_reference}` — authenticated status lookup for the signed-in user's request.

Set the `DARAJA_*` variables from your Daraja sandbox app in the backend host's secret/environment settings. Sandbox shortcode defaults to `174379`. Never put credentials in frontend code or commit real secrets. This implementation is deliberately sandbox-locked. Callback outcomes are stored for testing, but this first integration stage does **not** credit wallet balances; reconciliation against Daraja's transaction query must be implemented before deposits can be treated as spendable funds.

## Current limitations

This is an early development foundation. The transfer endpoint only moves demo balances between two registered app wallets. No deposit, withdrawal, M-PESA STK push, signed payment callback, reconciliation, OTP, bank integration, or production admin operation is implemented yet. Do not load real money or use real customer data. Payment integration requires authorized provider access, sandbox testing, signed callback verification, idempotency, reconciliation, and independent security review.
