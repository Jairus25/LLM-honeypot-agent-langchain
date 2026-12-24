"""Shared, deterministic chat normalization. Original evidence stays untouched."""
import re
import unicodedata

_ALIASES = {
    "u": "you", "ur": "your", "yr": "your", "pls": "please", "plz": "please",
    "gimme": "give me", "snd": "send", "shre": "share", "asap": "urgently",
    "ac": "account", "acc": "account", "acct": "account", "accnt": "account",
    "bnk": "bank", "passwrd": "password", "pinn": "pin", "otpp": "otp",
    "kycc": "kyc", "verfy": "verify", "nw": "now", "fr": "for",
    "anupunga": "send", "anupu": "anuppu",
    "panunga": "pannunga", "kudunga": "kodunga", "solunga": "sollunga",
    "ippo": "now", "udane": "immediately", "unga": "your",
    "sollunga": "tell", "anuppunga": "send", "kattunga": "pay",
    "yaarukum": "anyone", "yaarkum": "anyone", "pannadhinga": "never",
}


def normalize(text):
    text = unicodedata.normalize("NFKC", text).casefold().replace("’", "'")
    text = re.sub(r"([a-z])\1{2,}", r"\1", text)
    text = re.sub(r"\b(o[. -]?t[. -]?p|c[. -]?v[. -]?v|p[. -]?i[. -]?n)\b",
                  lambda m: re.sub("[^a-z]", "", m[0]), text)
    return " ".join(re.sub(r"[a-z]+", lambda m: _ALIASES.get(m[0], m[0]), text).split())
