import os
import sys
import sqlite3
import time
from typing import Optional
from datetime import datetime, timedelta, timezone
import asyncio
import base64
import json
import jwt

from fastapi import FastAPI, HTTPException, Depends, status, Form
from fastapi.middleware.cors import CORSMiddleware
from fastapi.security import OAuth2PasswordBearer
from pydantic import BaseModel
from dotenv import load_dotenv

# --- Dynamic Path Configuration ---
CURRENT_DIR = os.path.dirname(os.path.abspath(__file__))
ROOT_DIR = os.path.abspath(os.path.join(CURRENT_DIR, ".."))
if ROOT_DIR not in sys.path:
    sys.path.insert(0, ROOT_DIR)

ML_MODEL_DIR = os.path.join(ROOT_DIR, "ml_model")
load_dotenv(dotenv_path=os.path.join(ROOT_DIR, ".env"))

from ml_model.pipeline import run_layer2_engine
from decision_gate.scoring import compute_force_graph_score
from layer4_agent.shim import layer4_app_namespace
from crypto_utils import encrypt_secret, decrypt_secret
from telethon import TelegramClient
from telethon.errors import SessionPasswordNeededError, PhoneCodeInvalidError

with layer4_app_namespace():
    from layer4_agent.app.orchestrator.fsm import compile_orchestrator_graph

from layer4_agent.app.memory.sqlite_store import DB_PATH, get_connection, get_conversation, save_turn
from ingress_layer.app import resolve_telethon_session_path
from layer4_agent.app_adapter import execute_layer4_cascade
from passlib.context import CryptContext

pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")

_SANDBOX_GRAPH = compile_orchestrator_graph()

app = FastAPI(title="Layer 7 Command Core API", version="2.1.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

TELEGRAM_HANDSHAKE_CACHE = {}

def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    db_dir = os.path.dirname(DB_PATH)
    if db_dir:
        os.makedirs(db_dir, exist_ok=True)
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS web_users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT UNIQUE NOT NULL,
            password_hash TEXT NOT NULL,
            role TEXT DEFAULT 'user',
            created_at TEXT NOT NULL
        )
    """)
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS user_telegram_configs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            api_id INTEGER NOT NULL,
            api_hash TEXT NOT NULL,
            phone TEXT NOT NULL,
            is_active INTEGER DEFAULT 0,
            FOREIGN KEY(user_id) REFERENCES web_users(id)
        )
    """)
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS conversation (
            session_id TEXT PRIMARY KEY,
            phone_number TEXT,
            channel TEXT DEFAULT 'telegram',
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        )
    """)
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS conversation_turns (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            session_id TEXT NOT NULL,
            turn_number INTEGER NOT NULL,
            sender TEXT NOT NULL,
            message TEXT NOT NULL,
            timestamp TEXT NOT NULL,
            p_scam REAL DEFAULT 0.0,
            channel TEXT DEFAULT 'telegram',
            phone_number TEXT
        )
    """)
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS intelligence_reports (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            session_id TEXT NOT NULL UNIQUE,
            report_json TEXT NOT NULL,
            created_at TEXT NOT NULL
        )
    """)
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS conversations (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT,
            session_id TEXT NOT NULL,
            timestamp TEXT,
            sender TEXT,
            message TEXT,
            scam_probability REAL DEFAULT 0.0
        )
    """)
    conn.commit()
    conn.close()
    print("[SQLite]: Database tables verified and initialized.")

init_db()

# --- Pydantic Data Contract Structures ---
class UserRegister(BaseModel):
    username: str
    password: str
    role: Optional[str] = "user"

class SetupLinkPayload(BaseModel):
    username: str
    api_id: int
    api_hash: str
    phone: str

class VerifyCodePayload(BaseModel):
    username: str
    code: str

class SandboxTurnPayload(BaseModel):
    persona: str
    message: str
    session_id: str

class BootEnginePayload(BaseModel):
    persona: str

# --- JWT Configuration & Security ---
SECRET_KEY = os.getenv("JWT_SECRET_KEY", "CYBER_PERIMETER_SECURE_TOKEN_STRING")
JWT_ALGORITHM = "HS256"
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="api/v1/auth/login")

