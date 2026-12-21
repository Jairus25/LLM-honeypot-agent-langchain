"""Live smoke test. Requires local Ollama, plus HF approval if IndicTrans2 is selected."""
from ingress_layer.utils.translator import translate_to_english, local_english_to_indic

if __name__ == "__main__":
    for tag, message in [("tam_Taml","நாளை சந்திப்போம்"),("hin_Deva","कल मिलते हैं"),
                         ("ben_Beng","কাল দেখা হবে"),("tam_Taml","naalaiku paakalam")]:
        english = translate_to_english(message,tag)
        print(tag, message, "->", english, "->", local_english_to_indic(english,tag),flush=True)
