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


class SpokenFormTests(unittest.TestCase):
    """Second review: the ways people actually say times, dates and money."""

    def line(self, said: str) -> dict:
        items = listen(said).state()["items"]
        self.assertEqual(len(items), 1, items)
        return items[0]

    def test_times(self) -> None:
        for said, time in (
            ("call Ali at five thirty pm", "17:30"),
            ("call Ali at 5:30 pm", "17:30"),
            ("call Ali at one pm", "13:00"),
            ("call Ali at one thirty pm", "13:30"),
            ("call Ali at 5 o'clock in the evening", "17:00"),
            ("call Ali at 5 o'clock", "5:00"),
            ("call Ali 5 o'clock", "5:00"),
        ):
            with self.subTest(said=said):
                self.assertEqual(self.line(said)["time"], time)
        self.assertIn("morning or the afternoon", self.line("call Ali 5 o'clock")["unsure"][0])

    def test_a_time_it_cannot_work_out_is_left_empty_with_a_reason(self) -> None:
        for said in ("quarter to 6 pm", "half past nine pm", "at twenty to six", "ten minutes past 4 pm",
                     "from 5 to 6 pm", "at five oh five pm"):
            with self.subTest(said=said):
                item = self.line("call Ali " + said)
                self.assertIsNone(item["time"])
                self.assertIn("the time could not be read exactly", item["unsure"])

    def test_a_stated_year_is_kept(self) -> None:
        self.assertEqual(self.line("meet Ali on January 5th, 2028")["date"], "2028-01-05")
        self.assertEqual(self.line("meet Ali on 5th of March 2028")["date"], "2028-03-05")
        item = self.line("meet Ali on February 29, 2027")
        self.assertEqual((item["date"], item["unsure"]), (None, ["that date does not exist"]))

    def test_two_different_days_leave_the_date_empty(self) -> None:
        for said in ("tomorrow or January 5th", "on Friday or January 5th", "the 3rd or the 4th"):
            with self.subTest(said=said):
                item = self.line("meet Ali " + said)
                self.assertEqual((item["date"], item["unsure"]), (None, ["more than one day is mentioned"]))

    def test_one_day_said_two_ways_is_still_one_day(self) -> None:
        for said, day in (("Friday January 8th", "2027-01-08"), ("tomorrow, Thursday", "2026-12-31"),
                          ("today, Wednesday", "2026-12-30")):
            with self.subTest(said=said):
                self.assertEqual(self.line("meet Ali " + said)["date"], day)

    def test_amounts(self) -> None:
        for said, amount in (
            ("buy a hundred and 5 eggs and pay 20 dollars", "20 USD"),
            ("pay Ali five dollars and fifty cents", "5.50 USD"),
            ("pay Ali $5 and 5 cents", "5.05 USD"),
            ("pay Ali 5.50 dollars", "5.50 USD"),
            ("pay Ali one dollar", "1 USD"),
            ("pay Ali one hundred dollars", "100 USD"),
        ):
            with self.subTest(said=said):
                self.assertEqual(listen(said).state()["items"][-1]["amount"], amount)
        self.assertIsNone(self.line("pay Ali five thousand five hundred rupees")["amount"])

    def test_amounts_written_without_a_space(self) -> None:
        for said, amount in (("pay Rs500", "500 PKR"), ("pay pkr500", "500 PKR"), ("pay 500usd", "500 USD"),
                             ("pay $2million", "2000000 USD"), ("pay 5 dollars, 50 cents", "5.50 USD")):
            with self.subTest(said=said):
                self.assertEqual(listen(said).state()["items"][-1]["amount"], amount)

    def test_ordinary_words_are_not_read_as_times_dates_or_money(self) -> None:
        self.assertIsNone(self.line("ask which one am I taking")["time"])
        self.assertIsNone(self.line("buy one pound of flour")["amount"])
        self.assertEqual(self.line("meet Ali on the 2nd floor tomorrow")["date"], "2026-12-31")

    def test_a_currency_is_not_a_person(self) -> None:
        self.assertEqual(self.line("pay Rs 500 to Ali")["people"], ["Ali"])

    def test_other_scripts_are_written_down(self) -> None:
        self.assertEqual(self.line("مرحبا")["quote"], "مرحبا")


class HostileInputTests(unittest.TestCase):
    def test_long_junk_is_handled_quickly(self) -> None:
        started = time.monotonic()
        for junk in ("a " * 1000, "yes " * 500 + "x", "on " * 700 + "x", "1" * 2000, "a@" + "a." * 999):
            listen(junk)
        self.assertLess(time.monotonic() - started, 3)


if __name__ == "__main__":
    unittest.main()
