from __future__ import annotations

from ai_reactivation_specialist.contracts import (
    Channel,
    ContactProfile,
    CRMProviderKind,
    MessagingProviderKind,
    OutboundReactivationRequest,
    ReactivationResult,
    ReplyReactivationRequest,
    InboundMessage,
)
from ai_reactivation_specialist.reasoning import ReactivationReasoningFlow


class StubReasoner:
    def process_outbound(self, request: OutboundReactivationRequest) -> ReactivationResult:
        return ReactivationResult(
            request_id="req-outbound",
            tenant_id=request.tenant_id,
            mode="outbound",
            recommended_channel=Channel.EMAIL,
            contact_segment="loyal_but_lapsed",
        )

    def process_reply(self, request: ReplyReactivationRequest) -> ReactivationResult:
        return ReactivationResult(
            request_id="req-reply",
            tenant_id=request.tenant_id,
            mode="reply",
            recommended_channel=request.channel,
            churn_reason="price",
        )


def test_flow_routes_outbound_requests() -> None:
    request = OutboundReactivationRequest(
        tenant_id="tenant-123",
        crm_provider=CRMProviderKind.HUBSPOT,
        messaging_provider=MessagingProviderKind.GMAIL,
        composio_entity_id="entity-123",
        allowed_channels=[Channel.EMAIL],
        contact=ContactProfile(
            external_id="contact-123",
            first_name="Jane",
            last_name="Doe",
            email="jane@example.com",
        ),
    )

    flow = ReactivationReasoningFlow(reasoner=StubReasoner())
    result = flow.kickoff(inputs={"mode": "outbound", "request": request.model_dump(mode="json")})

    assert result.request_id == "req-outbound"
    assert flow.state.mode == "outbound"
    assert flow.state.outbound_request is not None


def test_flow_routes_reply_requests() -> None:
    request = ReplyReactivationRequest(
        tenant_id="tenant-123",
        crm_provider=CRMProviderKind.HUBSPOT,
        messaging_provider=MessagingProviderKind.GMAIL,
        composio_entity_id="entity-123",
        channel=Channel.EMAIL,
        contact=ContactProfile(
            external_id="contact-123",
            first_name="Jane",
            last_name="Doe",
            email="jane@example.com",
        ),
        inbound_message=InboundMessage(
            body="Too expensive",
            provider_message_id="message-123",
            provider_thread_id="thread-123",
        ),
        provider_thread_id="thread-123",
    )

    flow = ReactivationReasoningFlow(reasoner=StubReasoner())
    result = flow.kickoff(inputs={"mode": "reply", "request": request.model_dump(mode="json")})

    assert result.request_id == "req-reply"
    assert flow.state.mode == "reply"
    assert flow.state.reply_request is not None
