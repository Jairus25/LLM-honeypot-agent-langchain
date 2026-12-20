"""
live_voice_test.py  —  Ingress Layer: Local Voice Call Simulator
================================================================
Stack:
  STT  : faster-whisper (GPU) — auto language detection for EN/HI/TA/BN
  LLM  : Ollama qwen2.5:3b   — elderly confused persona, conversation memory
  TTS  : Indic Parler-TTS    — native EN/HI/TA/BN voices (GPU)
  Audio: sounddevice + soundfile

Install:
  pip install faster-whisper sounddevice soundfile numpy ollama scipy
  pip install git+https://github.com/huggingface/parler-tts.git
  pip install transformers torch

Usage:
  python live_voice_test.py
  Say "hang up" or "goodbye" to end the call.
"""

import time
import json
import uuid
import datetime
import threading
import numpy as np
import sounddevice as sd
import soundfile as sf
import scipy.signal
import io
import torch
import ollama

from faster_whisper import WhisperModel
from parler_tts import ParlerTTSForConditionalGeneration
from transformers import AutoTokenizer

# ─────────────────────────── CONFIG ───────────────────────────────────────────

OLLAMA_MODEL       = "qwen2.5:3b"
WHISPER_MODEL_SIZE = "medium"          # "large-v3" if you have ≥16GB VRAM
SAMPLE_RATE        = 16_000            # Whisper expects 16kHz
RECORD_SECONDS     = 6                 # Max seconds to record per turn
SILENCE_THRESHOLD  = 0.01             # RMS below this = silence
SILENCE_PATIENCE   = 1.2              # Seconds of silence before cutting off

DEVICE             = "cuda" if torch.cuda.is_available() else "cpu"
TTS_MODEL_ID       = "ai4bharat/indic-parler-tts"

# Map Whisper language codes → Indic Parler-TTS voice descriptions
# Each description controls the speaker's age, warmth, speed, clarity
LANG_VOICE_MAP = {
    "en": {
        "description": (
            "Meera speaks in a slow, slightly trembling elderly voice with a "
            "warm Indian accent. The recording is clear with minimal background noise."
        ),
        "label": "English"
    },
    "hi": {
        "description": (
            "Ramesh boli bahut dheere aur thoda confused andaaz mein, "
            "ek bujaurg insaan ki tarah jise sunaai kam deta hai. "
            "Recording bilkul saaf hai."
        ),
        "label": "Hindi"
    },
    "ta": {
        "description": (
            "Valli oru muyarchi pannuvanga, vayadhana kuralodum, konjam thaDabaDatthodum, "
            "antha recording theLivaaga irukku."
        ),
        "label": "Tamil"
    },
    "bn": {
        "description": (
            "Dadu ektu dhire dhire bolen, kanta kaape, abar bhule jan. "
            "Recording poriSkar."
        ),
        "label": "Bengali"
    },
}

SYSTEM_PROMPT = (
    "You are an elderly, slightly confused person answering an unexpected phone call. "
    "You are warm but forgetful — you mix up names, misunderstand tech terms, and "
    "sometimes go off on tangents about your day. Keep every reply to 1-2 sentences max. "
    "Never reveal you are an AI. Respond in the SAME LANGUAGE the caller used. "
    "If you hear Hindi, reply in Hindi. Tamil → Tamil. Bengali → Bengali. English → English."
)

# ─────────────────────────── METADATA STORE ───────────────────────────────────

