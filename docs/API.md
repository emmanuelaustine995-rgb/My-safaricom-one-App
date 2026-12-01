# API contract (foundation)

The Python FastAPI service is the initial HTTP API. Run it locally with Docker Compose after copying `.env.example` to `.env` and replacing both database password and JWT secret with unique values.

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

## Current limitations

This is an early development foundation. The balance and transaction endpoints are read-only. No transfer, deposit, withdrawal, M-Pesa STK, callback, reconciliation, OTP, or production admin operation is implemented yet. Do not load real money or use real customer data. Payment integration requires authorized provider access, sandbox testing, signed callback verification, idempotency, reconciliation, and independent security review.
