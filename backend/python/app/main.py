from typing import Annotated
from uuid import uuid4
import jwt
import psycopg
from psycopg.rows import dict_row
from fastapi import FastAPI, HTTPException, Depends, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, Field
from .settings import settings
from .security import normalize_phone, hash_password, verify_password, hash_transaction_pin, verify_transaction_pin, create_access_token, read_access_token
from .sms import send_sms

app = FastAPI(title="Wallet Demo API", version="0.2.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type", "Idempotency-Key"],
    max_age=600,
)
bearer = HTTPBearer(auto_error=False)

class RegisterRequest(BaseModel):
    full_name: str = Field(min_length=2, max_length=100)
    phone: str = Field(min_length=8, max_length=20)
    password: str = Field(min_length=10, max_length=128)
    transaction_pin: str = Field(pattern=r"^\d{4,6}$")

class LoginRequest(BaseModel):
    phone: str = Field(min_length=8, max_length=20)
    password: str = Field(min_length=1, max_length=128)


def db_connection():
    if not settings.database_url:
        raise HTTPException(status_code=503, detail="Database is not configured")
    try:
        return psycopg.connect(settings.database_url, row_factory=dict_row)
    except psycopg.Error:
        raise HTTPException(status_code=503, detail="Database is temporarily unavailable")


def current_user(credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)]):
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise HTTPException(status_code=401, detail="Sign in required", headers={"WWW-Authenticate": "Bearer"})
    try:
        user_id = read_access_token(credentials.credentials)
    except jwt.InvalidTokenError:
        raise HTTPException(status_code=401, detail="Session expired or invalid", headers={"WWW-Authenticate": "Bearer"})
    with db_connection() as conn:
        user = conn.execute("SELECT id, full_name, phone_e164, role, created_at FROM app_users WHERE id=%s", (user_id,)).fetchone()
    if user is None:
        raise HTTPException(status_code=401, detail="Account not found")
    return user

@app.get("/health")
def health():
    return {"status": "ok", "service": "python-api"}


class DemoPaymentSmsRequest(BaseModel):
    phone: str = Field(min_length=8, max_length=20)
    transaction_type: str = Field(pattern=r"^(send|till|pochi)$")
    recipient_name: str = Field(min_length=1, max_length=100)
    recipient_phone: str = Field(default="", max_length=20)
    amount_kes: float = Field(gt=0, le=1000000)
    transaction_cost_kes: float = Field(default=0, ge=0, le=100000)
    new_demo_balance_kes: float = Field(ge=0, le=100000000)
    reference: str = Field(min_length=4, max_length=40)


# Lightweight per-IP throttle for this public, database-free demo notification route.
_demo_sms_attempts: dict[str, list[float]] = {}

@app.post("/api/notifications/demo-payment-sms")
async def notify_demo_payment(body: DemoPaymentSmsRequest, request: Request):
    """Send a demo receipt to the phone number registered in the local demo account."""
    import time
    from datetime import datetime
    from zoneinfo import ZoneInfo

    client_ip = request.client.host if request.client else "unknown"
    now = time.monotonic()
    recent = [stamp for stamp in _demo_sms_attempts.get(client_ip, []) if now - stamp < 600]
    if len(recent) >= 3:
        raise HTTPException(status_code=429, detail="SMS demo limit reached. Try again in 10 minutes.")
    recent.append(now)
    _demo_sms_attempts[client_ip] = recent

    try:
        destination = normalize_phone(body.phone)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc))

    recipient_name = body.recipient_name.strip()
    verb = "paid to" if body.transaction_type == "till" else "sent to"
    time_text = datetime.now(ZoneInfo("Africa/Nairobi")).strftime("%-d/%-m/%y at %-I:%M %p")
    recipient_line = recipient_name
    if body.recipient_phone.strip():
        try:
            recipient_line += f" ({normalize_phone(body.recipient_phone)})"
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc))
    message = (
        f"MY ONE APP DEMO: {body.reference} Confirmed. "
        f"Ksh{body.amount_kes:,.2f} {verb} {recipient_line} on {time_text}. "
        f"New demo wallet balance is Ksh{body.new_demo_balance_kes:,.2f}. "
        f"Transaction cost, Ksh{body.transaction_cost_kes:,.2f}. "
        f"This is a simulation only; no real M-PESA money was moved."
    )
    result = await send_sms(destination, message)
    return {
        "status": "accepted_by_gateway",
        "message_id": result.get("message_id"),
        "sent_to": destination,
        "note": "TalkSasa accepted the SMS request; handset delivery is not guaranteed.",
    }


