import json
import re
import unittest

from karma import i18n, server
from tests.test_karma import Base


class Tables(unittest.TestCase):
    def test_every_table_keeps_the_gaps(self):
        for code in i18n.LANGUAGES:
            for english, said in i18n.table(code).items():
                with self.subTest(code=code, english=english):
                    self.assertEqual(sorted(re.findall(r"\{\w+\}", english)), sorted(re.findall(r"\{\w+\}", said)))

    def test_screen_can_fetch_tables(self):
        self.assertIn(".json", server.TYPES)


class MainLanguage(Base):
    def setUp(self):
        super().setUp()
        self.addCleanup(i18n.use, "en")

    def test_setting_it_is_remembered_and_sets_the_voice(self):
        self.assertFalse(self.karma.view()["picked"])
        self.karma.set_language("ta")
        self.karma.touch()
        self.assertEqual((self.karma.view()["lang"], self.karma.state["voice"]["last"]), ("ta", "ta-IN"))
        self.assertTrue(self.karma.view()["picked"])
        self.assertIn("Their main language is Tamil", self.karma.agent.facts())

    def test_unknown_language_is_refused(self):
        with self.assertRaises(ValueError):
            self.karma.set_language("xx")
        self.assertEqual(self.karma.state["lang"], "en")

    def test_what_is_not_translated_stays_english(self):
        self.karma.set_language("hi")
        self.assertEqual(i18n.t("No such sentence {n}", n=2), "No such sentence 2")
