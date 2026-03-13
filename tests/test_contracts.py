from __future__ import annotations

import pytest
from pydantic import ValidationError

from ai_reactivation_specialist.contracts import (
    Channel,
    ContactProfile,
    CRMProviderKind,
    DraftArtifact,
    InboundMessage,
    MessagingProviderKind,
    OutboundReactivationRequest,
    ReactivationResult,
    ReplyReactivationRequest,
)


def test_outbound_request_rejects_missing_email_for_email_channel() -> None:
    with pytest.raises(ValidationError, match="email channel requires"):
        OutboundReactivationRequest(
            tenant_id="tenant-123",
            crm_provider=CRMProviderKind.HUBSPOT,
            messaging_provider=MessagingProviderKind.GMAIL,
            composio_entity_id="entity-123",
            allowed_channels=[Channel.EMAIL],
            contact=ContactProfile(
                external_id="contact-123",
                first_name="Jane",
                last_name="Doe",
            ),
        )


def test_reply_request_requires_thread_context_for_email_replies() -> None:
    with pytest.raises(ValidationError, match="email replies require"):
        ReplyReactivationRequest(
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
                body="Too expensive right now",
                provider_message_id="message-1",
            ),
        )


def test_reactivation_result_defaults_to_review_required() -> None:
    result = ReactivationResult(
        request_id="req-123",
        tenant_id="tenant-123",
        mode="outbound",
        recommended_channel=Channel.EMAIL,
        drafts=[
            DraftArtifact(
                channel=Channel.EMAIL,
                provider="gmail",
                draft_id="draft-123",
                subject="We'd love to have you back",
                body="Checking in on your maintenance plan.",
            )
        ],
    )

    assert result.human_review_required is True
    assert result.drafts[0].channel is Channel.EMAIL
