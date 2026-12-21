"""Run directly for an Ollama preview. No Telegram connection is used."""
import unittest
from unittest.mock import patch
from ingress_layer.utils import translator as tr
from ingress_layer.utils.language_detector import detect_language

SAMPLE = ("Vanakkam sir, unga bank account suspicious activity nala temporary ah block "
          "aagiduchu. Unga KYC verification pending la irukku.")
DRAFT = ("I don't understand why my account is blocked. What is wrong with my KYC? "
         "I thought I had completed all the verification already.")


class TanglishTests(unittest.TestCase):
    def test_style(self):
        self.assertEqual(detect_language(SAMPLE)["prediction"],"tanglish")
        self.assertEqual(detect_language("என்ன பிரச்சனை")["prediction"],"tam_Taml")
        with patch.object(tr,"ollama",return_value="En account yen block aachu?") as mock:
            self.assertEqual(tr.local_english_to_indic(DRAFT,"tanglish"),"En account yen block aachu?")
            self.assertIn("Roman letters",mock.call_args.kwargs["instruction"])

    def test_limits(self):
        for bad in ["என்ன பிரச்சனை", "Why is my account blocked?", "En account "*12, ""]:
            with patch.object(tr,"ollama",return_value=bad):
                reply=tr.local_english_to_indic(DRAFT,"tanglish")
                self.assertEqual(reply,"En KYC la enna problem?")
                self.assertTrue(reply.isascii())
                self.assertLessEqual(len(reply.split()),14)

    def test_retry(self):
        with patch.object(tr,"ollama",side_effect=["என்ன", "En account yen block aachu?"]) as mock:
            self.assertEqual(tr.tanglish_reply(DRAFT), "En account yen block aachu?")
            self.assertEqual(mock.call_count, 2)
            self.assertIn("Correction: use Roman letters", mock.call_args.kwargs["instruction"])

    def test_normalization(self):
        with patch.object(tr,"ollama",return_value='“KYC already pannitten sir!!”') as mock:
            self.assertEqual(tr.tanglish_reply(DRAFT), "KYC already pannitten sir!")
            self.assertEqual(mock.call_count, 1)

    def test_transport(self):
        with patch.object(tr,"ollama",side_effect=TimeoutError):
            with self.assertRaises(tr.TranslationError):
                tr.local_english_to_indic(DRAFT,"tanglish")


if __name__ == "__main__":
    info=detect_language(SAMPLE)
    print("Detected",info)
    assert info["prediction"]=="tanglish"
    print("Telegram preview:",tr.local_english_to_indic(DRAFT,info["prediction"]))
