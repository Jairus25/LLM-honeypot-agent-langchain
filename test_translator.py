from ingress_layer.utils.translator import (
    translate_to_english,
    local_english_to_indic,
)

print(translate_to_english(
    "apnar bank account block hoye geche",
    "ben_Beng"
))

print(local_english_to_indic(
    "Your bank account has been blocked.",
    "ben_Beng"
))