import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]


class FrontendChatBehaviorTests(unittest.TestCase):
    def test_text_only_chat_submits_real_task_instead_of_fake_reply(self):
        source = (ROOT / "frontend" / "src" / "pages" / "Chat.tsx").read_text(encoding="utf-8")

        self.assertNotIn("FAKE_REPLY", source)
        self.assertNotIn("streamFakeReply", source)
        self.assertIn('formData.append("text_input"', source)


if __name__ == "__main__":
    unittest.main()
