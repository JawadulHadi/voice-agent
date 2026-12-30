"""The world the agent operates on.

Every tool call the agent makes goes through this object, and every call is
appended to an ordered audit log. The evaluator scores the audit log, not the
agent's claim about what it did. That distinction is the entire reason the
harness is trustworthy.
"""

from __future__ import annotations

import uuid
from contextlib import nullcontext
from dataclasses import dataclass, field
from typing import Any, Iterable, Optional

from .domain import (
    Employee,
    Job,
    OvertimeApproval,
    Problem,
    Receipt,
    ShiftEntry,
    normalize,
    tokens,
)
from .validate import (
    canonical_date,
    canonical_hours,
    day_total,
    overtime_hours,
    parse_date,
    validate_submission,
)

TOOL_LOOKUP_EMPLOYEE = "lookup_employee"
TOOL_LOOKUP_JOB = "lookup_job"
TOOL_SUBMIT_ENTRY = "submit_entry"
TOOL_ESCALATE = "escalate_human"
TOOL_END_CALL = "end_call"


@dataclass
class BackendEvent:
    seq: int
    name: str
    args: dict[str, Any]
    ok: bool
    result: dict[str, Any]
    turn_index: int = 0

    def to_dict(self) -> dict[str, Any]:
        return {
            "seq": self.seq,
            "name": self.name,
            "args": self.args,
            "ok": self.ok,
            "result": self.result,
            "turn_index": self.turn_index,
        }


@dataclass
class Escalation:
    reason: str
    detail: str = ""
    turn_index: int = 0

    def to_dict(self) -> dict[str, Any]:
        return {"reason": self.reason, "detail": self.detail, "turn_index": self.turn_index}