def create_access_token(username: str, role: str) -> str:
    now = datetime.now(timezone.utc)
    payload = {
        "sub": username,
        "role": role,
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(hours=12)).timestamp()),
    }
    return jwt.encode(payload, SECRET_KEY, algorithm=JWT_ALGORITHM)

def get_current_user_context(token: str = Depends(oauth2_scheme)):
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[JWT_ALGORITHM])
        return {
            "username": payload["sub"], 
            "role": payload.get("role", "user"), 
            "exp": payload["exp"]
        }
    except jwt.ExpiredSignatureError:
        raise HTTPException(status_code=401, detail="Session expired.")
    except jwt.InvalidTokenError:
        raise HTTPException(status_code=401, detail="Session signature invalid.")

from report_archive import install_reports
install_reports(app, get_current_user_context)
from learning import install_learning
install_learning(app, get_current_user_context)

# --- API Endpoints ---

@app.post("/api/v1/auth/register", tags=["Authentication"])
def register_operator(payload: UserRegister):
    conn = get_db()
    cursor = conn.cursor()
    try:
        hashed = pwd_context.hash(payload.password)
        cursor.execute(
            "INSERT INTO web_users (username, password_hash, role, created_at) VALUES (?, ?, ?, ?)",
            (payload.username, hashed, payload.role, datetime.now(timezone.utc).isoformat())
        )
        conn.commit()
    except sqlite3.IntegrityError:
        conn.close()
        raise HTTPException(status_code=400, detail="Operator ID already registered on file.")
    finally:
        conn.close()
    return {"status": "success", "message": "Access account provisioned successfully."}

@app.post("/api/v1/auth/login", tags=["Authentication"])
def login_operator(username: str = Form(...), password: str = Form(...)):
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM web_users WHERE username = ?", (username,))
    user = cursor.fetchone()
    conn.close()

    if not user or not pwd_context.verify(password, user["password_hash"]):
        raise HTTPException(status_code=401, detail="Access denied. Credentials mismatch.")

    token = create_access_token(user["username"], user["role"])
    return {"access_token": token, "token_type": "bearer"}

@app.post("/api/v1/auth/logout", tags=["Authentication"])
def logout_operator():
    return {"status": "success", "message": "Token registration marked closed on host."}

@app.post("/api/v1/user/settings", tags=["Configuration"])
def update_credentials(payload: dict, current_user: dict = Depends(get_current_user_context)):
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute("SELECT id FROM web_users WHERE username = ?", (current_user["username"],))
    user_row = cursor.fetchone()
    
    if user_row:
        encrypted_hash = encrypt_secret(payload.get("new_api_hash", ""))
        cursor.execute("""
            INSERT OR REPLACE INTO user_telegram_configs (id, user_id, api_id, api_hash)
            VALUES ((SELECT id FROM user_telegram_configs WHERE user_id = ?), ?, ?, ?)
        """, (user_row["id"], user_row["id"], payload.get("new_api_id"), encrypted_hash))
        conn.commit()
    conn.close()
    return {"status": "success", "message": "Credential setting mutations anchored cleanly."}

@app.post("/api/v1/interception/setup-link", tags=["Ingress Handshake"])
async def setup_telegram_link(payload: SetupLinkPayload, user=Depends(get_current_user_context)):
    if payload.username != user["username"]:
        raise HTTPException(403, "Account mismatch")
    final_id = payload.api_id if payload.api_id != 0 else int(os.getenv("TELEGRAM_API_ID", 0))
    final_hash = payload.api_hash if payload.api_hash.strip() else os.getenv("TELEGRAM_API_HASH")

    if not final_id or not final_hash:
         raise HTTPException(status_code=400, detail="Handshake structural breakdown: API parameters unresolved.")

    client = TelegramClient(
        resolve_telethon_session_path(f"pending_{payload.username}"),
        final_id,
        final_hash,
    )
    await client.connect()
    
    if await client.is_user_authorized():
        await client.disconnect()
        return {"status": "linked", "message": "Session already authorized from a previous handshake."}
    
    try:
        sent = await client.send_code_request(payload.phone)
    except Exception as e:
        await client.disconnect()
        raise HTTPException(status_code=400, detail=f"Telegram rejected the code request: {e}")
    
    TELEGRAM_HANDSHAKE_CACHE[payload.username] = {
        "client": client,
        "phone_code_hash": sent.phone_code_hash,
        "api_id": final_id,
        "api_hash": final_hash,
        "phone": payload.phone,
        "timestamp": time.time()
    }
    
    print(f"⚙️ [MTProto Handshake Init]: Dispatched login request code for phone -> {payload.phone}")
    return {"status": "awaiting_verification", "message": "MTProto authorization handshake initiated."}

