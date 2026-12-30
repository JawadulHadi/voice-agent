"""Evidence, saving and taking words back."""

from __future__ import annotations

import json
import unittest
import sys
from pathlib import Path

# Lets this file run by itself (the editor's run button) as well as in the suite.
sys.path[:0] = [str(Path(__file__).resolve().parents[1] / part) for part in ("src", ".")]

from tests.support import listen, scenarios  # noqa: E402


class EvidenceTests(unittest.TestCase):
    def test_every_line_quotes_the_words_it_came_from(self) -> None:
        for case in scenarios():
            session = listen(*case["said"])
            for item in session.items:
                first = {"utterance": item.utterance, "start": item.start, "end": item.end, "quote": item.quote}
                for span in (first, *item.also):
                    words = session.heard[span["utterance"]][span["start"]:span["end"]]
                    self.assertEqual(words, span["quote"])
                    self.assertTrue(words)

    def test_a_correction_says_what_it_changed(self) -> None:
        session = listen("Meeting with Bilal tomorrow at 2 pm, no wait, 4 pm.")
        self.assertEqual(session.items[0].changes, ["time 14:00 to 16:00"])
        self.assertEqual([s["quote"] for s in session.items[0].also], ["no wait, 4 pm."])

    def test_an_answered_question_is_part_of_the_evidence(self) -> None:
        session = listen("Meeting with Sara at 3", "In the afternoon.")
        self.assertEqual(session.items[0].time, "15:00")
        self.assertEqual([s["quote"] for s in session.items[0].also], ["In the afternoon."])
        self.assertIn('then: "In the afternoon."', session.markdown())

    def test_card_numbers_are_never_written(self) -> None:
        session = listen("Remember my card 4111 1111 1111 1111")
        self.assertNotIn("4111", json.dumps(session.state()))


class SavingTests(unittest.TestCase):
    def test_saving_needs_a_read_back_and_a_yes(self) -> None:
        session = listen("Remind me to call Ali")
        asked = session.hear("save")
        self.assertIn("Call Ali", asked.text)
        self.assertFalse(asked.saved)
        self.assertTrue(session.hear("yes").saved)

    def test_no_means_not_saved(self) -> None:
        session = listen("Remind me to call Ali", "save")
        reply = session.hear("no")
        self.assertFalse(reply.saved or reply.ended)
        self.assertEqual(len(session.items), 1)

    def test_carrying_on_talking_is_not_a_yes(self) -> None:
        session = listen("Remind me to call Ali", "save")
        reply = session.hear("yes but also buy milk")
        self.assertFalse(reply.saved)
        self.assertEqual(len(session.items), 2)


class CorrectionKeptWholeTests(unittest.TestCase):
    def test_a_comma_after_the_opener_does_not_lose_the_correction(self):
        for said in ("no wait, make it 4", "no, make it 4", "actually, make that 4"):
            with self.subTest(said=said):
                session = listen("Meeting with Sara at 3", said)
                items = session.state()["items"]
                self.assertEqual(len(items), 1)
                self.assertEqual(items[0]["time"], "4:00")


class OnlyAYesSavesTests(unittest.TestCase):
    """A sentence that merely contains a yes word must never save or be lost."""

    def test_a_sentence_containing_a_yes_word_is_written_not_saved(self) -> None:
        for said in ("okay also call Bob on Friday", "turn right at the bank", "sure, buy eggs"):
            with self.subTest(said=said):
                session = listen("buy milk", "save")
                reply = session.hear(said)
                self.assertFalse(reply.saved or reply.ended)
                self.assertEqual(len(session.items), 2)

    def test_the_usual_ways_of_saying_yes_save(self) -> None:
        for said in ("yes", "Yes, please.", "yeah save it", "okay", "that's right", "go ahead"):
            with self.subTest(said=said):
                self.assertTrue(listen("buy milk", "save").hear(said).saved)

    def test_an_apology_with_a_date_does_not_move_a_meeting(self) -> None:
        session = listen("meet Sara on Friday at 2 pm", "sorry, cancel Monday")
        self.assertEqual(session.items[0].date, "2027-01-01")
        self.assertEqual(len(session.items), 2)

    def test_a_soft_correction_with_only_a_value_still_applies(self) -> None:
        for said in ("sorry, 4 pm", "actually it's 4 pm"):
            with self.subTest(said=said):
                self.assertEqual(listen("meet Sara at 2 pm", said).items[0].time, "16:00")


class TakenBackTests(unittest.TestCase):
    def test_retracted_words_are_not_kept(self) -> None:
        session = listen("Remind me to call Ali", "scratch that")
        self.assertNotIn("Ali", json.dumps(session.state()))

    def test_later_lines_still_quote_the_right_words(self) -> None:
        session = listen("call Omar and buy milk", "scratch that")
        session = listen("call Omar", "scratch that and buy milk and pay rent")
        for item in session.items:
            self.assertEqual(session.heard[item.utterance][item.start:item.end], item.quote)
        self.assertEqual([i.quote for i in session.items], ["buy milk", "pay rent"])
        self.assertNotIn("Omar", session.markdown())

    def test_taking_back_within_one_breath(self) -> None:
        session = listen("buy milk and call Omar, scratch that, and pay rent")
        for item in session.items:
            self.assertEqual(session.heard[item.utterance][item.start:item.end], item.quote)
        self.assertNotIn("Omar", session.markdown())

    def test_a_changed_value_is_read_back_as_new(self) -> None:
        session = listen("Meeting with Sara at 2 pm, no wait, 4 pm")
        self.assertIn("(now 16:00)", session.hear("save").text)


if __name__ == "__main__":
    unittest.main()