@app.post("/api/notifications/test-sms")
async def test_talksasa_sms(body: dict, request: Request):
    """Send a connection-test SMS to the phone entered on the local demo account."""
    import time
    phone = str(body.get("phone", ""))
    client_ip = request.client.host if request.client else "unknown"
    now = time.monotonic()
    recent = [stamp for stamp in _demo_sms_attempts.get(client_ip, []) if now - stamp < 600]
    if len(recent) >= 3:
        raise HTTPException(status_code=429, detail="SMS demo limit reached. Try again in 10 minutes.")
    recent.append(now)
    _demo_sms_attempts[client_ip] = recent
    try:
        destination = normalize_phone(phone)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc))
    result = await send_sms(destination, "MY ONE APP DEMO: TalkSasa connection test. This is a test message; no money was sent.")
    return {"status": "accepted_by_gateway", "message_id": result.get("message_id"), "sent_to": destination}

@app.get("/health/database")
def database_health():
    with db_connection() as conn:
        conn.execute("SELECT 1")
    return {"status": "ok", "database": "connected"}

@app.post("/api/auth/register", status_code=201)
def register(body: RegisterRequest):
    try:
        phone = normalize_phone(body.phone)
        password_hash = hash_password(body.password)
        transaction_pin_hash = hash_transaction_pin(body.transaction_pin)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc))
    try:
        with db_connection() as conn:
            with conn.transaction():
                user = conn.execute(
                    "INSERT INTO app_users (full_name, phone_e164, password_hash, transaction_pin_hash) VALUES (%s,%s,%s,%s) RETURNING id, full_name, phone_e164, role, created_at",
                    (body.full_name.strip(), phone, password_hash, transaction_pin_hash),
                ).fetchone()
                conn.execute("INSERT INTO wallets (user_id, currency, balance_minor) VALUES (%s,'KES',0)", (user["id"],))
                conn.execute("INSERT INTO audit_logs (actor_user_id, action, metadata) VALUES (%s,'account.registered', jsonb_build_object('channel','api'))", (user["id"],))
    except psycopg.errors.UniqueViolation:
        raise HTTPException(status_code=409, detail="An account already exists for this phone number")
    return {"access_token": create_access_token(user["id"]), "token_type": "bearer", "user": user}

@app.post("/api/auth/login")
def login(body: LoginRequest):
    try:
        phone = normalize_phone(body.phone)
    except ValueError:
        raise HTTPException(status_code=401, detail="Invalid phone number or password")
    with db_connection() as conn:
        user = conn.execute("SELECT id, full_name, phone_e164, role, password_hash, created_at FROM app_users WHERE phone_e164=%s", (phone,)).fetchone()
    if user is None or not verify_password(body.password, user["password_hash"]):
        raise HTTPException(status_code=401, detail="Invalid phone number or password")
    public_user = {k: user[k] for k in ("id", "full_name", "phone_e164", "role", "created_at")}
    with db_connection() as conn:
        conn.execute("INSERT INTO audit_logs (actor_user_id, action) VALUES (%s,'account.login')", (user["id"],))
    return {"access_token": create_access_token(user["id"]), "token_type": "bearer", "user": public_user}

@app.get("/api/auth/me")
def me(user=Depends(current_user)):
    return {"user": user}

class TransactionPinRequest(BaseModel):
    transaction_pin: str = Field(pattern=r"^\d{4,6}$")

@app.post("/api/auth/verify-transaction-pin")
def verify_my_transaction_pin(body: TransactionPinRequest, user=Depends(current_user)):
    with db_connection() as conn:
        record = conn.execute("SELECT transaction_pin_hash FROM app_users WHERE id=%s", (user["id"],)).fetchone()
    if not record or not record.get("transaction_pin_hash") or not verify_transaction_pin(body.transaction_pin, record["transaction_pin_hash"]):
        raise HTTPException(status_code=401, detail="Incorrect transaction PIN")
    return {"valid": True}


@app.get("/api/wallet")
def wallet_summary(user=Depends(current_user)):
    with db_connection() as conn:
        wallet = conn.execute(
            "SELECT id, currency, balance_minor, created_at FROM wallets WHERE user_id=%s",
            (user["id"],),
        ).fetchone()
    if wallet is None:
        raise HTTPException(status_code=404, detail="Wallet not found")
    return {"wallet": wallet}