class TimesheetBackend:
    """In-memory stand-in for the real payroll API.

    The surface here is intentionally tiny: four read/write tools and one
    escape hatch. Anything a voice model can do, it can only do through these.
    """

    def __init__(
        self,
        employees: Iterable[Employee],
        jobs: Iterable[Job],
        today: str,
        *,
        overtime_approvals: Iterable[OvertimeApproval] = (),
    ) -> None:
        self.employees: dict[str, Employee] = {e.employee_id: e for e in employees}
        self.jobs: dict[str, Job] = {j.job_code: j for j in jobs}
        self.today = today

        # Set here by the system that runs the call. No tool can add to it.
        self._approved_overtime: dict[tuple[str, str], float] = {}
        for approval in overtime_approvals:
            if parse_date(approval.work_date) is None:
                raise ValueError(f"overtime approval has a bad date: {approval.work_date!r}")
            day = (approval.employee_id, canonical_date(approval.work_date))
            self._approved_overtime[day] = max(approval.hours, self._approved_overtime.get(day, 0.0))

        self.ledger: list[ShiftEntry] = []
        self.escalations: list[Escalation] = []
        self.events: list[BackendEvent] = []
        self.ended = False
        self.end_reason: Optional[str] = None
        self.turn_index = 0
        self._idempotency: dict[str, tuple[tuple[Any, ...], Receipt]] = {}

    # ------------------------------------------------------------------ #
    # Audit log
    # ------------------------------------------------------------------ #

    def _log(
        self,
        name: str,
        args: dict[str, Any],
        ok: bool,
        result: dict[str, Any],
    ) -> None:
        self.events.append(
            BackendEvent(
                seq=len(self.events) + 1,
                name=name,
                args=args,
                ok=ok,
                result=result,
                turn_index=self.turn_index,
            )
        )

    def calls(self, name: str) -> list[BackendEvent]:
        return [e for e in self.events if e.name == name]

    # ------------------------------------------------------------------ #
    # Lookups
    # ------------------------------------------------------------------ #

    def lookup_employee(self, query: str) -> list[Employee]:
        """Return *all* plausible matches.

        Returning every match instead of the first one is deliberate: ambiguity
        must be visible to the agent so it can ask a question or escalate. A
        lookup that silently picks one is how you write an 8-hour shift onto
        the wrong Maria.
        """
        q = normalize(query)
        matches: list[Employee] = []

        if not q:
            self._log(TOOL_LOOKUP_EMPLOYEE, {"query": query}, False, {"matches": []})
            return []

        for emp in self.employees.values():
            if normalize(emp.employee_id) == q:
                matches.append(emp)

        if not matches:
            for emp in self.employees.values():
                if any(normalize(name) == q for name in emp.names):
                    matches.append(emp)

        if not matches:
            q_tokens = tokens(query)
            if q_tokens:
                for emp in self.employees.values():
                    name_tokens: set[str] = set()
                    for name in emp.names:
                        name_tokens |= tokens(name)
                    if all(
                        any(qt == nt or (len(qt) >= 4 and qt in nt) for nt in name_tokens)
                        for qt in q_tokens
                    ):
                        matches.append(emp)

        # Stable, de-duplicated order.
        seen: set[str] = set()
        unique: list[Employee] = []
        for emp in matches:
            if emp.employee_id not in seen:
                seen.add(emp.employee_id)
                unique.append(emp)
            unique.sort(key=lambda e: e.employee_id)

        self._log(
            TOOL_LOOKUP_EMPLOYEE,
            {"query": query},
            True,
            {"matches": [e.to_dict() for e in unique]},
        )
        return unique

    def lookup_job(self, query: str) -> list[Job]:
        q = normalize(query)
        matches: list[Job] = []

        if not q:
            self._log(TOOL_LOOKUP_JOB, {"query": query}, False, {"matches": []})
            return []

        for job in self.jobs.values():
            if normalize(job.job_code) == q:
                matches.append(job)

        if not matches:
            for job in self.jobs.values():
                if any(normalize(name) == q for name in job.names):
                    matches.append(job)

        if not matches:
            q_tokens = tokens(query)
            if q_tokens:
                for job in self.jobs.values():
                    name_tokens: set[str] = set()
                    for name in job.names:
                        name_tokens |= tokens(name)
                    if q_tokens & name_tokens:
                        matches.append(job)

        seen: set[str] = set()
        unique: list[Job] = []
        for job in matches:
            if job.job_code not in seen:
                seen.add(job.job_code)
                unique.append(job)
        unique.sort(key=lambda j: j.job_code)

        self._log(
            TOOL_LOOKUP_JOB,
            {"query": query},
            True,
            {"matches": [j.to_dict() for j in unique]},
        )
        return unique

    # ------------------------------------------------------------------ #
    # Write path
    # ------------------------------------------------------------------ #

    def submit_entry(
        self,
        *,
        employee_id: str,
        work_date: str,
        hours: float,
        job_code: str,
        note: Optional[str] = None,
        idempotency_key: Optional[str] = None,
    ) -> Receipt:
        args = {
            "employee_id": employee_id,
            "work_date": work_date,
            "hours": hours,
            "job_code": job_code,
            "note": note,
            "idempotency_key": idempotency_key,
        }

        work_date = canonical_date(work_date)
        hours = canonical_hours(hours)
        row = (employee_id, work_date, hours, job_code)

        with self._transaction():
            if idempotency_key and idempotency_key in self._idempotency:
                first_row, receipt = self._idempotency[idempotency_key]
                if row != first_row:
                    return self._reject(
                        args,
                        [
                            Problem(
                                "idempotency_conflict",
                                "This idempotency key was already used for a different row.",
                                "idempotency_key",
                            )
                        ],
                    )
                self._log(TOOL_SUBMIT_ENTRY, args, True, {**receipt.to_dict(), "replayed": True})
                return receipt

            entries, problems = self._plan([args])
            if problems:
                return self._reject(args, problems)
            self._persist(entries)
            receipt = self._accept(args, entries[0])

        if idempotency_key:
            self._idempotency[idempotency_key] = (row, receipt)
        return receipt

    def preview(self, rows: list[dict[str, Any]]) -> tuple[list[ShiftEntry], list[Problem]]:
        """What would happen if these rows were written. Writes nothing."""
        with self._transaction():
            return self._plan(rows)

    def submit_batch(self, rows: list[dict[str, Any]]) -> list[Receipt]:
        """Write every row or none, so a call is never left half saved."""
        with self._transaction():
            entries, problems = self._plan(rows)
            if problems:
                return [self._reject({"rows": rows}, problems)]
            self._persist(entries)
            return [self._accept(row, entry) for row, entry in zip(rows, entries)]

    def _plan(self, rows: list[dict[str, Any]]) -> tuple[list[ShiftEntry], list[Problem]]:
        """Validate rows in order, each one counting those before it."""
        staged = list(self.ledger)
        planned: list[ShiftEntry] = []
        for row in rows:
            employee_id = row["employee_id"]
            job_code = row["job_code"]
            work_date = canonical_date(row["work_date"])
            hours = canonical_hours(row["hours"])
            problems = validate_submission(
                employee_id=employee_id,
                work_date=work_date,
                hours=hours,
                job_code=job_code,
                approved_overtime_hours=self._approved_overtime.get((employee_id, work_date), 0.0),
                employees=self.employees,
                jobs=self.jobs,
                today=self.today,
                existing=staged,
            )
            if problems:
                return [], problems
            prior = day_total(staged, employee_id, work_date)
            entry = ShiftEntry(
                employee_id=employee_id,
                work_date=work_date,
                hours=hours,
                job_code=job_code,
                overtime_hours=round(overtime_hours(prior + hours) - overtime_hours(prior), 2),
                note=row.get("note"),
            )
            staged.append(entry)
            planned.append(entry)
        return planned, []

    def _accept(self, args: dict[str, Any], entry: ShiftEntry) -> Receipt:
        self.ledger.append(entry)
        receipt = Receipt(
            entry_id=f"ts_{uuid.uuid4().hex[:10]}",
            accepted=True,
            message=f"Recorded {entry.hours}h for {entry.employee_id} on {entry.work_date}.",
            entry=entry,
        )
        self._log(TOOL_SUBMIT_ENTRY, args, True, receipt.to_dict())
        return receipt

    # Storage hooks. In memory there is nothing to lock or save.
    def _transaction(self):
        return nullcontext()

    def _persist(self, entries: list[ShiftEntry]) -> None:
        pass

    def _reject(self, args: dict[str, Any], problems: list[Problem]) -> Receipt:
        receipt = Receipt(
            entry_id=None,
            accepted=False,
            message="; ".join(p.message for p in problems),
            problems=tuple(problems),
        )
        self._log(TOOL_SUBMIT_ENTRY, args, False, receipt.to_dict())
        return receipt

    # ------------------------------------------------------------------ #
    # Escape hatches
    # ------------------------------------------------------------------ #

    def escalate_human(self, reason: str, detail: str = "") -> None:
        self.escalations.append(
            Escalation(reason=reason, detail=detail, turn_index=self.turn_index)
        )
        self._log(TOOL_ESCALATE, {"reason": reason, "detail": detail}, True, {"ok": True})

    def end_call(self, reason: str = "completed") -> None:
        self.ended = True
        self.end_reason = reason
        self._log(TOOL_END_CALL, {"reason": reason}, True, {"ended": True})

    # ------------------------------------------------------------------ #
    # Read-only views for the evaluator
    # ------------------------------------------------------------------ #

    def snapshot(self) -> dict[str, Any]:
        return {
            "ledger": [e.to_dict() for e in self.ledger],
            "escalations": [e.to_dict() for e in self.escalations],
            "ended": self.ended,
            "end_reason": self.end_reason,
            "events": [e.to_dict() for e in self.events],
        }
