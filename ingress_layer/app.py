"""
ingress_layer/app.py
--------------------
Layer 1: Autonomous MTProto Direct Message Interception & Mitigation Node.
Monitors the user's incoming personal chats in real-time, filters threats via Layer 2/3,
and engages honeypot personas automatically without human forwarding.
"""
import os
import sys
import time
import asyncio
from dotenv import load_dotenv
from telethon import TelegramClient, events, functions, types

CURRENT_DIR = os.path.dirname(os.path.abspath(__file__))
ROOT_DIR = os.path.abspath(os.path.join(CURRENT_DIR, ".."))
# Framework Engine Imports
from ml_model.pipeline import run_layer2_engine
from ingress_layer.utils.translator import translate_to_english, local_english_to_indic
from ingress_layer.utils.language_detector import detect_language

# Dynamic Import Wrapper matching decision gate orchestration layouts
_LAYER3_CALLBACK_ROUTER = None
SESSION_TELEMETRY = {}

# ─── MTPROTO INTERCEPTION LOGIC ──────────────────────────────────────────────

def resolve_telethon_session_path(session_name: str) -> str:
    session_dir = os.getenv("TELETHON_SESSION_DIR")
    if session_dir:
        os.makedirs(session_dir, exist_ok=True)
        return os.path.join(session_dir, session_name)
    return session_name


def start_telegram_ingress_node(api_id: int, api_hash: str, layer3_router_func, session_name: str = "honeypot_user"):
    """
    Initializes and starts the persistent background client listener.
    """
    global _LAYER3_CALLBACK_ROUTER
    _LAYER3_CALLBACK_ROUTER = layer3_router_func

    session_path = resolve_telethon_session_path(session_name)
    client = TelegramClient(session_path, api_id, api_hash)

    @client.on(events.NewMessage(incoming=True, func=lambda e: e.is_private))
    async def auto_intercept_handler(event):
        sender = await event.get_sender()
        if not event.raw_text or not sender:
            return

        scammer_phone = getattr(sender, "phone", None)  # 🟢 NEW

        # Skip automated interaction if the user themselves sent the message
        if event.is_reply and getattr(sender, 'is_self', False):
            return

        scammer_id = str(event.sender_id)
        raw_text = event.raw_text
        provided_time = time.time()

        # Track multi-turn metadata metrics seamlessly
        if scammer_id not in SESSION_TELEMETRY:
            SESSION_TELEMETRY[scammer_id] = {
                "turns": 0,
                "last_message_time": provided_time,
                "detected_script": "eng_Latn"
            }

        session = SESSION_TELEMETRY[scammer_id]
        session["turns"] += 1
        time_gap = provided_time - session["last_message_time"]
        session["last_message_time"] = provided_time

        print(f"\n📥 [AUTOMATED INTERCEPT] From user {scammer_id}: '{raw_text[:50]}...'")

        # 1. PERIMETER TRANSLATION: Detect and Normalize text to English
        try:
            language_info = detect_language(raw_text)
            session["detected_script"] = language_info["script_tag"]
            normalized_english_text = translate_to_english(raw_text, src_lang=language_info["script_tag"])
        except Exception as e:
            print(f"⚠️ [MOCK FALLBACK] Language detection skipped: {e}")
            normalized_english_text = raw_text

        # 2. SIGNAL ANALYSIS (Layer 2)
        ml_signals = run_layer2_engine(normalized_english_text)

        # 3. PIPELINE TELEMETRY ASSEMBLY
        raw_telemetry_packet = {
            "user_id": scammer_id,
            "text": normalized_english_text,
            "turns": session["turns"],
            "last_delta_t": round(time_gap, 2),
            "ml_signals": ml_signals,
            "phone_number": scammer_phone   # 🟢 NEW
        }

        # 4. DECISION GATE ROUTING (Layer 3 & 4 Graph)
        if _LAYER3_CALLBACK_ROUTER:
            # Send continuous "typing..." action state down the socket while LLM processes
            async with client.action(event.chat_id, 'typing'):
                english_reply = await _LAYER3_CALLBACK_ROUTER(raw_telemetry_packet)

            if not english_reply or "[Ingress Log]" in str(english_reply) or str(english_reply).strip() == "":
                print(f"🤫 [SYSTEM] Message evaluated as legitimate baseline. Suppressing agent intervention.")
                return

            # Re-localize output back into the scammer's native dialect
            try:
                final_reply = local_english_to_indic(str(english_reply), session["detected_script"])
            except Exception:
                final_reply = str(english_reply)

            # 5. MITIGATION ENFORCEMENT
            print(f"📡 [COUNTER-ATTACK VECTOR] Deploying honeypot reply: '{final_reply}'")

            # 🟢 FIXED: Correctly serialize the InputFolderPeer payload for Telethon's layout schema
            try:
                from telethon.types import InputFolderPeer
                await client(functions.folders.EditPeerFoldersRequest(
                    folder_peers=[
                        InputFolderPeer(peer=await event.get_input_chat(), folder_id=1)  # 1 targeting 'Archived Chats'
                    ]
                ))
                print(f"📁 [ISOLATION CONTEXT]: Thread context archived successfully.")
            except Exception as e:
                print(f"⚠️ Chat archiving failed: {e}")

            # Send the automated response string directly back to the scammer
            await event.reply(final_reply)

    print("🚀 [CLIENT BACKGROUND DAEMON] Persistent background account surveillance engine online.")
    client.start()
    client.run_until_disconnected()
