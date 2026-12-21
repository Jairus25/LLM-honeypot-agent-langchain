# layer4_agent/app/memory/short_term.py
from datetime import datetime
from layer4_agent.app.memory.sqlite_store import save_turn, get_conversation, upsert_conversation


class ShortTermMemory:
    def __init__(self, session_id: str, channel: str = "telegram", phone_number: str = None):
        self.session_id = session_id
        self.channel = channel
        self.phone_number = phone_number
        self.turns = []
        self.turn_counter = 0
        existing = get_conversation(session_id)
        self.turn_counter = max((t["turn_number"] for t in existing), default=0)

        upsert_conversation(session_id=session_id, phone_number=phone_number, channel=channel)

    def add_turn(self, sender: str, message: str, p_scam: float = 0.0, original_text=None, detected_language=None):
        self.turn_counter += 1
        turn = {
            "turn_number": self.turn_counter,
            "sender": sender,
            "message": message,
            "timestamp": datetime.now().isoformat(),
            "p_scam": p_scam,
            "channel": self.channel,
            "phone_number": self.phone_number
        }
        self.turns.append(turn)
        save_turn(
            session_id=self.session_id,
            turn_number=self.turn_counter,
            sender=sender,
            message=message,
            p_scam=p_scam,
            channel=self.channel,
            phone_number=self.phone_number, original_text=original_text, detected_language=detected_language
        )
        print(f"[ShortTermMemory]: Turn {self.turn_counter} saved — {sender}: {message[:40]}...")

    def get_all_turns(self) -> list:
        return self.turns

    def get_last_n_turns(self, n: int) -> list:
        return self.turns[-n:]

    def clear(self):
        self.turns = []
        self.turn_counter = 0

    def get_turn_count(self) -> int:
        return self.turn_counter
