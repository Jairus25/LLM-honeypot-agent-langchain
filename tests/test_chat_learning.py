import unittest
from learning import adapt
from decision_gate.scoring import direct_secret_request
from ml_model.chat_text import normalize


class ChatLearning(unittest.TestCase):
    def test_mixed_requests_and_warnings(self):
        for text in ("pls snd ur atm pinn", "unga otp ah sollunga", "card otp anupunga",
                     "bank otp share pannunga", "shre ur o.t.p"):
            self.assertTrue(direct_secret_request(text), text)
        for text in ("OTP share pannadhinga", "unga otp solla vendam", "don't snd ur atm pinn",
                     "bank otp share panna koodathu", "send your location pin"):
            self.assertFalse(direct_secret_request(text), text)

    def test_personal_training(self):
        def example(text, label):
            return dict(original_text=text, message=text, verdict=label)
        rows = [example(text, "scam") for text in (
            "unlock sapphire member pass for cash", "sapphire member pass deposit now",
            "claim your sapphire member pass today")]
        rows += [example(text, "legitimate") for text in (
            "send me the lecture notes", "class starts tomorrow", "college notes received")]
        signal = {"scam_probability": .5}
        query = "sapphire member pass pay for access"
        self.assertEqual(adapt(signal, rows[:3], query), signal)
        self.assertGreater(adapt(signal, rows, query)["scam_probability"], .5)
        self.assertLess(adapt(signal, rows, "tomorrow college class notes")["scam_probability"], .5)
        self.assertEqual(adapt(signal, rows, "sunflowers and daisies"), signal)
        self.assertEqual(adapt(signal, [], query), signal)

    def test_original_over_translation(self):
        review = dict(original_text="unga parcel hold la iruku", message="old translation", verdict="scam")
        signal = {"scam_probability": .5}
        args = ("different translation", "unga parcel hold la iruku")
        self.assertEqual(adapt(signal, [review], *args)["scam_probability"], .7)
        conflict = [review, dict(review, verdict="legitimate")]
        self.assertEqual(adapt(signal, conflict, *args), signal)
        self.assertEqual(normalize("GIMME ur O T P"), "give me your otp")
