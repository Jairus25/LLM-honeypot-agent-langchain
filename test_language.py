from ingress_layer.utils.language_detector import detect_language

tests = [

    # ---------------------------
    # BANGLISH
    # ---------------------------
    "Hello ma'am apnar bank account block hoye geche kindly verify korun",
    "apnr account suspend hoe gese",
    "nahole account permanently close hoye jabe",
    "amar otp keu niye niyeche",
    "bank account ta verify korun",
    "click korun nahole account bondho hoye jabe",
    "customer care bolchi apnar account verify korte hobe",
    "amar taka kete niyeche please help",
    "otp ta deben na",
    "link ta open korun",

    # ---------------------------
    # HINGLISH
    # ---------------------------
    "Sir aapka account suspend ho gaya hai",
    "OTP share mat karna kisi ke sath",
    "jaldi verification kar lo warna account band ho jayega",
    "mera bank account freeze ho gaya",
    "refund ke liye link kholo",
    "customer care se bol raha hu",
    "aapka kyc pending hai",
    "aaj hi update kar lo",
    "paise transfer ho gaye",
    "call mat kaatna",

    # ---------------------------
    # TANGLISH
    # ---------------------------
    "unga account block aayiduchu",
    "OTP share pannunga",
    "bank la verify pannunga immediately",
    "unga debit card expire aagiduchu",
    "seri ippo update pannunga",
    "parcel customs la irukku",
    "unga sim block aagum",
    "unga account ku cashback vandhurukku",
    "verification panna vendiyadhu",
    "unga bank details kudu",

    # ---------------------------
    # ENGLISH
    # ---------------------------
    "Your account has been blocked.",
    "Please verify your KYC.",
    "Click the link below.",
    "Your refund has been processed.",
    "Share your OTP.",
    "Your courier is waiting.",
    "Bank verification required.",
    "Call customer support.",
    "Security alert detected.",
    "Your account is suspended.",

    # ---------------------------
    # HARD MIXED CASES
    # ---------------------------
    "Hello apnar account blocked",
    "Dear customer aapka account suspend ho gaya",
    "Hi unga account verify pannunga",
    "Hello amar OTP churi hoye geche",
    "Hello mera account freeze ho gaya",
    "Hello unga parcel customs la irukku",
    "Please apnar account verify korun",
    "Please aapka account verify karo",
    "Please unga account update pannunga",
    "Hello sir kindly verify korun",

    # ---------------------------
    # TYPO CASES
    # ---------------------------
    "apnr accnt blk hoe gese",
    "aapka accnt blk ho gya",
    "unga accnt blk aaidchu",
    "plz verify ur accnt",
    "otp mt dena",
    "otp ta dien na",
    "otp kudukaadhe",
    "accnt verify krlo",
    "accnt verify korun",
    "accnt verify pannunga",

    # ---------------------------
    # AMBIGUOUS
    # ---------------------------
    "Hello",
    "Okay",
    "Thanks",
    "Call me",
    "Hi",
    "Done",
    "Good morning",
    "Please call",
    "Yes",
    "No"
]

correct = 0

for sentence in tests:
    result = detect_language(sentence)

    print(
       f"{result['prediction']:10} | "
       f"{result['script_tag']:10} | "
       f"{sentence}"
    )