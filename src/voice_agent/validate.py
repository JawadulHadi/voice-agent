"""Deterministic write-path validation.

This module exists because the whole point of Voice Agent is that the voice
model never gets to decide whether a timesheet is legal. The model's job is to
collect and confirm; *this* file's job is to say no.
"""

from __future__ import annotations

from datetime import date, datetime
from math import isfinite

from .domain import (
    HOURS_MAX,
    HOURS_MIN,
    OT_THRESHOLD_HOURS,
    Employee,
    Job,
    Problem,
    ShiftEntry,
)

VALID_DATE_FORMATS = ("%Y-%m-%d", "%Y-%m-%dT%H:%M:%S")


def parse_date(value: str) -> date | None:
    for fmt in VALID_DATE_FORMATS:
        try:
            return datetime.strptime(value, fmt).date()
        except (TypeError, ValueError):
            continue
    return None


def canonical_date(value: str) -> str:
    """One spelling per day, so rows and approvals compare correctly.

    An unreadable value is returned unchanged, for validation to reject.
    """
    parsed = parse_date(value)
    return parsed.isoformat() if parsed else value


def canonical_hours(value: object) -> object:
    """Round a number to the stored precision. Anything else passes through."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return value
    return round(float(value), 2)


def day_total(existing: list[ShiftEntry], employee_id: str, work_date: str) -> float:
    """Hours already recorded for one employee on one day, across all jobs."""
    return round(
        sum(
            e.hours
            for e in existing
            if e.employee_id == employee_id and e.work_date == work_date
        ),
        2,
    )


def overtime_hours(total: float) -> float:
    """Overtime contained in a day's total."""
    return round(max(0.0, total - OT_THRESHOLD_HOURS), 2)


def validate_submission(
    *,
    employee_id: str,
    work_date: str,
    hours: float,
    job_code: str,
    approved_overtime_hours: float,
    employees: dict[str, Employee],
    jobs: dict[str, Job],
    today: str,
    existing: list[ShiftEntry],
) -> list[Problem]:
    """Return every problem with a proposed submission. Empty list == valid.

    Hour limits apply to the employee's whole day, not to the row on its own.
    """
    work_date = canonical_date(work_date)
    hours = canonical_hours(hours)
    problems: list[Problem] = []

    employee = employees.get(employee_id)
    if employee is None:
        problems.append(
            Problem("unknown_employee", f"No employee with id {employee_id!r}.", "employee_id")
        )
    elif not employee.active:
        problems.append(
            Problem(
                "inactive_employee",
                f"{employee.full_name} is not active in the roster. Escalate to a human.",
                "employee_id",
            )
        )

    if job_code not in jobs:
        problems.append(
            Problem("unknown_job", f"No job with code {job_code!r}.", "job_code")
        )

    parsed = parse_date(work_date)
    today_parsed = parse_date(today)
    if parsed is None:
        problems.append(
            Problem("bad_date", f"{work_date!r} is not a valid ISO date.", "work_date")
        )
    else:
        if today_parsed and parsed > today_parsed:
            problems.append(
                Problem("future_date", "Timesheets cannot be recorded for future dates.", "work_date")
            )

    if not isinstance(hours, float) or not isfinite(hours):
        problems.append(Problem("bad_hours", "Hours must be a number.", "hours"))
        return problems
    if hours < HOURS_MIN:
        problems.append(
            Problem("hours_too_small", f"Hours must be at least {HOURS_MIN}.", "hours")
        )

    # A restated row is a duplicate, not extra hours, so this check comes first.
    if not problems and any(
        e.employee_id == employee_id and e.work_date == work_date and e.job_code == job_code
        for e in existing
    ):
        return [
            Problem(
                "duplicate_entry",
                "A timesheet entry already exists for this employee, date and job.",
                "job_code",
            )
        ]

    total = round(day_total(existing, employee_id, work_date) + hours, 2)
    if total > HOURS_MAX:
        problems.append(
            Problem(
                "hours_too_large",
                f"{total} hours on {work_date} exceeds the {HOURS_MAX}-hour daily maximum. Escalate.",
                "hours",
            )
        )

    overtime = overtime_hours(total)
    if overtime > approved_overtime_hours:
        problems.append(
            Problem(
                "overtime_not_approved",
                f"{overtime}h of overtime on {work_date} exceeds the "
                f"{approved_overtime_hours}h approved. Escalate to a supervisor.",
                "hours",
            )
        )

    if employee is not None and employee.overtime_eligible is False and overtime > 0:
        problems.append(
            Problem(
                "overtime_not_eligible",
                f"{employee.full_name} is not overtime eligible.",
                "hours",
            )
        )

    return problems
