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
from ingress_layer.utils.language_detector import detect_language, LANGUAGE_MAP
from layer4_agent.app.memory.sqlite_store import record_incoming, update_incoming
from learning import examples, nearest, adapt


# ─── MTPROTO INTERCEPTION LOGIC ──────────────────────────────────────────────

def resolve_telethon_session_path(session_name: str) -> str:
    session_dir = os.getenv("TELETHON_SESSION_DIR")
    if session_dir:
        os.makedirs(session_dir, exist_ok=True)
        return os.path.join(session_dir, session_name)
    return session_name


def start_telegram_ingress_node(api_id: int, api_hash: str, layer3_router_func, session_name: str = "honeypot_user", owner_id=None, control=None):
    """
    Initializes and starts the persistent background client listener.
    """
    SESSION_TELEMETRY = {}

    session_path = resolve_telethon_session_path(session_name)
    client = TelegramClient(session_path, api_id, api_hash, sequential_updates=True)

    def active():
        return control is None or (control.ready.is_set() and not control.stop.is_set())

    @client.on(events.NewMessage(incoming=True, func=lambda e: e.is_private))
    async def auto_intercept_handler(event):
        if not active():
            return
        choice = control.persona if control else "auto"
        if not event.raw_text or not event.raw_text.strip() or event.sender_id is None:
            return

        # A hidden phone number or missing cached sender must not drop a private message.
        sender = event.sender
        scammer_phone = getattr(sender, "phone", None)

        # Skip automated interaction if the user themselves sent the message
        if event.is_reply and getattr(sender, 'is_self', False):
            return

        scammer_id = str(event.sender_id)
        raw_text = event.raw_text
        session_id = f"tg:{owner_id}:{scammer_id}" if owner_id is not None else scammer_id
        turn_id = record_incoming(session_id, raw_text, scammer_phone)
        provided_time = time.time()

        # Track multi-turn metadata metrics seamlessly
        if scammer_id not in SESSION_TELEMETRY:
            SESSION_TELEMETRY[scammer_id] = {
                "turns": 0,
                "last_message_time": provided_time
            }

        session = SESSION_TELEMETRY[scammer_id]
        session["turns"] += 1
        time_gap = provided_time - session["last_message_time"]
        session["last_message_time"] = provided_time

        print(f"[AUTOMATED INTERCEPT] Incoming turn {turn_id} saved")

        prediction = "unknown"
        # 1. PERIMETER TRANSLATION: Detect and Normalize text to English
        try:
            language_info = detect_language(raw_text)
            rows = examples(owner_id)
            prediction = language_info["prediction"]
            if prediction in LANGUAGE_MAP:
                prediction = nearest(rows,raw_text,"reviewed_language") or prediction
            script = LANGUAGE_MAP.get(prediction,language_info["script_tag"])
            normalized_english_text = await asyncio.to_thread(translate_to_english,raw_text,script)
        except Exception as e:
            print(f"[Layer 1] Normalization failed. Reply withheld. {e}")
            update_incoming(session_id, turn_id, raw_text, f"{prediction} (translation failed, no reply)")
            session["turns"] -= 1
            return

        if not active():
            return
        try:
            ml_signals = adapt(run_layer2_engine(normalized_english_text), rows, normalized_english_text)
        except Exception as exc:
            update_incoming(session_id, turn_id, normalized_english_text, f"{prediction} (scoring failed, no reply)")
            print(f"[Layer 2] Scoring failed ({type(exc).__name__}), incoming message retained.")
            session["turns"] -= 1
            return
        if not update_incoming(session_id, turn_id, normalized_english_text, prediction,
                               ml_signals["scam_probability"]):
            return  # History was cleared while this message was being processed.

        # 3. PIPELINE TELEMETRY ASSEMBLY
        raw_telemetry_packet = {
            "user_id": scammer_id,
            "incoming_id": turn_id,
            "persona_choice": choice,
            "text": normalized_english_text,
            "original_text": raw_text,
            "detected_language": prediction,
            "turns": session["turns"],
            "last_delta_t": round(time_gap, 2),
            "ml_signals": ml_signals,
            "phone_number": scammer_phone   # 🟢 NEW
        }

        # 4. DECISION GATE ROUTING (Layer 3 & 4 Graph)
        if layer3_router_func:
            # Send continuous "typing..." action state down the socket while LLM processes
            async with client.action(event.chat_id, 'typing'):
                draft = await layer3_router_func(raw_telemetry_packet)
                english_reply = draft.text if draft else ""

            if not active():
                return
            if not english_reply or "[Ingress Log]" in str(english_reply) or str(english_reply).strip() == "":
                print(f"🤫 [SYSTEM] Message evaluated as legitimate baseline. Suppressing agent intervention.")
                return

            # Keep the original writing style even when normalization used a native script tag.
            try:
                style = "tanglish" if prediction == "tanglish" else script
                final_reply = await asyncio.to_thread(local_english_to_indic, str(english_reply), style)
            except Exception as e:
                print(f"[Layer 1] Reply translation failed. Reply withheld. {e}")
                return

            if not active():
                return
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
            if not active():
                return
            try:
                await event.reply(final_reply)
            except Exception as exc:
                print(f"[Telegram] Send failed ({type(exc).__name__})")
                raise
            print(f"[Telegram] Send accepted, style={style}, words={len(final_reply.split())}")
            await asyncio.to_thread(draft.on_sent, final_reply)

    if control is None:
        client.start()
        client.run_until_disconnected()
    else:
        from engine_control import supervise
        asyncio.get_event_loop().run_until_complete(supervise(client, control))
