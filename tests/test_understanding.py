"""What each spoken line is understood as."""

from __future__ import annotations

import time
import unittest
import sys
from pathlib import Path

# Lets this file run by itself (the editor's run button) as well as in the suite.
sys.path[:0] = [str(Path(__file__).resolve().parents[1] / part) for part in ("src", ".")]

from tests.support import listen, scenarios  # noqa: E402
from voice_agent.listening import NoteSession  # noqa: E402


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

    def test_a_large_amount_is_not_cut_down(self) -> None:
        for said, amount in (
            ("Pay the builder $2 million", "2000000 USD"),
            ("Pay him $5k", "5000 USD"),
            ("Pay Ali 3 lakh rupees", "300000 PKR"),
            ("Pay 2.5 million dollars", "2500000 USD"),
            ("Pay five hundred rupees", "500 PKR"),
        ):
            with self.subTest(said=said):
                self.assertEqual(listen(said).items[0].amount, amount)

    def test_a_compound_amount_is_left_blank_not_guessed(self) -> None:
        for said in ("Pay 5 thousand 500 rupees", "Pay 5 hundred thousand dollars"):
            with self.subTest(said=said):
                self.assertIsNone(listen(said).items[0].amount)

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


class ReviewFindingTests(unittest.TestCase):
    """Each of these wrote something wrong before a review caught it."""

    def test_spoken_amounts_are_right_or_blank(self) -> None:
        for said, amount in (
            ("pay the plumber sixty five dollars", "65 USD"),
            ("pay Ali ninety rupees", "90 PKR"),
            ("pay Ali a hundred and five dollars", None),
            ("pay $2 and a half million", None),
            ("ok 5 dollars to pay", "5 USD"),
        ):
            with self.subTest(said=said):
                self.assertEqual(listen(said).items[0].amount, amount)

    def test_a_longer_number_is_not_a_time(self) -> None:
        for said in ("Submit the report by 15th", "The sale is at 150", "Arrive by 2030"):
            with self.subTest(said=said):
                self.assertIsNone(listen(said).items[0].time)

    def test_a_title_or_currency_dot_does_not_split_the_line(self) -> None:
        doctor = listen("Call Dr. Smith tomorrow").items
        self.assertEqual([(i.kind, i.people[0]) for i in doctor], [("task", "Dr. Smith")])
        rent = listen("Pay rent rs. 5000").items
        self.assertEqual([i.amount for i in rent], ["5000 PKR"])

    def test_a_written_date_is_not_a_phone_number(self) -> None:
        self.assertIsNone(listen("submit the form before 2027-01-15").items[0].contact)
        self.assertEqual(listen("call 0300 1234567").items[0].contact, "0300 1234567")

    def test_a_day_of_month_finds_the_next_month_that_has_it(self) -> None:
        for today, said, expected in (
            ("2027-04-01", "pay rent on the 31st", "2027-05-31"),
            ("2027-03-01", "pay rent on February 29", "2028-02-29"),
        ):
            with self.subTest(said=said):
                session = NoteSession(today)
                session.hear(said)
                self.assertEqual(session.items[0].date, expected)

    def test_two_different_days_leave_the_date_blank(self) -> None:
        # From a real microphone session, where Thursday was written for a Friday meeting.
        item = listen("tomorrow at 3 then in the afternoon meeting with Sara on Friday").items[0]
        self.assertIsNone(item.date)
        self.assertIn("more than one day is mentioned", item.unsure)


class HostileInputTests(unittest.TestCase):
    def test_long_junk_is_handled_quickly(self) -> None:
        started = time.monotonic()
        for junk in ("a " * 1000, "yes " * 500 + "x", "on " * 700 + "x", "1" * 2000, "a@" + "a." * 999):
            listen(junk)
        self.assertLess(time.monotonic() - started, 3)


if __name__ == "__main__":
    unittest.main()