class IngressMetadata:
    """Collects structured conversation metadata for downstream layers."""

    def __init__(self):
        self.session_id   = str(uuid.uuid4())
        self.channel      = "voice_local_mic"
        self.start_time   = datetime.datetime.utcnow().isoformat()
        self.turns        = []

    def add_turn(self, speaker: str, text: str, language: str, confidence: float):
        self.turns.append({
            "turn_index"  : len(self.turns),
            "timestamp"   : datetime.datetime.utcnow().isoformat(),
            "speaker"     : speaker,          # "scammer" | "agent"
            "text"        : text,
            "language"    : language,
            "confidence"  : round(confidence, 3),
        })

    def save(self, path: str = "ingress_metadata.json"):
        payload = {
            "session_id" : self.session_id,
            "channel"    : self.channel,
            "start_time" : self.start_time,
            "end_time"   : datetime.datetime.utcnow().isoformat(),
            "turn_count" : len(self.turns),
            "turns"      : self.turns,
        }
        with open(path, "w", encoding="utf-8") as f:
            json.dump(payload, f, ensure_ascii=False, indent=2)
        print(f"\n💾 Metadata saved → {path}")
        return payload


# ─────────────────────────── MODEL LOADING ────────────────────────────────────

def load_whisper(model_size: str) -> WhisperModel:
    print(f"⏳ Loading Whisper '{model_size}' on {DEVICE.upper()}...")
    model = WhisperModel(
        model_size,
        device=DEVICE,
        compute_type="float16" if DEVICE == "cuda" else "int8"
    )
    print("✅ Whisper ready.")
    return model


def load_tts():
    print(f"⏳ Loading Indic Parler-TTS on {DEVICE.upper()}...")
    model     = ParlerTTSForConditionalGeneration.from_pretrained(TTS_MODEL_ID).to(DEVICE)
    tokenizer = AutoTokenizer.from_pretrained(TTS_MODEL_ID)
    desc_tok  = AutoTokenizer.from_pretrained(model.config.text_encoder._name_or_path)
    print("✅ TTS ready.")
    return model, tokenizer, desc_tok


# ─────────────────────────── AUDIO HELPERS ────────────────────────────────────

def record_with_vad(max_seconds: int = RECORD_SECONDS) -> np.ndarray:
    """
    Records from mic until either:
      a) SILENCE_PATIENCE seconds of consecutive silence, or
      b) max_seconds total elapsed.
    Returns float32 mono array at SAMPLE_RATE.
    """
    frames        = []
    silent_chunks = 0
    chunk_size    = int(SAMPLE_RATE * 0.1)   # 100ms chunks
    patience_chunks = int(SILENCE_PATIENCE / 0.1)
    max_chunks    = int(max_seconds / 0.1)
    recorded      = 0

    print("🎙️  Recording... (speak now, silence will auto-stop)")

    with sd.InputStream(samplerate=SAMPLE_RATE, channels=1, dtype="float32") as stream:
        while recorded < max_chunks:
            chunk, _ = stream.read(chunk_size)
            chunk    = chunk.flatten()
            frames.append(chunk)
            recorded += 1

            rms = float(np.sqrt(np.mean(chunk ** 2)))
            if rms < SILENCE_THRESHOLD:
                silent_chunks += 1
                if silent_chunks >= patience_chunks and recorded > 5:
                    # At least 0.5s of speech before we allow cutoff
                    break
            else:
                silent_chunks = 0

    audio = np.concatenate(frames)
    return audio


def transcribe(whisper: WhisperModel, audio: np.ndarray) -> tuple[str, str, float]:
    """
    Returns (text, language_code, avg_log_prob_as_confidence).
    Detects language automatically — no need to specify upfront.
    """
    segments, info = whisper.transcribe(
        audio,
        beam_size=5,
        language=None,           # Auto-detect
        vad_filter=True,
        vad_parameters=dict(min_silence_duration_ms=300),
    )
    text = " ".join(seg.text.strip() for seg in segments).strip()
    lang = info.language          # e.g. "hi", "ta", "en", "bn"
    conf = info.language_probability
    return text, lang, conf