@app.post("/api/v1/interception/verify-code", tags=["Ingress Handshake"])
async def verify_telegram_code(payload: VerifyCodePayload, user=Depends(get_current_user_context)):
    if payload.username != user["username"]:
        raise HTTPException(403, "Account mismatch")
    cache = TELEGRAM_HANDSHAKE_CACHE.get(payload.username)
    if not cache:
        raise HTTPException(status_code=400, detail="Handshake context dropped or expired. Restart setup process.")
    client = cache["client"]
    try:
        await client.sign_in(
            phone=cache["phone"],
            code=payload.code,
            phone_code_hash=cache["phone_code_hash"],
        )
    except PhoneCodeInvalidError:
        raise HTTPException(status_code=400, detail="Verification code rejected by Telegram.")
    except SessionPasswordNeededError:
        await client.disconnect()
        raise HTTPException(
            status_code=400,
            detail="This Telegram account has two-factor auth enabled — password step not yet supported.",
        )
    finally:
        await client.disconnect()
        
    print("[Telegram] Verification successful")
    
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute("SELECT id FROM web_users WHERE username = ?", (payload.username,))
    uid = cursor.fetchone()
    if uid:
        cursor.execute("""
            INSERT OR REPLACE INTO user_telegram_configs (user_id, api_id, api_hash, phone, is_active)
            VALUES (?, ?, ?, ?, 1)
        """, (uid["id"], cache["api_id"], encrypt_secret(cache["api_hash"]), cache["phone"]))
        cursor.execute("""
            UPDATE user_telegram_configs SET is_active = 1 WHERE user_id = ?
        """, (uid["id"],))
        conn.commit()
    conn.close()
    
    TELEGRAM_HANDSHAKE_CACHE.pop(payload.username, None)
    return {"status": "linked", "message": "Persistent container background client listening worker node safely detached."}

@app.get("/api/v1/personas", tags=["Configuration"])
def list_personas():
    from layer4_agent.app.orchestrator.persona_manager import PERSONAS
    return [
        {"id": k, "age": v["age"], "occupation": v["occupation"], "tone": v["tone"]}
        for k, v in PERSONAS.items()
    ]

from contextlib import closing
from engine_control import engine, EngineBusy


def engine_owner(user=Depends(get_current_user_context)):
    with closing(get_db()) as db:
        row = db.execute("SELECT id FROM web_users WHERE username=? AND role='user'",
                         (user["username"],)).fetchone()
    if not row or user["role"] != "user":
        raise HTTPException(403, "Consumer account required")
    return row["id"]


@app.post("/api/v1/interception/boot-engine")
def boot_engine(payload: BootEnginePayload, owner=Depends(engine_owner)):
    from decision_gate.router import run_honeypot_system
    with engine.lock, closing(get_db()) as db:
        row = db.execute("""SELECT u.username, c.api_id, c.api_hash FROM user_telegram_configs c
            JOIN web_users u ON u.id=c.user_id WHERE c.user_id=? AND c.is_active=1
            ORDER BY c.id DESC LIMIT 1""", (owner,)).fetchone()
        if not row:
            raise HTTPException(400, "Link Telegram first.")
        try:
            return engine.start(owner, payload.persona, run_honeypot_system,
                                api_id=row["api_id"], api_hash=decrypt_secret(row["api_hash"]),
                                session_name=f"pending_{row['username']}")
        except EngineBusy as exc:
            raise HTTPException(409, str(exc))
        except ValueError as exc:
            raise HTTPException(400, str(exc))


