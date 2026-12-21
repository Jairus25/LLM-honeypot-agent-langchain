"""Start the local API with stable, laptop-specific secrets."""
import base64
import json
import os
from pathlib import Path
import secrets
import subprocess


def load_keys(path):
    if not path.exists():
        keys = {
            "JWT_SECRET_KEY": secrets.token_hex(32),
            "CREDENTIAL_ENCRYPTION_KEY": base64.urlsafe_b64encode(secrets.token_bytes(32)).decode(),
        }
        with path.open("x") as stream:
            os.chmod(path, 0o600)
            json.dump(keys, stream)
    return json.loads(path.read_text())


if __name__ == "__main__":
    os.environ.update(load_keys(Path("/data/local-keys.json")))
    subprocess.run(["bash", "docker/init-models.sh"], check=True)
    os.execlp("uvicorn", "uvicorn", "app:app", "--host", "0.0.0.0",
              "--port", "8000", "--app-dir", "/app/layer7-dashboard")
