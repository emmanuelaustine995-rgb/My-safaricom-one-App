# Wallet demo architecture

This repository is being upgraded in a separate `full-stack-foundation` branch so the current HTML prototype on `main` remains untouched.

- `index.html`: existing wallet prototype and visual reference.
- `backend/python`: FastAPI application and PostgreSQL connectivity checks.
- `backend/java`: Spring Boot service reserved for ledger/business workflows.
- `components/cpp`: small native amount-validation component; it is not a source of truth for balances.
- `database/schema.sql`: initial PostgreSQL tables for users, wallets, transactions, and audit logs.

## Safety and scope

This is an independent wallet demonstration, not an official Safaricom product. Payment actions remain simulated until authorized provider credentials, callbacks, reconciliation, and security testing are completed. Never store plaintext passwords, PINs, OTPs, or API secrets in source control. Balances must be changed only through server-side, database-transactional ledger operations; frontend values are never authoritative.

## Next implementation stages

1. Add environment configuration and local development orchestration.
2. Implement authentication and session management.
3. Implement transactional ledger operations and idempotency.
4. Connect the existing frontend to the API without changing its design.
5. Add tests, deployment configuration, and payment-provider sandbox integration.