def synthesize_and_play(tts_model, tokenizer, desc_tok, text: str, lang: str):
    """Generates speech with the right voice for the detected language, plays it."""
    voice_cfg    = LANG_VOICE_MAP.get(lang, LANG_VOICE_MAP["en"])
    description  = voice_cfg["description"]

    desc_inputs  = desc_tok(description, return_tensors="pt").to(DEVICE)
    prompt_inputs= tokenizer(text, return_tensors="pt").to(DEVICE)

    with torch.no_grad():
        generation = tts_model.generate(
            input_ids            = desc_inputs.input_ids,
            prompt_input_ids     = prompt_inputs.input_ids,
            attention_mask       = desc_inputs.attention_mask,
            prompt_attention_mask= prompt_inputs.attention_mask,
        )

    audio_arr = generation.cpu().numpy().squeeze()
    sr        = tts_model.config.sampling_rate

    # Resample to 44100 for playback if needed
    if sr != 44_100:
        num_samples = int(len(audio_arr) * 44_100 / sr)
        audio_arr   = scipy.signal.resample(audio_arr, num_samples)
        sr          = 44_100

    print(f"🔊 Speaking [{voice_cfg['label']}]: {text}")
    sd.play(audio_arr, samplerate=sr)
    sd.wait()


# ─────────────────────────── LLM CALL ─────────────────────────────────────────

def get_ollama_reply(scammer_text: str, history: list) -> str:
    """Sends full conversation history to Ollama, returns reply, mutates history."""
    history.append({"role": "user", "content": scammer_text})
    try:
        response = ollama.chat(model=OLLAMA_MODEL, messages=history)
        reply    = response["message"]["content"].strip()
    except Exception as e:
        reply = f"Sorry, I can't hear you well... {e}"

    history.append({"role": "assistant", "content": reply})
    return reply


# ─────────────────────────── MAIN LOOP ────────────────────────────────────────

def main():
    print("\n" + "═" * 60)
    print("  🕵️  HONEYPOT VOICE INGRESS — LOCAL CALL SIMULATOR")
    print("═" * 60)

    whisper                    = load_whisper(WHISPER_MODEL_SIZE)
    tts_model, tokenizer, desc_tok = load_tts()
    metadata                   = IngressMetadata()

    conversation_history = [{"role": "system", "content": SYSTEM_PROMPT}]

    # Opening line — plays before any scammer speech
    opening = "Hello? Who is calling please?"
    synthesize_and_play(tts_model, tokenizer, desc_tok, opening, "en")
    metadata.add_turn("agent", opening, "en", 1.0)

    print("\n📞 Call started. Say 'goodbye' or 'hang up' to end.\n")

    while True:
        # ── Step 1: Record scammer speech ──────────────────────────────────
        audio = record_with_vad()

        if len(audio) / SAMPLE_RATE < 0.5:
            print("(Too short — listening again...)")
            continue

        # ── Step 2: Transcribe + detect language ───────────────────────────
        text, lang, conf = transcribe(whisper, audio)

        if not text:
            print("(No speech detected — listening again...)")
            continue

        lang_label = LANG_VOICE_MAP.get(lang, {}).get("label", lang.upper())
        print(f"\n🗣️  [{lang_label} | conf={conf:.2f}] You said: {text}")
        metadata.add_turn("scammer", text, lang, conf)

        # ── Step 3: End call check ─────────────────────────────────────────
        if any(w in text.lower() for w in ["goodbye", "hang up", "bye", "alvida", "poi varen"]):
            farewell = "Oh... alright, goodbye then. Take care!"
            synthesize_and_play(tts_model, tokenizer, desc_tok, farewell, lang)
            metadata.add_turn("agent", farewell, lang, 1.0)
            break

        # ── Step 4: LLM reply ──────────────────────────────────────────────
        reply = get_ollama_reply(text, conversation_history)
        print(f"🤖 AI reply: {reply}")
        metadata.add_turn("agent", reply, lang, 1.0)

        # ── Step 5: Speak reply ────────────────────────────────────────────
        synthesize_and_play(tts_model, tokenizer, desc_tok, reply, lang)

    # ── Save metadata dict for downstream layers ───────────────────────────
    payload = metadata.save("ingress_metadata.json")
    print("\n📋 Session metadata:")
    print(json.dumps(payload, ensure_ascii=False, indent=2))
    print("\n✅ Call ended. Ingress layer complete.")


if __name__ == "__main__":
    main()
