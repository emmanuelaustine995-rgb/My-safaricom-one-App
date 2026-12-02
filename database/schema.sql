-- Initial schema for the wallet demonstration. Store money as integer minor units.
CREATE TABLE IF NOT EXISTS app_users (
    id BIGSERIAL PRIMARY KEY,
    full_name TEXT NOT NULL,
    phone_e164 TEXT NOT NULL UNIQUE,
    password_hash TEXT NOT NULL,
    transaction_pin_hash TEXT,
    role TEXT NOT NULL DEFAULT 'customer' CHECK (role IN ('customer','admin')),
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- Safe upgrade for databases created before transaction PIN support.
ALTER TABLE app_users ADD COLUMN IF NOT EXISTS transaction_pin_hash TEXT;

CREATE TABLE IF NOT EXISTS wallets (
    id BIGSERIAL PRIMARY KEY,
    user_id BIGINT NOT NULL UNIQUE REFERENCES app_users(id),
    currency CHAR(3) NOT NULL DEFAULT 'KES',
    balance_minor BIGINT NOT NULL DEFAULT 0 CHECK (balance_minor >= 0),
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS ledger_transactions (
    id BIGSERIAL PRIMARY KEY,
    wallet_id BIGINT NOT NULL REFERENCES wallets(id),
    direction TEXT NOT NULL CHECK (direction IN ('credit','debit')),
    amount_minor BIGINT NOT NULL CHECK (amount_minor > 0),
    status TEXT NOT NULL DEFAULT 'pending' CHECK (status IN ('pending','posted','failed','reversed')),
    reference TEXT NOT NULL UNIQUE,
    description TEXT NOT NULL DEFAULT '',
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS audit_logs (
    id BIGSERIAL PRIMARY KEY,
    actor_user_id BIGINT REFERENCES app_users(id),
    action TEXT NOT NULL,
    metadata JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);


CREATE TABLE IF NOT EXISTS wallet_transfers (
    id BIGSERIAL PRIMARY KEY,
    sender_wallet_id BIGINT NOT NULL REFERENCES wallets(id),
    recipient_wallet_id BIGINT NOT NULL REFERENCES wallets(id),
    amount_minor BIGINT NOT NULL CHECK (amount_minor > 0),
    status TEXT NOT NULL DEFAULT 'posted' CHECK (status IN ('posted','reversed')),
    idempotency_key TEXT NOT NULL,
    reference TEXT NOT NULL UNIQUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    CHECK (sender_wallet_id <> recipient_wallet_id),
    UNIQUE (sender_wallet_id, idempotency_key)
);


-- Daraja sandbox STK Push requests. Never store provider secrets in this table.
CREATE TABLE IF NOT EXISTS mpesa_stk_payments (
    id BIGSERIAL PRIMARY KEY,
    user_id BIGINT NOT NULL REFERENCES app_users(id),
    wallet_id BIGINT NOT NULL REFERENCES wallets(id),
    merchant_reference TEXT NOT NULL UNIQUE,
    merchant_request_id TEXT,
    checkout_request_id TEXT UNIQUE,
    phone_e164 TEXT NOT NULL,
    amount_kes INTEGER NOT NULL CHECK (amount_kes > 0),
    status TEXT NOT NULL DEFAULT 'initiating'
      CHECK (status IN ('initiating','pending','request_failed','callback_success','callback_failed')),
    result_code INTEGER,
    result_description TEXT,
    mpesa_receipt_number TEXT,
    provider_response JSONB NOT NULL DEFAULT '{}'::jsonb,
    callback_metadata JSONB NOT NULL DEFAULT '{}'::jsonb,
    callback_payload JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    callback_received_at TIMESTAMPTZ
);
CREATE INDEX IF NOT EXISTS idx_mpesa_stk_user_created
  ON mpesa_stk_payments(user_id, created_at DESC);