@app.get("/api/wallet/transactions")
def wallet_transactions(user=Depends(current_user), limit: int = 20, offset: int = 0):
    if limit < 1 or limit > 100 or offset < 0:
        raise HTTPException(status_code=422, detail="Use limit 1-100 and a non-negative offset")
    with db_connection() as conn:
        wallet = conn.execute("SELECT id FROM wallets WHERE user_id=%s", (user["id"],)).fetchone()
        if wallet is None:
            raise HTTPException(status_code=404, detail="Wallet not found")
        rows = conn.execute(
            "SELECT id, direction, amount_minor, status, reference, description, created_at FROM ledger_transactions WHERE wallet_id=%s ORDER BY created_at DESC, id DESC LIMIT %s OFFSET %s",
            (wallet["id"], limit, offset),
        ).fetchall()
    return {"transactions": rows, "limit": limit, "offset": offset}


class TransferRequest(BaseModel):
    transaction_pin: str = Field(pattern=r"^\d{4,6}$")
    recipient_phone: str = Field(min_length=8, max_length=20)
    amount_minor: int = Field(gt=0, le=100000000)
    idempotency_key: str = Field(min_length=8, max_length=100)
    description: str = Field(default="Wallet transfer", max_length=120)

@app.post("/api/wallet/transfers", status_code=201)
async def create_transfer(body: TransferRequest, user=Depends(current_user)):
    with db_connection() as conn:
        pin_record = conn.execute("SELECT transaction_pin_hash FROM app_users WHERE id=%s", (user["id"],)).fetchone()
    if not pin_record or not pin_record.get("transaction_pin_hash") or not verify_transaction_pin(body.transaction_pin, pin_record["transaction_pin_hash"]):
        raise HTTPException(status_code=401, detail="Incorrect transaction PIN")
    try:
        recipient_phone = normalize_phone(body.recipient_phone)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc))

    try:
        with db_connection() as conn:
            with conn.transaction():
                sender = conn.execute("SELECT id, balance_minor FROM wallets WHERE user_id=%s", (user["id"],)).fetchone()
                if sender is None:
                    raise HTTPException(status_code=404, detail="Wallet not found")

                recipient = conn.execute(
                    "SELECT w.id, u.full_name FROM wallets w JOIN app_users u ON u.id=w.user_id WHERE u.phone_e164=%s",
                    (recipient_phone,),
                ).fetchone()
                if recipient is None:
                    raise HTTPException(status_code=404, detail="Recipient wallet not found")
                if recipient["id"] == sender["id"]:
                    raise HTTPException(status_code=422, detail="You cannot transfer to your own wallet")

                previous = conn.execute(
                    "SELECT reference, recipient_wallet_id, amount_minor, status FROM wallet_transfers WHERE sender_wallet_id=%s AND idempotency_key=%s",
                    (sender["id"], body.idempotency_key),
                ).fetchone()
                if previous:
                    if previous["amount_minor"] != body.amount_minor or previous["recipient_wallet_id"] != recipient["id"]:
                        raise HTTPException(status_code=409, detail="Idempotency key was already used for a different transfer")
                    return {"transfer": previous, "replayed": True}

                locked = conn.execute(
                    "SELECT id, balance_minor FROM wallets WHERE id IN (%s,%s) ORDER BY id FOR UPDATE",
                    (sender["id"], recipient["id"]),
                ).fetchall()
                balances = {row["id"]: row["balance_minor"] for row in locked}
                if balances[sender["id"]] < body.amount_minor:
                    raise HTTPException(status_code=409, detail="Insufficient wallet balance")

                reference = uuid4().hex.upper()
                conn.execute("UPDATE wallets SET balance_minor=balance_minor-%s WHERE id=%s", (body.amount_minor, sender["id"]))
                conn.execute("UPDATE wallets SET balance_minor=balance_minor+%s WHERE id=%s", (body.amount_minor, recipient["id"]))
                conn.execute(
                    "INSERT INTO wallet_transfers (sender_wallet_id,recipient_wallet_id,amount_minor,idempotency_key,reference) VALUES (%s,%s,%s,%s,%s)",
                    (sender["id"], recipient["id"], body.amount_minor, body.idempotency_key, reference),
                )
                conn.execute(
                    "INSERT INTO ledger_transactions (wallet_id,direction,amount_minor,status,reference,description) VALUES (%s,'debit',%s,'posted',%s,%s),(%s,'credit',%s,'posted',%s,%s)",
                    (sender["id"], body.amount_minor, reference + "-D", body.description, recipient["id"], body.amount_minor, reference + "-C", body.description),
                )
                conn.execute(
                    "INSERT INTO audit_logs (actor_user_id,action,metadata) VALUES (%s,'wallet.transfer.posted',jsonb_build_object('reference',%s,'amount_minor',%s))",
                    (user["id"], reference, body.amount_minor),
                )
        # Notify the authenticated sender on the phone number saved to their account.
        # Never accept a notification destination from the browser/request body.
        sms_status = "failed"
        try:
            notify_phone = user["phone_e164"]
            amount_kes = body.amount_minor / 100
            sms_message = (
                f"MY ONE APP DEMO: Transfer completed. "
                f"To: {recipient['full_name']} ({recipient_phone}). "
                f"Amount: KES {amount_kes:,.2f}. "
                f"Reference: {reference}. This is an app demo, not an M-PESA transaction."
            )
            await send_sms(notify_phone, sms_message)
            sms_status = "accepted_by_gateway"
        except (ValueError, HTTPException):
            # The ledger transfer is already committed. SMS failure must not reverse it.
            sms_status = "failed"
        return {
            "transfer": {"reference": reference, "amount_minor": body.amount_minor, "status": "posted"},
            "replayed": False,
            "sms_notification": sms_status,
        }
    except psycopg.errors.UniqueViolation:
        raise HTTPException(status_code=409, detail="This transfer request was already submitted; check transaction history")


