"""
real_time_call.py  —  Hardened Ingress Layer: WebSocket VoIP Gateway (Local AI4Bharat Setup)
========================================================================================
Middleware perimeter using local IndicTrans2 weights to enforce standard English parsing 
downstream across Layers 2-6 while translating replies back to regional scripts.
"""

import os
import json
import uuid
import datetime
from pathlib import Path
import torch
from transformers import AutoModelForSeq2SeqLM, AutoTokenizer
from IndicTransToolkit import IndicProcessor
from fastapi import FastAPI, WebSocket, WebSocketDisconnect

import sys
CURRENT_DIR = os.path.dirname(os.path.abspath(__file__))
ROOT_DIR = os.path.abspath(os.path.join(CURRENT_DIR, "..", ".."))
from decision_gate.router import evaluate_layer3_rules
from layer4_agent.app.orchestrator.persona_manager import get_boot_selected_persona

app = FastAPI(title="Honeypot Multilingual Ingress Perimeter Gate")

# ─── INITIALIZE LOCAL AI4BHARAT CORE MODELS ─────────────────────────────────

DEVICE = "cuda" if torch.cuda.is_available() else "cpu"
print(f"⏳ Loading Local AI4Bharat IndicTrans2 Engines on engine target: {DEVICE.upper()}...")

INDIC_EN_MODEL_NAME = "ai4bharat/indictrans2-indic-en-dist-200M"
indic_en_tokenizer = AutoTokenizer.from_pretrained(INDIC_EN_MODEL_NAME, trust_remote_code=True)
indic_en_model = AutoModelForSeq2SeqLM.from_pretrained(INDIC_EN_MODEL_NAME, trust_remote_code=True).to(DEVICE)

EN_INDIC_MODEL_NAME = "ai4bharat/indictrans2-en-indic-dist-200M"
en_indic_tokenizer = AutoTokenizer.from_pretrained(EN_INDIC_MODEL_NAME, trust_remote_code=True)
en_indic_model = AutoModelForSeq2SeqLM.from_pretrained(EN_INDIC_MODEL_NAME, trust_remote_code=True).to(DEVICE)

indic_processor = IndicProcessor(inference=True)
print("✅ AI4Bharat Local Middleware Operational.")

LANGUAGE_TAG_MAP = {
    "hi": "hin_Deva",
    "bn": "ben_Beng",
    "ta": "tam_Taml",
    "en": "eng_Latn"
}

# ─── TRANSLATION UTILITY WORKERS ──────────────────────────────────────────────

def local_indic_to_english(text: str, src_lang: str) -> str:
    """Translates incoming regional script tokens into clean English text strings."""
    if src_lang == "eng_Latn":
        return text
    try:
        preprocessed = indic_processor.preprocess_batch([text], src_lang=src_lang, tgt_lang="eng_Latn", is_translate=True)
        inputs = indic_en_tokenizer(preprocessed, src=True, return_tensors="pt", padding=True).to(DEVICE)

        with torch.no_grad():
            outputs = indic_en_model.generate(**inputs, num_beams=3, max_length=256)

        decoded = indic_en_tokenizer.batch_decode(outputs, skip_special_tokens=True)
        postprocessed = indic_processor.postprocess_batch(decoded, lang="eng_Latn")
        return postprocessed[0]
    except Exception as e:
        print(f"⚠️ [AI4Bharat Inbound Error]: {e}")
        return text

def local_english_to_indic(text: str, tgt_lang: str) -> str:
    """Translates the downstream character response back to the target script choice."""
    if tgt_lang == "eng_Latn":
        return text
    try:
        preprocessed = indic_processor.preprocess_batch([text], src_lang="eng_Latn", tgt_lang=tgt_lang, is_translate=True)
        inputs = en_indic_tokenizer(preprocessed, src=True, return_tensors="pt", padding=True).to(DEVICE)

        with torch.no_grad():
            outputs = en_indic_model.generate(**inputs, num_beams=3, max_length=256)

        decoded = en_indic_tokenizer.batch_decode(outputs, skip_special_tokens=True)
        postprocessed = indic_processor.postprocess_batch(decoded, lang=tgt_lang)
        return postprocessed[0]
    except Exception as e:
        print(f"⚠️ [AI4Bharat Outbound Error]: {e}")
        return text