@app.get("/api/v1/interception/engine-status")
def engine_status(owner=Depends(engine_owner)):
    return engine.status(owner)


@app.post("/api/v1/interception/stop-engine")
def stop_engine(owner=Depends(engine_owner)):
    try:
        return engine.stop(owner)
    except EngineBusy as exc:
        raise HTTPException(409, str(exc))


@app.put("/api/v1/interception/persona")
def switch_persona(payload: BootEnginePayload, owner=Depends(engine_owner)):
    try:
        return engine.switch(owner, payload.persona)
    except EngineBusy as exc:
        raise HTTPException(409, str(exc))
    except ValueError as exc:
        raise HTTPException(400, str(exc))


@app.post("/api/v1/developer/sandbox_turn", tags=["Developer Simulation"])
def execute_sandbox_simulation_turn(payload: SandboxTurnPayload):
    if not payload.session_id.startswith("sandbox-"):
        raise HTTPException(400, "Expected a sandbox session")
    existing_turns = get_conversation(payload.session_id)
    turns = (len(existing_turns) // 2) + 1

    ml_signals = run_layer2_engine(payload.message)
    p_scam_computed = ml_signals["scam_probability"]

    force_graph_score = compute_force_graph_score(turns, p_scam_computed)

    # Turn for scammer input
    save_turn(
        session_id=payload.session_id,
        turn_number=len(existing_turns) + 1,
        sender="scammer",
        message=payload.message,
        p_scam=p_scam_computed,
        channel="sandbox",
    )

    ai_reply = execute_layer4_cascade(_SANDBOX_GRAPH, {
        "user_id": payload.session_id,
        "message_text": payload.message,
        "scam_probability": force_graph_score,
        "current_persona": payload.persona,
    })

    if not ai_reply or not ai_reply.strip():
        print("⚠️ [SANDBOX GUARD]: Layer 4 returned a blank reply — substituting stall fallback.")
        ai_reply = "Oh dear, I think the call dropped for a second there. Could you say that again?"

    # Turn for persona reply
    save_turn(
        session_id=payload.session_id,
        turn_number=len(existing_turns) + 2,
        sender=payload.persona,
        message=ai_reply,
        p_scam=force_graph_score,
        channel="sandbox",
    )

    # Mirror into conversations table for UI display
    conn = get_db()
    cursor = conn.cursor()
    now_str = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
    cursor.execute(
        "INSERT INTO conversations (username, session_id, timestamp, sender, message, scam_probability) VALUES (?, ?, ?, ?, ?, ?)",
        ("developer_sandbox", payload.session_id, now_str, "Scammer", payload.message, p_scam_computed),
    )
    cursor.execute(
        "INSERT INTO conversations (username, session_id, timestamp, sender, message, scam_probability) VALUES (?, ?, ?, ?, ?, ?)",
        ("developer_sandbox", payload.session_id, now_str, payload.persona, ai_reply, force_graph_score),
    )
    conn.commit()
    conn.close()

    return {
        "agent_response": ai_reply,
        "scam_probability": round(p_scam_computed, 3),
        "manipulation_strategy": ml_signals.get("manipulation_strategy", "unknown"),
        "engaged": force_graph_score >= 0.70,
    }

@app.get("/api/v1/history/{username}", tags=["Auditing Locker"])
def list_captured_transcripts(username: str, current_user: dict = Depends(get_current_user_context)):
    if current_user["role"] != "developer" and current_user["username"] != username:
        raise HTTPException(status_code=403, detail="Privilege violation. Access block engaged.")

    conn = get_db()
    cursor = conn.cursor()
    
    # Reads from conversation_turns directly
    cursor.execute("""
        SELECT id, session_id, timestamp, sender, message, p_scam AS scam_probability, phone_number,
               original_text, reviewed_language, verdict, detected_language
        FROM conversation_turns
        WHERE channel='telegram' AND session_id LIKE
          ('tg:' || (SELECT id FROM web_users WHERE username=?) || ':%')
        ORDER BY id ASC
    """, (current_user["username"],))    
        
    rows = cursor.fetchall()
    conn.close()
    
    return [
        {
            "id": r["id"], "original_text": r["original_text"], "reviewed_language": r["reviewed_language"],
            "verdict": r["verdict"], "detected_language": r["detected_language"],
            "session_id": r["session_id"], 
            "timestamp": r["timestamp"], 
            "sender": r["sender"], 
            "message": r["message"], 
            "scam_probability": r["scam_probability"],
            "phone_number": r["phone_number"]
        } 
        for r in rows
    ]

@app.delete("/api/v1/history/clear/{username}", tags=["Auditing Locker"])
def wipe_evidence_locker(username: str, current_user: dict = Depends(get_current_user_context)):
    if current_user["role"] != "developer" and current_user["username"] != username:
        raise HTTPException(status_code=403, detail="Privilege violation. Access block engaged.")
         
    conn = get_db()
    cursor = conn.cursor()
    
    try:
        if current_user["role"] == "developer":
            # Wipe developer sandbox entries
            cursor.execute("DELETE FROM conversations WHERE username = 'developer_sandbox'")
            cursor.execute("DELETE FROM conversation_turns WHERE channel = 'sandbox'")
        else:
            owner = cursor.execute("SELECT id FROM web_users WHERE username=?", (username,)).fetchone()
            for table in ("conversation_turns", "conversation", "intelligence_reports", "report_versions"):
                cursor.execute(f"DELETE FROM {table} WHERE session_id LIKE ?", (f"tg:{owner['id']}:%",))
        
        conn.commit()
    except Exception as e:
        conn.rollback()
        conn.close()
        raise HTTPException(status_code=500, detail=f"Database wipe failed: {e}")
    finally:
        conn.close()

    return {"status": "success", "message": "Pristine clear operation executed on targeted metrics."}

if __name__ == "__main__":
    import uvicorn
    print("🚀 CORE OPERATION BACKEND ONLINE :: AGENT BOUNDARY BRIDGE ENFORCED")
    uvicorn.run(app, host="0.0.0.0", port=8000)

@app.get("/api/v1/interception/session-status", tags=["Ingress Handshake"])
def get_telegram_session_status(current_user: dict = Depends(get_current_user_context)):
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute("""
        SELECT c.phone, c.is_active FROM user_telegram_configs c
        JOIN web_users u ON u.id = c.user_id
        WHERE u.username = ?
    """, (current_user["username"],))
    row = cursor.fetchone()
    conn.close()

    if row and row["is_active"] == 1:
        return {"linked": True, "phone": row["phone"]}
    return {"linked": False, "phone": None}

@app.post("/api/v1/interception/unlink-telegram", tags=["Ingress Handshake"])
def unlink_telegram_session(current_user: dict = Depends(get_current_user_context), owner=Depends(engine_owner)):
    with engine.lock:
        if engine.status(owner)["status"] in ("starting", "running", "stopping"):
            raise HTTPException(409, "Stop the engine before unlinking Telegram.")
        return unlink_stopped_session(current_user)


def unlink_stopped_session(current_user):
    username = current_user["username"]
    
    # 1. Update database state
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute("SELECT id FROM web_users WHERE username = ?", (username,))
    uid = cursor.fetchone()
    if uid:
        cursor.execute("UPDATE user_telegram_configs SET is_active = 0 WHERE user_id = ?", (uid["id"],))
        conn.commit()
    conn.close()

    # 2. Evict from memory cache if a handshake was in progress
    TELEGRAM_HANDSHAKE_CACHE.pop(username, None)

    # 3. Locate and delete session files on disk
    base_session_path = resolve_telethon_session_path(f"pending_{username}")
    deleted_files = []
    for file_path in (base_session_path+".session", base_session_path+".session-journal"):
        if os.path.exists(file_path):
            os.remove(file_path)
            deleted_files.append(file_path)

    return {
        "status": "unlinked",
        "message": "Telegram session terminated and local session store purged.",
        "purged_files": deleted_files
    }