# Daraja sandbox STK Push. Payment callbacks are recorded but never credit a wallet
# until a later reconciliation step verifies the transaction with Safaricom.
import base64
from datetime import datetime, timezone
import httpx
from zoneinfo import ZoneInfo
from psycopg.types.json import Jsonb
from fastapi import Request

class MpesaStkRequest(BaseModel):
    phone: str = Field(min_length=8, max_length=20)
    amount_kes: int = Field(gt=0, le=150000)
    account_reference: str = Field(default="WALLET", min_length=1, max_length=12)
    description: str = Field(default="Wallet top up", min_length=1, max_length=120)

def _daraja_config():
    values = (
        settings.daraja_consumer_key,
        settings.daraja_consumer_secret,
        settings.daraja_shortcode,
        settings.daraja_passkey,
        settings.daraja_callback_url,
    )
    if not all(values):
        raise HTTPException(status_code=503, detail="Daraja sandbox is not fully configured")
    if settings.daraja_environment.lower() != "sandbox":
        raise HTTPException(status_code=503, detail="This build is locked to Daraja sandbox")
    if not settings.daraja_callback_url.startswith("https://"):
        raise HTTPException(status_code=503, detail="Daraja callback URL must use public HTTPS")
    return "https://sandbox.safaricom.co.ke"

async def _daraja_access_token(base_url: str) -> str:
    auth = (settings.daraja_consumer_key, settings.daraja_consumer_secret)
    try:
        async with httpx.AsyncClient(timeout=20) as client:
            response = await client.get(
                f"{base_url}/oauth/v1/generate",
                params={"grant_type": "client_credentials"},
                auth=auth,
            )
            response.raise_for_status()
            token = response.json().get("access_token")
            if not token:
                raise HTTPException(status_code=502, detail="Daraja did not return an access token")
            return token
    except httpx.HTTPError:
        raise HTTPException(status_code=502, detail="Could not authenticate with Daraja sandbox")

