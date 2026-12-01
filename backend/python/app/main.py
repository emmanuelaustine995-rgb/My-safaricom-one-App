from typing import Annotated
from uuid import uuid4
import jwt
import psycopg
from psycopg.rows import dict_row
from fastapi import FastAPI, HTTPException, Depends
from fastapi.middleware.cors import CORSMiddleware
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, Field
from .settings import settings
from .security import normalize_phone, hash_password, verify_password, create_access_token, read_access_token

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
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc))
    try:
        with db_connection() as conn:
            with conn.transaction():
                user = conn.execute(
                    "INSERT INTO app_users (full_name, phone_e164, password_hash) VALUES (%s,%s,%s) RETURNING id, full_name, phone_e164, role, created_at",
                    (body.full_name.strip(), phone, password_hash),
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
    recipient_phone: str = Field(min_length=8, max_length=20)
    amount_minor: int = Field(gt=0, le=100000000)
    idempotency_key: str = Field(min_length=8, max_length=100)
    description: str = Field(default="Wallet transfer", max_length=120)

@app.post("/api/wallet/transfers", status_code=201)
def create_transfer(body: TransferRequest, user=Depends(current_user)):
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
                    "SELECT w.id FROM wallets w JOIN app_users u ON u.id=w.user_id WHERE u.phone_e164=%s",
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
        return {"transfer": {"reference": reference, "amount_minor": body.amount_minor, "status": "posted"}, "replayed": False}
    except psycopg.errors.UniqueViolation:
        raise HTTPException(status_code=409, detail="This transfer request was already submitted; check transaction history")
