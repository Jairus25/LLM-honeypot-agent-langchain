import unittest
from layer4_agent.short_reply import compact_reply

MESSAGE = "Your bank account has been temporarily suspended. Please complete your KYC verification immediately."
DRAFT = ("Oh dear, that's such a strange thing to say. I don't even know what KYC is, "
         "and I'm not sure how I'd do that. Tommy used to tell me about these things "
         "when he was at school, but I don't remember the words. Is it something I need to call the bank about? "
         "I just want to make sure everything's okay with my account.")


class TestShort(unittest.TestCase):
    def test_screenshot(self):
        self.assertEqual(compact_reply(DRAFT,MESSAGE),"Is it something I need to call the bank about?")

    def test_fallback(self):
        self.assertEqual(compact_reply("Oh dear... My hearing aid battery might be acting up again. Who did you say you were calling from again, dear?",MESSAGE),"What's wrong with my KYC?")

    def test_no_reply(self):
        for item in ["",None,"[Ingress Log]: Monitoring conversational baseline metrics safely."]:
            self.assertEqual(compact_reply(item,MESSAGE),item)

    def test_refusal(self):
        self.assertIn("myself",compact_reply("I won't share my code. "+DRAFT,MESSAGE))

    def test_short(self):
        self.assertEqual(compact_reply("Why is my account blocked?",MESSAGE),"Why is my account blocked?")


if __name__ == "__main__":
    print("English preview:", compact_reply(DRAFT,MESSAGE))
    unittest.main()
