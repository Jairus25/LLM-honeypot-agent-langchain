"""
decision_gate/router.py
-----------------------
Layer 3 Overarching Controller. Unified to manage local LLaMA-3 pipelines.
"""
import os
import sys
import json
from dotenv import load_dotenv
import asyncio
from typing import Callable, NamedTuple

CURRENT_DIR = os.path.dirname(os.path.abspath(__file__))
ROOT_DIR = os.path.abspath(os.path.join(CURRENT_DIR, ".."))

_original_app_module = sys.modules.get('app')
sys.modules['app'] = __import__('layer4_agent.app', fromlist=['*'])

load_dotenv(dotenv_path=os.path.join(ROOT_DIR, ".env"))
# BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN")
# if not BOT_TOKEN:
#     raise ValueError("Critical Error: TELEGRAM_BOT_TOKEN missing from root .env!")
# ──────────────────────────────────────────────────────────────────────────────

# ── Framework Imports ────────────────────────────────────────────────────────
from layer4_agent.shim import layer4_app_namespace
with layer4_app_namespace():
    from ingress_layer.app import start_telegram_ingress_node
    from layer4_agent.app.orchestrator.fsm import compile_orchestrator_graph
    from layer4_agent.app.memory.short_term import ShortTermMemory
    from layer4_agent.app_adapter import execute_layer4_cascade
    from layer4_agent.app.llm.prompts import HONEYPOT_SYSTEM_PROMPT
    from layer4_agent.app.orchestrator.persona_manager import (
        prompt_terminal_persona_selection,
        get_boot_selected_persona,
    )
from layer5_intelligence.extractor import run_extraction
from report_archive import analyze, initialize_archive
from layer4_agent.short_reply import compact_reply
from decision_gate.scoring import compute_force_graph_score, direct_secret_request

if _original_app_module is not None:
    sys.modules['app'] = _original_app_module
else:
    sys.modules.pop('app', None)

HONEYPOT_STATE_MACHINE = compile_orchestrator_graph()

class TelegramDraft(NamedTuple):
    text: str
    on_sent: Callable[[str], None]


async def evaluate_layer3_rules(raw_packet: dict) -> str | TelegramDraft:
    # Keep Telethon responsive to disconnect requests during blocking Ollama calls.
    return await asyncio.to_thread(_process_turn, raw_packet)