class SessionState:
    def __init__(self, session_id: str, channel: str = "websocket_voip"):
        self.session_id = session_id
        self.channel = channel
        self.start_time = datetime.datetime.utcnow().isoformat()
        self.turns = []
        self.suspicion_score = 0.0
        self.target_language_tag = "eng_Latn"

    def add_turn(self, speaker: str, text: str, language: str):
        self.turns.append({
            "turn_index": len(self.turns),
            "timestamp": datetime.datetime.utcnow().isoformat(),
            "speaker": speaker,
            "text": text,
            "language": language,
            "suspicion_score": self.suspicion_score
        })

    def save(self) -> dict:
        payload = {
            "session_id": self.session_id,
            "channel": self.channel,
            "start_time": self.start_time,
            "end_time": datetime.datetime.utcnow().isoformat(),
            "turn_count": len(self.turns),
            "suspicion_score": self.suspicion_score,
            "turns": self.turns,
        }
        path = Path(f"ingress_metadata_{self.session_id[:8]}.json")
        path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        return payload

_sessions: dict[str, SessionState] = {}

@app.websocket("/stream/voice-call")
async def websocket_endpoint(websocket: WebSocket):
    await websocket.accept()

    session_id = str(uuid.uuid4())
    session = SessionState(session_id)
    _sessions[session_id] = session

    active_persona = get_boot_selected_persona()
    print(f"\n📞 [{session_id[:8]}] VoIP Stream Connected. Boot Baseline Persona Armed: {active_persona}")

    await websocket.send_text(json.dumps({
        "event": "call_started",
        "session_id": session_id,
        "message": f"Connected to Local AI4Bharat Ingress Gateway. Active Baseline: {active_persona}",
    }))

    try:
        while True:
            raw_data = await websocket.receive_text()
            data = json.loads(raw_data)
            event = data.get("event", "")

            if event == "transcription":
                scammer_text = data.get("text", "").strip()
                lang_code = data.get("language", "en").lower()

                src_lang_tag = LANGUAGE_TAG_MAP.get(lang_code, "eng_Latn")
                session.target_language_tag = src_lang_tag

                if not scammer_text:
                    continue

                print(f"  [{session_id[:8]}] 🗣️  [Scammer Script - {src_lang_tag}]: {scammer_text}")
                session.add_turn("scammer", scammer_text, lang_code)

                # Step 1: Normalize input script text to pure English via local model weights
                english_scammer_payload = local_indic_to_english(scammer_text, src_lang_tag)
                print(f"  └─ 🛡️  [AI4Bharat Normalized Inbound]: {english_scammer_payload}")

                # Step 2: Assemble internal payload dictionary packet
                raw_telemetry_packet = {
                    "user_id": session_id,
                    "text": english_scammer_payload,
                    "turns": (len(session.turns) // 2) + 1,
                    "ml_signals": {
                        "scam_probability": session.suspicion_score,
                        "manipulation_strategy": "unknown"
                    }
                }

                # Step 3: Call Layer 3 Router to evaluate parameters and cascade into Layer 4
                english_agent_reply = await evaluate_layer3_rules(raw_telemetry_packet)

                # Step 4: Convert verified character text reply back into regional script form
                localized_reply = local_english_to_indic(english_agent_reply, session.target_language_tag)
                print(f"  [{session_id[:8]}] 🤖  [Outbound Response Localized]: {localized_reply}")

                session.add_turn("agent", localized_reply, lang_code)

                await websocket.send_text(json.dumps({
                    "event": "response",
                    "session_id": session_id,
                    "turn_index": len(session.turns) - 1,
                    "text": localized_reply,
                    "language": lang_code,
                }))

            elif event == "suspicion_update":
                session.suspicion_score = float(data.get("score", 0.0))
                print(f"  [{session_id[:8]}] 🚨 Suspicion Synchronized → {session.suspicion_score:.2f}")

            elif event == "end_call":
                payload = session.save()
                await websocket.send_text(json.dumps({"event": "call_ended", "metadata": payload}))
                break

    except WebSocketDisconnect:
        print(f"  [{session_id[:8]}] 📴 Stream connection dropped by host.")
        session.save()
    finally:
        _sessions.pop(session_id, None)

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)