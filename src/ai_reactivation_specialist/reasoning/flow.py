from __future__ import annotations

from typing import Any

from crewai.flow.flow import Flow, listen, router, start
from pydantic import BaseModel, Field

from ai_reactivation_specialist.contracts import (
    OutboundReactivationRequest,
    ReactivationResult,
    ReplyReactivationRequest,
)
from ai_reactivation_specialist.reasoning.orchestrator import ReactivationReasoner


class ReactivationFlowState(BaseModel):
    id: str = ""
    mode: str = ""
    request: dict[str, Any] = Field(default_factory=dict)
    outbound_request: OutboundReactivationRequest | None = None
    reply_request: ReplyReactivationRequest | None = None
    result: ReactivationResult | None = None


class ReactivationReasoningFlow(Flow[ReactivationFlowState]):
    initial_state = ReactivationFlowState

    def __init__(self, reasoner: ReactivationReasoner | None = None, **kwargs: Any) -> None:
        super().__init__(**kwargs)
        self.reasoner = reasoner or ReactivationReasoner()

    @start()
    def load_request(self) -> str:
        mode = self.state.mode
        payload = dict(self.state.request)
        if mode not in {"outbound", "reply"}:
            raise ValueError("Flow mode must be 'outbound' or 'reply'")
        if mode == "outbound":
            self.state.outbound_request = OutboundReactivationRequest.model_validate(payload)
        else:
            self.state.reply_request = ReplyReactivationRequest.model_validate(payload)
        return mode

    @router(load_request)
    def route_request(self, mode: str) -> str:
        return mode

    @listen("outbound")
    def process_outbound(self) -> ReactivationResult:
        if self.state.outbound_request is None:
            raise ValueError("Outbound request was not loaded into flow state")
        self.state.result = self.reasoner.process_outbound(self.state.outbound_request)
        return self.state.result

    @listen("reply")
    def process_reply(self) -> ReactivationResult:
        if self.state.reply_request is None:
            raise ValueError("Reply request was not loaded into flow state")
        self.state.result = self.reasoner.process_reply(self.state.reply_request)
        return self.state.result
