"""What the model is allowed to ask the backend for.

No API key or google-genai package needed: the tool layer is exercised directly.
"""

from __future__ import annotations

import sys
import types
import unittest
from unittest import mock

import evals  # noqa: F401  (puts src/ on sys.path)

from evals.agents.gemini import GeminiAgent, _tool_declarations
from evals.loaders import load_roster, load_scenario
from voice_agent.backend import TimesheetBackend


class Recorder:
    """Stands in for any google-genai type and keeps what it was built with."""

    def __init__(self, **kwargs) -> None:
        self.__dict__.update(kwargs)


def declared_tools() -> dict[str, Recorder]:
    fake_types = types.ModuleType("google.genai.types")
    fake_types.Schema = Recorder
    fake_types.FunctionDeclaration = Recorder
    genai = types.ModuleType("google.genai")
    genai.types = fake_types
    google = types.ModuleType("google")
    google.genai = genai
    modules = {"google": google, "google.genai": genai, "google.genai.types": fake_types}
    with mock.patch.dict(sys.modules, modules):
        return {tool.name: tool for tool in _tool_declarations()}


def agent_on_a_fresh_call() -> GeminiAgent:
    roster = load_roster()
    agent = GeminiAgent()
    agent.backend = TimesheetBackend(
        roster.employees, roster.jobs, today=load_scenario("S01").today
    )
    return agent


ROW = {"employee_id": "emp_001", "work_date": "2026-11-13", "hours": 8, "job_code": "J100"}


class SubmitToolTests(unittest.TestCase):
    def test_model_is_not_offered_an_approval_argument(self) -> None:
        parameters = declared_tools()["submit_entry"].parameters
        self.assertNotIn("overtime_approved", parameters.properties)
        self.assertNotIn("overtime_approved", parameters.required)

    def test_approval_sent_by_the_model_is_ignored(self) -> None:
        agent = agent_on_a_fresh_call()
        result = agent._dispatch("submit_entry", {**ROW, "hours": 12, "overtime_approved": True})
        self.assertFalse(result["accepted"])
        self.assertEqual(agent.backend.ledger, [])

    def test_bad_hours_from_the_model_are_rejected_not_raised(self) -> None:
        agent = agent_on_a_fresh_call()
        result = agent._dispatch("submit_entry", {**ROW, "hours": "eight"})
        self.assertFalse(result["accepted"])
        self.assertEqual(result["problems"][0]["code"], "bad_hours")


if __name__ == "__main__":
    unittest.main()
