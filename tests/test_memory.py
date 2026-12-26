"""What Karma remembers about the user from one chat to the next."""

import unittest

from tests import fake_sarvam
from tests.test_karma import Base


class Memory(Base):
    def ask(self, text, *replies):
        fake_sarvam.Fake.replies.extend(replies)
        self.karma.hear(text)
        self.wait_until_idle()

    def kept(self):
        return [m["text"] for m in self.karma.state["memory"]]

    def told(self):
        return fake_sarvam.Fake.chats[-1]["messages"][-1]["content"]

    def test_it_keeps_a_fact_says_so_and_reads_it_back_later(self):
        self.ask("my exams are in May", [("remember", {"fact": "Their exams are in May."})], "Good luck.")
        self.assertEqual(self.kept(), ["Their exams are in May."])
        note = next(m for m in self.karma.state["messages"] if m.get("kind") == "memory")
        self.assertEqual(note["note"], "Their exams are in May.")
        self.ask("when should I revise?", "Before May.")
        self.assertIn("Their exams are in May.", fake_sarvam.Fake.chats[-1]["messages"][0]["content"])

    def test_it_updates_forgets_and_undoes(self):
        self.ask("I use Vim", [("remember", {"fact": "They use Vim."})], "Noted.")
        number = f"M{self.karma.state['memory'][0]['id']}"
        self.ask("I moved to Emacs", [("remember", {"fact": "They use Emacs.", "replaces": number})], "Noted.")
        self.assertEqual(self.kept(), ["They use Emacs."])
        self.ask("undo that", [("undo", {})], "Done.")
        self.assertEqual(self.kept(), ["They use Vim."])
        self.ask("forget that", [("forget", {"memory": number})], "Done.")
        self.assertEqual(self.kept(), [])

    def test_it_keeps_no_secrets_and_only_so_many(self):
        self.ask("here", [("remember", {"fact": "Their key is ghp_" + "a" * 36})], "No.")
        self.assertIn("didn't work", self.told())
        self.karma.state["memory"] = [{"id": str(n), "text": f"Fact {n}", "at": 0} for n in range(self.karma.MEMORIES)]
        self.ask("one more", [("remember", {"fact": "One more."})], "Full.")
        self.assertIn("full", self.told())
        self.assertEqual(len(self.kept()), self.karma.MEMORIES)


if __name__ == "__main__":
    unittest.main()
