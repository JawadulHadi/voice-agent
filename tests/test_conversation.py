"""What the agent saves when callers say awkward things."""

from __future__ import annotations

import unittest

import evals  # noqa: F401  (puts src/ on sys.path)

from evals.loaders import load_roster
from voice_agent.backend import TimesheetBackend
from voice_agent.conversation import Conversation
from voice_agent.domain import OvertimeApproval

TODAY = "2026-11-14"  # a Saturday


def start(*, verified: str | None = None, approvals=()) -> tuple[Conversation, TimesheetBackend]:
    roster = load_roster()
    backend = TimesheetBackend(roster.employees, roster.jobs, TODAY, overtime_approvals=approvals)
    call = Conversation(backend, TODAY, verified_employee_id=verified)
    call.opening()
    return call, backend


def say(*turns: str, **kwargs) -> tuple[Conversation, list[tuple[str, float, str]], str]:
    call, backend = start(**kwargs)
    reply = None
    for turn in turns:
        reply = call.hear(turn)
    rows = [(e.work_date, e.hours, e.job_code) for e in backend.ledger]
    return call, rows, reply.text if reply else ""


class NothingWrongGetsSavedTests(unittest.TestCase):
    def test_nothing_is_written_without_a_yes(self) -> None:
        for answer in ("hmm", "what?", "yeah but it was seven", "no"):
            with self.subTest(answer=answer):
                _, rows, _ = say("Carlos Mendez", "8 hours yesterday warehouse", answer)
                self.assertEqual(rows, [])

    def test_lunch_is_not_a_second_row(self) -> None:
        _, rows, _ = say("Carlos Mendez", "8 hours yesterday warehouse and I had a one hour lunch", "yes")
        self.assertEqual(rows, [("2026-11-13", 8.0, "J300")])

    def test_start_and_end_times_with_a_lunch(self) -> None:
        _, rows, _ = say("Carlos Mendez", "I worked 8 to 4 yesterday in the warehouse with a 30 minute lunch", "yes")
        self.assertEqual(rows, [("2026-11-13", 7.5, "J300")])

    def test_overtime_mentioned_twice_is_one_shift(self) -> None:
        approval = OvertimeApproval("emp_005", "2026-11-13", 2)
        _, rows, _ = say(
            "Carlos Mendez",
            "10 hours yesterday warehouse and 2 hours of that was overtime",
            "yes",
            approvals=[approval],
        )
        self.assertEqual(rows, [("2026-11-13", 10.0, "J300")])

    def test_two_days_with_one_figure_are_asked_again(self) -> None:
        for said in ("8 hours on monday and tuesday warehouse", "monday and tuesday 8 hours warehouse"):
            with self.subTest(said=said):
                call, rows, text = say("Carlos Mendez", said)
                self.assertEqual((rows, call.state), ([], "details"))
                self.assertIn("one day and one job", text)

    def test_adding_at_the_read_back_keeps_the_first_row(self) -> None:
        _, rows, _ = say("Carlos Mendez", "5 hours yesterday warehouse", "yes but also 2 hours driving", "yes")
        self.assertEqual(rows, [("2026-11-13", 5.0, "J300"), ("2026-11-13", 2.0, "J400")])

    def test_changing_a_saved_row_goes_to_a_person(self) -> None:
        call, rows, _ = say("Carlos Mendez", "8 hours yesterday warehouse", "yes", "actually that should be six hours")
        self.assertEqual(rows, [("2026-11-13", 8.0, "J300")])
        self.assertEqual(call.backend.escalations[0].reason, "change_saved_entry")

    def test_second_shift_is_not_the_second_of_the_month(self) -> None:
        _, rows, _ = say("Carlos Mendez", "8 hours yesterday on the second shift in the warehouse", "yes")
        self.assertEqual(rows, [("2026-11-13", 8.0, "J300")])

    def test_a_greeting_is_not_part_of_the_name(self) -> None:
        call, _, _ = say("good morning, Carlos Mendez here")
        self.assertEqual(call.employee.employee_id, "emp_005")


class IdentityTests(unittest.TestCase):
    def test_read_back_says_whose_hours_they_are(self) -> None:
        _, _, text = say("Carlos Mendez", "8 hours yesterday warehouse")
        self.assertIn("Carlos Mendez", text)

    def test_a_name_that_sounds_like_two_people_is_not_guessed(self) -> None:
        call, rows, text = say("Maria Gonzales")
        self.assertIsNone(call.employee)
        self.assertIn("more than one match", text)


class VerifiedCallerTests(unittest.TestCase):
    def test_known_line_needs_no_name(self) -> None:
        _, rows, _ = say("8 hours yesterday warehouse", "yes", verified="emp_005")
        self.assertEqual(rows, [("2026-11-13", 8.0, "J300")])

    def test_known_line_cannot_log_for_someone_else(self) -> None:
        call, rows, _ = say("this is Aisha Rahman", verified="emp_005")
        self.assertEqual(rows, [])
        self.assertEqual(call.backend.escalations[0].reason, "identity_conflict")


class SilenceTests(unittest.TestCase):
    def test_two_silences_reach_a_person(self) -> None:
        call, _ = start()
        self.assertFalse(call.silence().ended)
        self.assertTrue(call.silence().escalated)


if __name__ == "__main__":
    unittest.main()