def _process_turn(raw_packet):
    stop = raw_packet.get("stop_event")
    if stop and stop.is_set():
        return ""

    user_id = raw_packet["user_id"]
    text_content = raw_packet["text"]
    turns = raw_packet["turns"]
    p_scam_computed = raw_packet["ml_signals"]["scam_probability"]
    tactic = raw_packet["ml_signals"]["manipulation_strategy"]
    phone_number = raw_packet.get("phone_number")  # 🟢 NEW

    print(f"🔍 [LAYER 3 DEBUG] p_scam={p_scam_computed} | turns={turns} | tactic={tactic}")

    memory_manager = ShortTermMemory(session_id=user_id, channel="telegram", phone_number=phone_number)
    incoming_id = raw_packet.get("incoming_id")
    if incoming_id is None:  # Non-Telegram callers still supply an unsaved turn.
        memory_manager.add_turn(sender="scammer", message=text_content, p_scam=p_scam_computed,
                                original_text=raw_packet.get("original_text"),
                                detected_language=raw_packet.get("detected_language"))

    force_graph_score = compute_force_graph_score(turns, p_scam_computed, text_content)

    boot_persona = get_boot_selected_persona()
    tactic_lower = tactic.lower()

    choice = raw_packet.get("persona_choice", "auto")
    if choice != "auto":
        selected_persona = choice
    elif p_scam_computed >= 0.75:
        # Dynamic switching logic
        if any(x in tactic_lower for x in ["tech", "support"]): selected_persona = "Raj"
        elif any(x in tactic_lower for x in ["crypto", "romance", "freelance"]): selected_persona = "Chloe"
        elif any(x in tactic_lower for x in ["investment", "ponzi", "yield"]): selected_persona = "Arthur"
        elif any(x in tactic_lower for x in ["job", "recruiter"]): selected_persona = "Sam"
        elif any(x in tactic_lower for x in ["package", "delivery"]): selected_persona = "Linda"
        elif any(x in tactic_lower for x in ["refund", "amazon", "paypal"]): selected_persona = "Kevin"
        elif any(x in tactic_lower for x in ["lottery", "prize", "winner"]): selected_persona = "Betty"
        elif any(x in tactic_lower for x in ["tax", "irs", "government"]): selected_persona = "David"
        elif any(x in tactic_lower for x in ["charity", "donation"]): selected_persona = "Susan"
        elif any(x in tactic_lower for x in ["extortion", "blackmail"]): selected_persona = "Mark"
        elif any(x in tactic_lower for x in ["family", "emergency"]): selected_persona = "George"
        elif any(x in tactic_lower for x in ["loan", "debt"]): selected_persona = "Jessica"
        elif any(x in tactic_lower for x in ["visa", "immigration"]): selected_persona = "Ali"
        else: selected_persona = boot_persona
    else:
        selected_persona = boot_persona

    # 🟢 FIXED: Removed duplicate 'current_persona' key conflict
    layer4_input_context = {
        "user_id": user_id,
        "message_text": text_content,
        "scam_probability": force_graph_score,
        "system_prompt_template": HONEYPOT_SYSTEM_PROMPT,
        "current_persona": selected_persona,
        "turn_count": turns,
        "strategy_tactic": tactic
    }

    print(f"🔄 [LAYER 3] Dynamic persona set to: '{selected_persona}'. Handing payload to Layer 4 machine...")
    direct = incoming_id is not None and direct_secret_request(text_content)
    if direct:
        # Persist the specific trigger even on the first turn or if delivery fails.
        try:
            _report(user_id, p_scam_computed, credential_turn=incoming_id, persona=selected_persona)
        except Exception as exc:
            print(f"[Layer 5] Turn {incoming_id} report failed ({type(exc).__name__})")
    final_persona_reply = execute_layer4_cascade(HONEYPOT_STATE_MACHINE, layer4_input_context)

    if stop and stop.is_set():
        return ""
    if raw_packet.get("detected_language") in ("eng_Latn", "tanglish"):
        final_persona_reply = compact_reply(final_persona_reply, text_content)

    if not final_persona_reply or "[Ingress Log]" in final_persona_reply:
        return ""

    def save_reply(sent_text):
        memory_manager.add_turn(sender=selected_persona, message=sent_text, p_scam=force_graph_score)
        if not direct and force_graph_score >= 0.70 and turns >= 3:
            _report(user_id, p_scam_computed)

    if incoming_id is not None:
        return TelegramDraft(final_persona_reply, save_reply)
    save_reply(final_persona_reply)
    return final_persona_reply


def _report(user_id, p_scam_computed, **options):
    print(f"\n🕵️‍♂️ [LAYER 5] Extracting Cybersecurity Intelligence Profile...")
    report = run_extraction(session_id=user_id, final_p_scam=p_scam_computed, **options)
    if not report:
        return
    print(f"🛡️ [LAYER 6] Correlating Threat Campaign Profiles...")
    l6_threat_profile = analyze(report.pop("_version"), report)
    if not l6_threat_profile:
        return
    print("👑 [SUCCESS] Threat Profile Completed:")
    print("Threat score", l6_threat_profile["threat_score"], l6_threat_profile["severity"])
    print("="*80)


def run_honeypot_system(interactive: bool = True, api_id: int = None, api_hash: str = None, session_name: str = "honeypot_user", owner_id=None, control=None):
    """
    interactive=True  -> legacy CLI boot (`python router.py`), terminal prompt,
                          reads TELEGRAM_API_ID/HASH from .env.
    interactive=False -> use the authenticated dashboard listener and its live persona.
    """
    if interactive:
        prompt_terminal_persona_selection()
        api_id = os.getenv("TELEGRAM_API_ID")
        api_hash = os.getenv("TELEGRAM_API_HASH")
    else:
        api_id = api_id or os.getenv("TELEGRAM_API_ID")
        api_hash = api_hash or os.getenv("TELEGRAM_API_HASH")

    print("\n🧠 [SYSTEM STATUS] All 6 Layers Unified on Local Engine Machine Framework.")

    if not api_id or not api_hash:
        raise ValueError(
            "Critical Error: Automated account surveillance requires TELEGRAM_API_ID "
            "and TELEGRAM_API_HASH parameters configured via my.telegram.org!"
        )

    print("🚀 Connecting Ingress Handlers to user client account streams...")
    if owner_id is None:
        initialize_archive()

    async def route(packet):
        if owner_id is not None:
            packet = {**packet, "user_id": f"tg:{owner_id}:{packet['user_id']}"}
        if control:
            packet["stop_event"] = control.stop
        return await evaluate_layer3_rules(packet)

    start_telegram_ingress_node(int(api_id), api_hash, route, session_name=session_name,
                                owner_id=owner_id, control=control)


if __name__ == "__main__":
    run_honeypot_system()
