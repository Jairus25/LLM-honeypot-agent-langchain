# layer7-dashboard/crypto_utils.py
import os
from cryptography.fernet import Fernet

_KEY = os.getenv("CREDENTIAL_ENCRYPTION_KEY")
if not _KEY:
    raise ValueError(
        "CREDENTIAL_ENCRYPTION_KEY missing from .env. Generate one with:\n"
        "  python -c \"from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())\"\n"
        "and paste it into your root .env — losing this key makes every stored "
        "api_hash permanently undecryptable."
    )
_fernet = Fernet(_KEY.encode())

def encrypt_secret(plaintext: str) -> str:
    return _fernet.encrypt(plaintext.encode()).decode()

def decrypt_secret(ciphertext: str) -> str:
    return _fernet.decrypt(ciphertext.encode()).decode()