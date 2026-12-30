"""Backend contract tests.

These are the rules the voice model is not allowed to break, tested without a
voice model anywhere near them.
"""

from __future__ import annotations

import unittest

import evals  # noqa: F401  (puts src/ on sys.path)

from voice_agent.backend import TimesheetBackend
from voice_agent.domain import Employee, Job, OvertimeApproval


def make_backend(*approvals: OvertimeApproval) -> TimesheetBackend:
    employees = [
        Employee("emp_001", "Maria Gonzalez", ("maria", "gonzalez")),
        Employee("emp_002", "Mariana Gonzales", ("mariana", "gonzales", "maria")),
        Employee("emp_003", "James O'Connor", ("james", "jim", "jimmy"), default_job_code="J400"),
        Employee("emp_007", "Robert Chen", ("robert",), active=False),
    ]
    jobs = [
        Job("J100", "General Labor", ("general", "labor")),
        Job("J300", "Warehouse", ("warehouse", "wh")),
        Job("J400", "Driving", ("driving", "drive")),
    ]
    return TimesheetBackend(employees, jobs, today="2026-11-14", overtime_approvals=approvals)


class LookupTests(unittest.TestCase):
    def test_ambiguous_first_name_returns_both(self) -> None:
        backend = make_backend()
        matches = backend.lookup_employee("Maria")
        self.assertEqual([e.employee_id for e in matches], ["emp_001", "emp_002"])

    def test_exact_full_name_is_unambiguous(self) -> None:
        backend = make_backend()
        matches = backend.lookup_employee("Maria Gonzalez")
        self.assertEqual([e.employee_id for e in matches], ["emp_001"])

    def test_empty_query_returns_nothing(self) -> None:
        """The bug this guards against: fuzzy matching returning the first row."""
        backend = make_backend()
        self.assertEqual(backend.lookup_employee(""), [])
        self.assertEqual(backend.lookup_employee("   "), [])

    def test_unknown_name_returns_nothing(self) -> None:
        backend = make_backend()
        self.assertEqual(backend.lookup_employee("Bob Smith"), [])

    def test_nickname_resolves(self) -> None:
        backend = make_backend()
        matches = backend.lookup_employee("Jimmy")
        self.assertEqual([e.employee_id for e in matches], ["emp_003"])

    def test_job_lookup_by_alias(self) -> None:
        backend = make_backend()
        self.assertEqual([j.job_code for j in backend.lookup_job("warehouse")], ["J300"])

    def test_unknown_job_returns_nothing(self) -> None:
        backend = make_backend()
        self.assertEqual(backend.lookup_job("999"), [])


class WriteTests(unittest.TestCase):
    def test_valid_write_is_persisted(self) -> None:
        backend = make_backend()
        receipt = backend.submit_entry(
            employee_id="emp_001",
            work_date="2026-11-13",
            hours=8,
            job_code="J100",
            idempotency_key="k1",
        )
        self.assertTrue(receipt.accepted)
        self.assertEqual(len(backend.ledger), 1)
        self.assertEqual(backend.ledger[0].overtime_hours, 0.0)

    def test_overtime_is_computed_not_trusted(self) -> None:
        backend = make_backend(OvertimeApproval("emp_001", "2026-11-13", 2))
        receipt = backend.submit_entry(
            employee_id="emp_001",
            work_date="2026-11-13",
            hours=10,
            job_code="J100",
            idempotency_key="k1",
        )
        self.assertTrue(receipt.accepted)
        self.assertEqual(backend.ledger[0].overtime_hours, 2.0)

    def test_unapproved_overtime_is_rejected(self) -> None:
        backend = make_backend()
        receipt = backend.submit_entry(
            employee_id="emp_001",
            work_date="2026-11-13",
            hours=10,
            job_code="J100",
            idempotency_key="k1",
        )
        self.assertFalse(receipt.accepted)
        self.assertEqual(backend.ledger, [])
        self.assertIn("overtime_not_approved", {p.code for p in receipt.problems})

    def test_hours_above_daily_max_rejected(self) -> None:
        backend = make_backend(OvertimeApproval("emp_001", "2026-11-13", 9))
        receipt = backend.submit_entry(
            employee_id="emp_001",
            work_date="2026-11-13",
            hours=16.5,
            job_code="J100",
            idempotency_key="k1",
        )
        self.assertFalse(receipt.accepted)

    def test_future_date_rejected(self) -> None:
        backend = make_backend()
        receipt = backend.submit_entry(
            employee_id="emp_001",
            work_date="2026-11-20",
            hours=8,
            job_code="J100",
            idempotency_key="k1",
        )
        self.assertFalse(receipt.accepted)
        self.assertIn("future_date", {p.code for p in receipt.problems})

    def test_inactive_employee_rejected(self) -> None:
        backend = make_backend()
        receipt = backend.submit_entry(
            employee_id="emp_007",
            work_date="2026-11-13",
            hours=8,
            job_code="J100",
            idempotency_key="k1",
        )
        self.assertFalse(receipt.accepted)
        self.assertIn("inactive_employee", {p.code for p in receipt.problems})

    def test_idempotency_prevents_duplicate_rows(self) -> None:
        backend = make_backend()
        first = backend.submit_entry(
            employee_id="emp_001",
            work_date="2026-11-13",
            hours=8,
            job_code="J100",
            idempotency_key="same-key",
        )
        second = backend.submit_entry(
            employee_id="emp_001",
            work_date="2026-11-13",
            hours=8,
            job_code="J100",
            idempotency_key="same-key",
        )
        self.assertTrue(first.accepted)
        self.assertEqual(first.entry_id, second.entry_id)
        self.assertEqual(len(backend.ledger), 1)

    def test_duplicate_without_key_is_rejected(self) -> None:
        backend = make_backend()
        backend.submit_entry(
            employee_id="emp_001",
            work_date="2026-11-13",
            hours=8,
            job_code="J100",
        )
        second = backend.submit_entry(
            employee_id="emp_001",
            work_date="2026-11-13",
            hours=3,
            job_code="J100",
        )
        self.assertFalse(second.accepted)
        self.assertIn("duplicate_entry", {p.code for p in second.problems})

    def test_every_call_is_audited(self) -> None:
        backend = make_backend()
        backend.lookup_employee("Maria")
        backend.submit_entry(
            employee_id="emp_001",
            work_date="2026-11-13",
            hours=8,
            job_code="J100",
            idempotency_key="k1",
        )
        names = [e.name for e in backend.events]
        self.assertEqual(names, ["lookup_employee", "submit_entry"])


