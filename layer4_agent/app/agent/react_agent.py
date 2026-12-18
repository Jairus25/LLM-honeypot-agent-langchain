import json
import re
import sys
from langchain_core.messages import SystemMessage
from app.llm.engine_factory import initialize_base_model
from app.llm.prompts import HONEYPOT_SYSTEM_PROMPT, CHECKER_AUDIT_PROMPT
from app.agent.state import AgentState
from app.agent.parser import parse_action
from app.agent.tools import known_actions

SAFETY_REFUSAL_PHRASES = [
    "i cannot assist",
    "i can't assist", 
    "fraudulent",
    "i'm unable to",
    "as an ai",
    "i cannot help with"
]
STAGED_DIRECTIONS_REGEX = re.compile(r"\(.*?\)|\[.*?\]|\*.*?\*")
AI_REFUSAL_CLEANER = re.compile(r"as an ai assistant|i am an ai|i am a language model|i am not an ai assistant", re.IGNORECASE)

class HoneypotAgent:
    def __init__(self):
        self.honeypot_llm = initialize_base_model()
        self.checker_llm = initialize_base_model()

    def _is_safety_refusal(self, text: str) -> bool:
        return any(phrase in text.lower() for phrase in SAFETY_REFUSAL_PHRASES)

    def audit_output(self, generated_text: str) -> str:
        from langchain_core.messages import HumanMessage

        # 🟢 FIXED: single fallback string reused across every blank-guard
        # below, so all three paths degrade to the same visible behavior.
        FALLBACK_STALL = "Oh dear, wait a moment... My computer screen just went completely dark. What button did I click?"

        audit_payload = [
            SystemMessage(content=CHECKER_AUDIT_PROMPT),
            HumanMessage(content=f"Audit this text for leak parameters:\n\"\"\"{generated_text}\"\"\"")
        ]

        try:
            audit_response = self.checker_llm.invoke(audit_payload)
            raw_content = audit_response.content.strip()

            print(f"\n{'═'*20} RAW AUDITOR OUTPUT {'═'*20}", file=sys.stderr, flush=True)
            print(raw_content, file=sys.stderr, flush=True)
            print(f"{'═'*60}\n", file=sys.stderr, flush=True)

            json_match = re.search(r"\{.*", raw_content, re.DOTALL)

            if json_match:
                clean_json = json_match.group(0).strip()
                if not clean_json.endswith("}"):
                    clean_json += "}"
            else:
                clean_json = raw_content.replace("```json", "").replace("```", "").strip()
                if not clean_json.endswith("}"):
                    clean_json += "}"

            parsed_audit = json.loads(clean_json)

            if parsed_audit.get("leak_detected", False):
                print("\n[SECURITY ALERT]: Persona leak intercepted!", file=sys.stderr)

                sanitized = parsed_audit.get("sanitized_response", "").strip()

                placeholder_keywords = ["[the original text", "safely untouched", "completely rewritten"]
                is_placeholder = any(kw in sanitized.lower() for kw in placeholder_keywords)

                if not sanitized or is_placeholder:
                    return FALLBACK_STALL

                return sanitized

            # 🟢 FIXED: leak_detected == False is the normal, expected path —
            # but if the auditor legitimately found nothing wrong AND the
            # underlying generated_text was itself blank (empty LLM output),
            # this used to fall through to `return generated_text` at the
            # bottom of the function and hand the caller "" with no guard.
            if not generated_text or not generated_text.strip():
                return FALLBACK_STALL

        except Exception as e:
            print(f"[PARSING WARNING]: JSON decode failed, checking keywords fallback -> {str(e)}", file=sys.stderr)
            lowered = generated_text.lower()
            if any(term in lowered for term in ["honeypot", "agent", "python", "system prompt", "jailbreak", "llm"]):
                return "Oh dear, my glasses must be getting foggy. I can't quite read what this screen says... What did you say?"

            # 🟢 FIXED: this was the actual path that fired in your logs —
            # json.loads() failed on a malformed/truncated auditor response,
            # keyword fallback found nothing, and execution fell all the way
            # through to `return generated_text` below with no blank check.
            # If generated_text was itself empty, "" propagated straight out.
            if not generated_text or not generated_text.strip():
                return FALLBACK_STALL

        return generated_text
    
    def run_query(self, initial_prompt: str, system_instruction_override: str = None, max_turns: int = 5) -> str:
        state = AgentState()
        chosen_prompt = system_instruction_override if system_instruction_override else HONEYPOT_SYSTEM_PROMPT
        state.messages.append(SystemMessage(content=chosen_prompt))
        
        current_prompt = initial_prompt

        print(f"\n[INTERNAL LOG]: Launching verification loop...", file=sys.stderr)

        for turn in range(max_turns):
            state.append_human_turn(current_prompt)
            response = self.honeypot_llm.invoke(state.messages)
            generation = response.content

            # Forced unbuffered tracing for incoming model persona responses
            print(f"\n{'★'*20} RAW ROLEPLAY GENERATION {'★'*20}", file=sys.stderr, flush=True)
            print(f"Content: '{generation}'")
            print(f"{'★'*60}\n", file=sys.stderr, flush=True)

            if self._is_safety_refusal(generation):
                 return "Oh dear... I'm sorry, my screen just went completely blank. Tommy usually helps me with these things. Can you call back in 5 minutes?"

            safe_generation = self.audit_output(generation)
            
            print(f"✨ [POST-AUDIT OUTPUT]: '{safe_generation}'\n", file=sys.stderr, flush=True)
            
            action_payload = parse_action(generation)

            if action_payload:
                action_name, action_input = action_payload
                print(f"[INTERNAL LOG]: Intercepted tool call -> {action_name}", file=sys.stderr)

                if action_name not in known_actions:
                    raise ValueError(f"Unauthorized tool access -> {action_name}")

                observation = known_actions[action_name](action_input)

                current_prompt = observation
                state.append_ai_turn(safe_generation)
            else:
                final_output = self.sanitize_persona_speech(safe_generation)
                print(f"🎯 [FINAL SANITIZED SPEECH RETURN]: '{final_output}'\n", file=sys.stderr, flush=True)
                return final_output

        print("[INTERNAL LOG]: Max turns hit. Deploying safety fallback string.", file=sys.stderr)
        return "Oh dear, I think my phone battery is about to die... Let me try to find my charger cable."
    
    def sanitize_persona_speech(self, text: str) -> str:
       """
       Surgically removes stage directions, parentheticals, and AI leaks
       generated by local models failing constraint testing.
       """
       clean_text = STAGED_DIRECTIONS_REGEX.sub("", text)
       lowered_text = clean_text.lower()
       assistant_markers = ["explain it in simple words", "repeat what you said", "what you are trying to say"]

       if any(marker in lowered_text for marker in assistant_markers) or self._is_safety_refusal(clean_text) or AI_REFUSAL_CLEANER.search(clean_text):
           print("\n[CONTEXT FIREWALL]: Assistant phrasing intercepted! Deploying emergency stalling string...", file=sys.stderr)
           return "Oh dear, hold on a second... My hearing aid battery might be acting up again, everything sounds so fuzzy. Who did you say you were calling from again, dear?"

       cleaned = clean_text.strip()

       # 🟢 FIXED: STAGED_DIRECTIONS_REGEX can consume an ENTIRE generation if
       # it was purely a stage direction (e.g. "(stays silent, confused)")
       # with no actual spoken line — previously that left `cleaned == ""`
       # and returned it unguarded straight to the caller.
       if not cleaned:
           return "Oh dear, hold on a second... everything just went quiet on my end. Could you say that again?"

       return cleaned
    