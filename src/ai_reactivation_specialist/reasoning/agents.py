from __future__ import annotations

import os
from dataclasses import dataclass
from typing import Type

from crewai import Agent
from pydantic import BaseModel


@dataclass(frozen=True)
class ReasoningAgentSpec:
    role_id: str
    role: str
    goal: str
    backstory: str
    response_format: Type[BaseModel]
    reasoning: bool = False
    inject_date: bool = True
    verbose: bool = False


DEFAULT_MODEL = os.getenv("MODEL") or os.getenv("OPENAI_MODEL_NAME") or "openai/gpt-4o-mini"


class ReasoningAgentFactory:
    def __init__(self, llm_model: str | None = None) -> None:
        self.llm_model = llm_model or DEFAULT_MODEL

    def create(self, spec: ReasoningAgentSpec) -> Agent:
        return Agent(
            role=spec.role,
            goal=spec.goal,
            backstory=spec.backstory,
            llm=self.llm_model,
            reasoning=spec.reasoning,
            inject_date=spec.inject_date,
            allow_delegation=False,
            verbose=spec.verbose,
        )
