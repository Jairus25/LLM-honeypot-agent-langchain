"""Layer 3 routing policy. A routing score is separate from the stored model score."""
import re
from ml_model.chat_text import normalize

_REQUEST = re.compile(
    r"\b(?:give|gimme|share|send|tell|provide|forward|disclose|confirm|need|require)"
    r"(?: (?:me|us))? (?:your|ur) "
    r"(?:(?:bank|atm|debit|credit|card|upi|transaction|security) ){0,3}"
    r"(?:pin|otp|cvv|password|one time password)\b"
)
_TAMIL_REQUEST = re.compile(
    r"\b(?:otp|cvv|password|(?:atm|bank|upi|card) pin)"
    r"(?: (?:ah|a|enaku|enakku|inga|please|ipove|now)){0,3} "
    r"(?:tell|sollu|sollunga|kodunga|send|anuppu|share pannunga)\b"
)
_CAUTION = re.compile(
    r"\b(?:never|not|dont|don t|shouldn t|mustn t|wouldn t|avoid|beware|"
    r"warning|scammers?|fraudsters?|asked|example|reported|refuse|won t|"
    r"vendam|venam|koodathu|koodadhu|pannatheenga|pannathinga|sollatheenga|kudukkatha|"
    r"anyone|anybody|nobody|no one|should i|can i|if someone)\b"
)
_NON_SECRET = re.compile(r"^(?: reset| change| reminder| help| status| recovery| policy| instructions)\b")


def direct_secret_request(text: str) -> bool:
    """Narrow English and Tanglish rule for requests to disclose a financial or login secret."""
    normalized = normalize(text)
    for sentence in re.split(r"[.!?;\n]+", normalized):
        words = re.sub(r"[^a-z0-9]+", " ", sentence).strip()
        if _CAUTION.search(words):
            continue
        if _TAMIL_REQUEST.search(words):
            return True
        for match in _REQUEST.finditer(words):
            if _NON_SECRET.match(words[match.end():]):
                continue
            # A bare PIN can refer to a location or a postal code.
            if match.group().endswith(" pin") and not re.search(
                r"\b(?:atm|bank|card|upi|credit|debit|payment|transaction)\b", words
            ):
                continue
            return True
    return False


def compute_force_graph_score(turns: int, p_scam_computed: float, text: str = "") -> float:
    """Apply the normal gate except for explicit requests for private credentials."""
    if direct_secret_request(text):
        print("[Layer 3] Direct credential request detected. Using safe refusal.")
        return max(0.70, p_scam_computed)
    if turns <= 1 and p_scam_computed < 0.70:
        return 0.15
    elif p_scam_computed >= 0.35:
        return 0.95
    return p_scam_computed
