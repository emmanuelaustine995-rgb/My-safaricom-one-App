-- Migration 002: Daraja sandbox STK Push tracking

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
