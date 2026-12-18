"""
ingress_layer/utils/translator.py
"""
import torch
from transformers import pipeline, AutoModelForSeq2SeqLM, AutoTokenizer
from IndicTransToolkit import IndicProcessor
from ingress_layer.utils.language_detector import detect_language

# 1. Initialize Translation Engines
DEVICE = "cuda" if torch.cuda.is_available() else "cpu"
INDIC_EN_MODEL_NAME = "ai4bharat/indictrans2-indic-en-dist-200M"
EN_INDIC_MODEL_NAME = "ai4bharat/indictrans2-en-indic-dist-200M"

try:
    print("⏳ [LAYER 1] Loading Translation Models...")
    indic_en_tokenizer = AutoTokenizer.from_pretrained(INDIC_EN_MODEL_NAME, trust_remote_code=True)
    indic_en_model = AutoModelForSeq2SeqLM.from_pretrained(INDIC_EN_MODEL_NAME, trust_remote_code=True).to(DEVICE)
    
    en_indic_tokenizer = AutoTokenizer.from_pretrained(EN_INDIC_MODEL_NAME, trust_remote_code=True)
    en_indic_model = AutoModelForSeq2SeqLM.from_pretrained(EN_INDIC_MODEL_NAME, trust_remote_code=True).to(DEVICE)
    
    indic_processor = IndicProcessor(inference=True)
except Exception as e:
    print(f"⚠️ [TRANSLATION ERROR]: Could not load models -> {e}")


def translate_to_english(text: str, src_lang: str = "ben_Beng") -> str:
    """Normalizes input to English."""
    if src_lang == "eng_Latn": return text
    try:
        preprocessed = indic_processor.preprocess_batch([text], src_lang=src_lang, tgt_lang="eng_Latn")
        inputs = indic_en_tokenizer(preprocessed, src=True, return_tensors="pt", padding=True).to(DEVICE)
        with torch.no_grad():
            outputs = indic_en_model.generate(**inputs, num_beams=3, max_length=256)
        decoded = indic_en_tokenizer.batch_decode(outputs, skip_special_tokens=True)
        return indic_processor.postprocess_batch(decoded, lang="eng_Latn")[0]
    except: return text
'''
def local_english_to_indic(text: str, tgt_lang: str) -> str:
    """Localizes English output to target script."""
    if tgt_lang == "eng_Latn": return text
    try:
        preprocessed = indic_processor.preprocess_batch([text], src_lang="eng_Latn", tgt_lang=tgt_lang, is_translate=True)
        inputs = en_indic_tokenizer(preprocessed, src=True, return_tensors="pt", padding=True).to(DEVICE)
        with torch.no_grad():
            outputs = en_indic_model.generate(**inputs, num_beams=3, max_length=256)
        decoded = en_indic_tokenizer.batch_decode(outputs, skip_special_tokens=True)
        return indic_processor.postprocess_batch(decoded, lang=tgt_lang)[0]
    except: return text
'''

def local_english_to_indic(text: str, tgt_lang: str) -> str:
    print("=" * 60)
    print("INSIDE local_english_to_indic")
    print("TEXT:", text)
    print("TARGET:", tgt_lang)
    print("=" * 60)

    if tgt_lang == "eng_Latn":
        return text

    try:
        preprocessed = indic_processor.preprocess_batch(
            [text],
            src_lang="eng_Latn",
            tgt_lang=tgt_lang
        )

        print("PREPROCESSED:", preprocessed)

        inputs = en_indic_tokenizer(
            preprocessed,
            src=True,
            return_tensors="pt",
            padding=True
        ).to(DEVICE)

        with torch.no_grad():
            outputs = en_indic_model.generate(
                **inputs,
                num_beams=3,
                max_length=256
            )

        decoded = en_indic_tokenizer.batch_decode(
            outputs,
            skip_special_tokens=True
        )

        print("DECODED:", decoded)

        result = indic_processor.postprocess_batch(
            decoded,
            lang=tgt_lang
        )[0]

        print("FINAL:", result)

        return result

    except Exception as e:
        print("TRANSLATION ERROR:", e)
        return text

def normalize_to_english(text: str):
    """
    Detect language using the local ML model and translate to English.
    Returns:
        english_text,
        detection_info
    """

    detection_info = detect_language(text)

    english_text = translate_to_english(
        text,
        src_lang=detection_info["script_tag"]
    )

    return english_text, detection_info