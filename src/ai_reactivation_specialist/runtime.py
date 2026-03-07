from __future__ import annotations

from typing import Protocol

from ai_reactivation_specialist.contracts import (
    OutboundReactivationRequest,
    ReactivationResult,
    ReplyReactivationRequest,
)


class OrchestratorRuntime(Protocol):
    def ready(self) -> bool:
        ...

    def handle_outbound(
        self, request: OutboundReactivationRequest
    ) -> ReactivationResult:
        ...

    def handle_reply(self, request: ReplyReactivationRequest) -> ReactivationResult:
        ...


class UnconfiguredRuntime:
    def ready(self) -> bool:
        return False

    def handle_outbound(
        self, request: OutboundReactivationRequest
    ) -> ReactivationResult:
        raise RuntimeError("Reasoning runtime has not been configured")

    def handle_reply(self, request: ReplyReactivationRequest) -> ReactivationResult:
        raise RuntimeError("Reasoning runtime has not been configured")