@app.post("/api/payments/mpesa/stk-push", status_code=202)
async def mpesa_stk_push(body: MpesaStkRequest, user=Depends(current_user)):
    base_url = _daraja_config()
    try:
        phone = normalize_phone(body.phone)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc))
    timestamp = datetime.now(ZoneInfo("Africa/Nairobi")).strftime("%Y%m%d%H%M%S")
    password = base64.b64encode(
        f"{settings.daraja_shortcode}{settings.daraja_passkey}{timestamp}".encode()
    ).decode()
    reference = "W" + uuid4().hex[:11].upper()

    with db_connection() as conn:
        with conn.transaction():
            wallet = conn.execute("SELECT id FROM wallets WHERE user_id=%s", (user["id"],)).fetchone()
            if wallet is None:
                raise HTTPException(status_code=404, detail="Wallet not found")
            payment = conn.execute(
                """INSERT INTO mpesa_stk_payments
                   (user_id,wallet_id,merchant_reference,phone_e164,amount_kes,status)
                   VALUES (%s,%s,%s,%s,%s,'initiating')
                   RETURNING id, merchant_reference, status, created_at""",
                (user["id"], wallet["id"], reference, phone, body.amount_kes),
            ).fetchone()

    try:
        token = await _daraja_access_token(base_url)
        payload = {
            "BusinessShortCode": settings.daraja_shortcode,
            "Password": password,
            "Timestamp": timestamp,
            "TransactionType": settings.daraja_transaction_type,
            "Amount": body.amount_kes,
            "PartyA": phone,
            "PartyB": settings.daraja_shortcode,
            "PhoneNumber": phone,
            "CallBackURL": settings.daraja_callback_url,
            "AccountReference": body.account_reference,
            "TransactionDesc": body.description,
        }
        async with httpx.AsyncClient(timeout=30) as client:
            response = await client.post(
                f"{base_url}/mpesa/stkpush/v1/processrequest",
                json=payload,
                headers={"Authorization": f"Bearer {token}"},
            )
            response.raise_for_status()
            result = response.json()
    except HTTPException:
        with db_connection() as conn:
            conn.execute("UPDATE mpesa_stk_payments SET status='request_failed' WHERE id=%s", (payment["id"],))
        raise
    except (httpx.HTTPError, ValueError):
        with db_connection() as conn:
            conn.execute("UPDATE mpesa_stk_payments SET status='request_failed' WHERE id=%s", (payment["id"],))
        raise HTTPException(status_code=502, detail="Daraja sandbox STK request failed")

    if str(result.get("ResponseCode", "")) != "0" or not result.get("CheckoutRequestID"):
        with db_connection() as conn:
            conn.execute(
                "UPDATE mpesa_stk_payments SET status='request_failed', provider_response=%s WHERE id=%s",
                (Jsonb(result), payment["id"]),
            )
        raise HTTPException(status_code=502, detail=result.get("ResponseDescription", "Daraja rejected the STK request"))

    with db_connection() as conn:
        conn.execute(
            """UPDATE mpesa_stk_payments
               SET status='pending', merchant_request_id=%s, checkout_request_id=%s,
                   provider_response=%s
               WHERE id=%s""",
            (result.get("MerchantRequestID"), result["CheckoutRequestID"], Jsonb(result), payment["id"]),
        )
    return {
        "status": "pending",
        "message": result.get("CustomerMessage", "STK request accepted; complete the prompt on your phone."),
        "merchant_reference": reference,
        "checkout_request_id": result["CheckoutRequestID"],
        "note": "A successful request response is not proof of payment. Await callback and reconciliation.",
    }

@app.post("/api/payments/mpesa/callback")
async def mpesa_callback(request: Request):
    # Public endpoint required by Daraja. Correlate to a previously created checkout ID.
    try:
        payload = await request.json()
        callback = payload["Body"]["stkCallback"]
        checkout_id = callback["CheckoutRequestID"]
        result_code = int(callback["ResultCode"])
    except (ValueError, KeyError, TypeError):
        raise HTTPException(status_code=400, detail="Invalid Daraja callback payload")

    metadata = {}
    for item in callback.get("CallbackMetadata", {}).get("Item", []):
        if isinstance(item, dict) and item.get("Name"):
            metadata[item["Name"]] = item.get("Value")

    with db_connection() as conn:
        with conn.transaction():
            payment = conn.execute(
                "SELECT id, status FROM mpesa_stk_payments WHERE checkout_request_id=%s FOR UPDATE",
                (checkout_id,),
            ).fetchone()
            if payment is None:
                # Unknown callbacks are not allowed to create or credit payments.
                return {"ResultCode": 0, "ResultDesc": "Callback received; no matching pending payment"}
            if payment["status"] in ("callback_success", "callback_failed"):
                return {"ResultCode": 0, "ResultDesc": "Duplicate callback already recorded"}
            status = "callback_success" if result_code == 0 else "callback_failed"
            conn.execute(
                """UPDATE mpesa_stk_payments
                   SET status=%s, result_code=%s, result_description=%s,
                       mpesa_receipt_number=%s, callback_metadata=%s, callback_payload=%s,
                       callback_received_at=now()
                   WHERE id=%s""",
                (
                    status, result_code, callback.get("ResultDesc", ""),
                    metadata.get("MpesaReceiptNumber"), Jsonb(metadata),
                    Jsonb(payload), payment["id"],
                ),
            )
    return {"ResultCode": 0, "ResultDesc": "Callback recorded"}

@app.get("/api/payments/mpesa/{merchant_reference}")
def mpesa_payment_status(merchant_reference: str, user=Depends(current_user)):
    with db_connection() as conn:
        payment = conn.execute(
            """SELECT merchant_reference, amount_kes, phone_e164, status,
                      result_code, result_description, mpesa_receipt_number,
                      created_at, callback_received_at
               FROM mpesa_stk_payments
               WHERE merchant_reference=%s AND user_id=%s""",
            (merchant_reference, user["id"]),
        ).fetchone()
    if payment is None:
        raise HTTPException(status_code=404, detail="Payment request not found")
    return {"payment": payment, "wallet_credited": False,
            "note": "Sandbox callback is recorded for testing; no wallet balance is credited by this endpoint."}
