from pathlib import Path

import joblib

REPO_ROOT = Path(__file__).resolve().parents[2]
MODEL_PATH = REPO_ROOT / "ml_model" / "models" / "language_detector.joblib"
if not MODEL_PATH.is_file():
    raise FileNotFoundError(
        f"Language detector model not found at {MODEL_PATH}. "
        "Run 'python ml_model/train_language_detector.py' from the repository root."
    )

MODEL = joblib.load(MODEL_PATH)

LANGUAGE_MAP = {
    "eng_Latn": "eng_Latn",
    "banglish": "ben_Beng",
    "hinglish": "hin_Deva",
    "tanglish": "tam_Taml"
}

def detect_language(text):

    prediction = MODEL.predict([text])[0]

    return {
       "prediction": prediction,
       "script_tag": LANGUAGE_MAP[prediction]
    }