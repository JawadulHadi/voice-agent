"""Listening: what gets written, and the evidence behind each line."""

from __future__ import annotations

import json
import time
import unittest

import evals  # noqa: F401  (puts src/ on sys.path)

from evals.loaders import GOLDEN_DIR
from voice_agent.notes import NoteSession

TODAY = "2026-12-30"  # a Wednesday


def listen(*said: str) -> NoteSession:
    session = NoteSession(TODAY)
    for line in said:
        session.hear(line)
    return session


def scenarios() -> list[dict]:
    path = GOLDEN_DIR / "note_scenarios.jsonl"
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line]


class ScenarioTests(unittest.TestCase):
    def test_every_scenario(self) -> None:
        for case in scenarios():
            with self.subTest(case["id"], title=case["title"]):
                session = NoteSession(case["today"])
                for line in case["said"]:
                    session.hear(line)
                self.assertEqual(
                    [i.kind for i in session.items], [w["kind"] for w in case["items"]]
                )
                for item, want in zip(session.items, case["items"]):
                    for key in ("date", "time", "people", "amount", "shopping"):
                        if key in want:
                            self.assertEqual(getattr(item, key), want[key], key)
                    self.assertEqual(bool(item.unsure), want.get("unsure", False), item.unsure)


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


class AwkwardSpeechTests(unittest.TestCase):
    def test_a_quantity_is_not_a_time(self) -> None:
        for said in ("We have a meeting with 5 people", "Pay Ali at 500 dollars", "Call me after 2 days"):
            with self.subTest(said=said):
                self.assertIsNone(listen(said).items[0].time)

    def test_a_weekday_is_not_a_person(self) -> None:
        self.assertEqual(listen("Send the report to Friday's meeting").items[0].people, [])

    def test_no_punctuation_still_splits(self) -> None:
        kinds = [i.kind for i in listen("call Ali and buy milk and pay the rent").items]
        self.assertEqual(kinds, ["task", "shopping", "payment"])

    def test_an_impossible_date_is_flagged(self) -> None:
        item = listen("Meeting on February 30th").items[0]
        self.assertIsNone(item.date)
        self.assertEqual(item.unsure, ["that date does not exist"])


class MisheardMeaningTests(unittest.TestCase):
    """Each of these once produced a wrong line; a wrong line is the worst failure."""

    def test_picking_someone_up_is_not_shopping(self) -> None:
        self.assertEqual(listen("Pick up the kids at 3").items[0].kind, "task")

    def test_owed_money_keeps_its_amount(self) -> None:
        self.assertEqual(listen("Ahmed owes me 3,500 rs").items[0].amount, "3500 PKR")

    def test_a_polite_request_is_one_task(self) -> None:
        items = listen("Can you remind me to call Omar at noon?").items
        self.assertEqual([(i.kind, i.text) for i in items], [("task", "Call Omar at noon")])

    def test_a_leading_day_stays_with_its_sentence(self) -> None:
        items = listen("Tomorrow I need to call Ali").items
        self.assertEqual([(i.kind, i.date) for i in items], [("task", "2026-12-31")])

    def test_two_days_in_one_line_are_flagged(self) -> None:
        item = listen("call Ali tomorrow and Sara on Friday").items[0]
        self.assertIn("more than one day is mentioned", item.unsure)

    def test_a_new_amount_after_no_replaces_the_old_one(self) -> None:
        items = listen("Pay rent 5000 rupees", "no, 6000 rupees").items
        self.assertEqual([i.amount for i in items], ["6000 PKR"])

    def test_an_apology_does_not_move_a_meeting(self) -> None:
        items = listen("Meeting with Sara on Monday", "Sorry I can't make Friday").items
        self.assertEqual(items[0].date, "2027-01-04")
        self.assertEqual(len(items), 2)

    def test_an_unclear_correction_is_flagged(self) -> None:
        items = listen("Meeting with Sara on Monday", "no wait, call Bilal instead").items
        self.assertTrue(items[1].unsure)

    def test_words_after_scratch_that_are_kept(self) -> None:
        items = listen("Remind me to call Ali", "scratch that call Sara").items
        self.assertEqual([i.quote for i in items], ["call Sara"])

    def test_a_chore_starting_with_remove_deletes_nothing(self) -> None:
        self.assertEqual(len(listen("Call Ali", "remove that stain tomorrow").items), 2)


class HostileInputTests(unittest.TestCase):
    def test_long_junk_is_handled_quickly(self) -> None:
        started = time.monotonic()
        for junk in ("a " * 1000, "yes " * 500 + "x", "on " * 700 + "x", "1" * 2000, "a@" + "a." * 999):
            listen(junk)
        self.assertLess(time.monotonic() - started, 3)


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


if __name__ == "__main__":
    unittest.main()
