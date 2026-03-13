from __future__ import annotations

from typing import Protocol, Type, TypeVar

from crewai import Agent
from pydantic import BaseModel

from ai_reactivation_specialist.reasoning.agents import ReasoningAgentFactory, ReasoningAgentSpec


ResponseModelT = TypeVar("ResponseModelT", bound=BaseModel)


class StructuredAgentRunner(Protocol):
    def run_structured(
        self,
        role: str,
        prompt: str,
        response_format: Type[ResponseModelT],
    ) -> ResponseModelT:
        ...


class CrewAIStructuredRunner:
    def __init__(self, agent_factory: ReasoningAgentFactory) -> None:
        self.agent_factory = agent_factory
        self._agent_specs: dict[str, ReasoningAgentSpec] = {}

    def register(self, spec: ReasoningAgentSpec) -> None:
        self._agent_specs[spec.role_id] = spec

    def run_structured(
        self,
        role: str,
        prompt: str,
        response_format: Type[ResponseModelT],
    ) -> ResponseModelT:
        spec = self._agent_specs[role]
        agent: Agent = self.agent_factory.create(spec)
        result = agent.kickoff(prompt, response_format=response_format)
        if result.pydantic is None:
            raise ValueError(f"Agent {role} did not return structured data")
        return result.pydantic
