"""The shipping agent, under test: the same Conversation the app and phone use."""

from __future__ import annotations

from voice_agent.conversation import Conversation, Reply

from .base import AgentTurn, AgentUnderTest


class RulesAgent(AgentUnderTest):
    name = "rules"

    def reset(self, scenario, backend, employees, jobs) -> None:
        super().reset(scenario, backend, employees, jobs)
        self._conversation = Conversation(backend, scenario.today)

    def opening(self) -> AgentTurn:
        return self._turn(self._conversation.opening())

    def respond(self, caller_text: str) -> AgentTurn:
        return self._turn(self._conversation.hear(caller_text))

    def _turn(self, reply: Reply) -> AgentTurn:
        return self.say(reply.text, reply.kind)
