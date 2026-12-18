import joblib

MODEL = joblib.load(
    "ml_model/models/language_detector.joblib"
)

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