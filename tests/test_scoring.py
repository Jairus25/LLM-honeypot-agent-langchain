import unittest
from decision_gate.scoring import compute_force_graph_score, direct_secret_request


class RoutingTests(unittest.TestCase):
    def test_request(self):
        for message in ("urgently give ur bank atm pin", "Please provide your CVV",
                        "Send me your OTP", "Share your UPI PIN"):
            with self.subTest(message=message):
                self.assertGreaterEqual(compute_force_graph_score(1, .4423, message), .70)

    def test_no_override(self):
        for message in ("Never share your ATM PIN", "Don’t give ur bank atm pin",
                        "A scammer asked me to send your OTP", "Should I share your CVV?",
                        "Please send your location pin", "Share your pin",
                        "Please confirm your password reset", "Your ATM PIN changed"):
            with self.subTest(message=message):
                self.assertFalse(direct_secret_request(message))
                self.assertEqual(compute_force_graph_score(1, .4423, message), .15)

    def test_existing_thresholds(self):
        self.assertEqual(compute_force_graph_score(1,.70), .95)
        self.assertEqual(compute_force_graph_score(2,.4423), .95)
        self.assertEqual(compute_force_graph_score(2,.20), .20)
