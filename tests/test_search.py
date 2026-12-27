import subprocess
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

from scripts import replay_duplicates


ROOT = Path(__file__).resolve().parents[1]


def first_result(method, query):
    return subprocess.check_output(
        [sys.executable, "search.py", "--method", method, "--limit", "1", query],
        cwd=ROOT, text=True,
    )


class StudyReplayTest(unittest.TestCase):
    def test_missing_ranker_cannot_pass_the_full_study(self):
        with patch.object(replay_duplicates, "METHODS", ("bm25",)):
            with self.assertRaises(SystemExit):
                replay_duplicates.main()


class AnswerCreditsTest(unittest.TestCase):
    def test_passage_credits_the_matched_reply_even_when_it_is_not_the_default(self):
        output = first_result(
            "passage", "My Hello.c filename starts with an uppercase letter. Why can't make find it?"
        )
        self.assertIn("Matched passage:", output)
        self.assertIn("case sensitive", output)
        self.assertIn("Answer: https://cs50.stackexchange.com/a/12427 | threips | CC BY-SA 3.0", output)
        self.assertNotIn("https://cs50.stackexchange.com/a/1232", output)

    def test_keyword_search_still_credits_the_default_answer(self):
        output = first_result("bm25", "check50 unexpected end of input")
        self.assertIn("Community answer:", output)
        self.assertIn("Answer: https://cs50.stackexchange.com/a/1034 | Cygni_61 | CC BY-SA 3.0", output)