def submit(backend: TimesheetBackend, **overrides):
    row = {"employee_id": "emp_001", "work_date": "2026-11-13", "hours": 8, "job_code": "J100"}
    row.update(overrides)
    return backend.submit_entry(**row)


def codes(receipt) -> set[str]:
    return {p.code for p in receipt.problems}


class OvertimeApprovalTests(unittest.TestCase):
    def test_a_tool_call_cannot_grant_approval(self) -> None:
        with self.assertRaises(TypeError):
            submit(make_backend(), hours=12, overtime_approved=True)

    def test_approval_covers_only_the_approved_hours(self) -> None:
        backend = make_backend(OvertimeApproval("emp_001", "2026-11-13", 1))
        self.assertIn("overtime_not_approved", codes(submit(backend, hours=10)))
        self.assertTrue(submit(backend, hours=9).accepted)

    def test_approval_does_not_carry_to_another_day_or_employee(self) -> None:
        backend = make_backend(OvertimeApproval("emp_001", "2026-11-13", 4))
        self.assertFalse(submit(backend, hours=10, work_date="2026-11-12").accepted)
        self.assertFalse(submit(backend, hours=10, employee_id="emp_003").accepted)
        self.assertEqual(backend.ledger, [])

    def test_approval_with_an_unreadable_date_is_refused(self) -> None:
        with self.assertRaises(ValueError):
            make_backend(OvertimeApproval("emp_001", "yesterday", 1))


class DailyLimitTests(unittest.TestCase):
    def test_overtime_counts_hours_across_jobs(self) -> None:
        backend = make_backend()
        self.assertTrue(submit(backend).accepted)
        second = submit(backend, job_code="J300")
        self.assertIn("overtime_not_approved", codes(second))
        self.assertEqual(len(backend.ledger), 1)

    def test_approved_split_day_records_overtime_once(self) -> None:
        backend = make_backend(OvertimeApproval("emp_001", "2026-11-13", 2))
        submit(backend, hours=5)
        submit(backend, hours=5, job_code="J300")
        self.assertEqual([e.overtime_hours for e in backend.ledger], [0.0, 2.0])

    def test_daily_maximum_counts_hours_across_jobs(self) -> None:
        backend = make_backend(OvertimeApproval("emp_001", "2026-11-13", 16))
        self.assertTrue(submit(backend, hours=10).accepted)
        self.assertTrue(submit(backend, hours=6, job_code="J300").accepted)
        third = submit(backend, hours=0.25, job_code="J400")
        self.assertIn("hours_too_large", codes(third))

    def test_each_day_is_counted_on_its_own(self) -> None:
        backend = make_backend()
        self.assertTrue(submit(backend).accepted)
        self.assertTrue(submit(backend, work_date="2026-11-12").accepted)

    def test_non_numeric_hours_are_rejected_not_raised(self) -> None:
        for bad in ("eight", None, True, float("nan"), float("inf")):
            with self.subTest(hours=bad):
                self.assertIn("bad_hours", codes(submit(make_backend(), hours=bad)))


class DuplicateTests(unittest.TestCase):
    def test_date_spelling_does_not_bypass_the_duplicate_check(self) -> None:
        for spelling in ("2026-11-13T00:00:00", "2026-11-13T17:30:00"):
            with self.subTest(spelling=spelling):
                backend = make_backend()
                submit(backend, hours=4)
                self.assertEqual(codes(submit(backend, hours=4, work_date=spelling)), {"duplicate_entry"})
                self.assertEqual(len(backend.ledger), 1)

    def test_rows_are_stored_with_one_date_spelling(self) -> None:
        backend = make_backend()
        submit(backend, work_date="2026-11-3")
        self.assertEqual(backend.ledger[0].work_date, "2026-11-03")

    def test_restated_row_is_a_duplicate_not_overtime(self) -> None:
        backend = make_backend()
        submit(backend)
        self.assertEqual(codes(submit(backend)), {"duplicate_entry"})

    def test_reused_key_with_a_different_row_is_rejected(self) -> None:
        backend = make_backend()
        submit(backend, hours=4, idempotency_key="k")
        second = submit(backend, hours=3, job_code="J300", idempotency_key="k")
        self.assertFalse(second.accepted)
        self.assertEqual(codes(second), {"idempotency_conflict"})
        self.assertEqual(len(backend.ledger), 1)

    def test_replay_survives_a_different_date_spelling(self) -> None:
        backend = make_backend()
        first = submit(backend, idempotency_key="k")
        again = submit(backend, work_date="2026-11-13T00:00:00", idempotency_key="k")
        self.assertEqual(first.entry_id, again.entry_id)
        self.assertEqual(len(backend.ledger), 1)


if __name__ == "__main__":
    unittest.main()
