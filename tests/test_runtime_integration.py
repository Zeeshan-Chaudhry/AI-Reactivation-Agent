from __future__ import annotations

from ai_reactivation_specialist.contracts import (
    CRMContextBundle,
    CRMContextQuery,
    CRMNotePayload,
    CRMStatusUpdatePayload,
    CRMUpdate,
    Channel,
    ContactProfile,
    DraftArtifact,
    DraftRequest,
    Incentive,
    MessagingProviderKind,
    OutboundReactivationRequest,
    PurchaseRecord,
    ReactivationResult,
    ReplyReactivationRequest,
    SupportTicket,
    CRMProviderKind,
    InboundMessage,
)
from ai_reactivation_specialist.runtime import ProviderBackedRuntime


class FakeReasoner:
    def __init__(self) -> None:
        self.outbound_request: OutboundReactivationRequest | None = None
        self.reply_request: ReplyReactivationRequest | None = None

    def process_outbound(self, request: OutboundReactivationRequest) -> ReactivationResult:
        self.outbound_request = request
        return ReactivationResult(
            request_id="req-outbound",
            tenant_id=request.tenant_id,
            mode="outbound",
            recommended_channel=Channel.EMAIL,
            message_brief="Maintenance follow-up draft ready.",
            drafts=[
                DraftArtifact(
                    channel=Channel.EMAIL,
                    provider="gmail",
                    draft_id="pending_execution",
                    subject="Kitchen maintenance check",
                    body="Would you like to book a maintenance visit?",
                    to=request.contact.email,
                )
            ],
            crm_updates=[
                CRMUpdate(
                    provider="crm",
                    action="add_note",
                    status="pending_execution",
                    metadata={"body": "Customer marked as loyal but lapsed."},
                ),
                CRMUpdate(
                    provider="crm",
                    action="update_status",
                    status="pending_execution",
                    metadata={"status_label": "reactivation_in_progress"},
                ),
            ],
        )

    def process_reply(self, request: ReplyReactivationRequest) -> ReactivationResult:
        self.reply_request = request
        return ReactivationResult(
            request_id="req-reply",
            tenant_id=request.tenant_id,
            mode="reply",
            recommended_channel=request.channel,
            message_brief="Reply draft ready with loyalty offer.",
            drafts=[
                DraftArtifact(
                    channel=request.channel,
                    provider="gmail",
                    draft_id="pending_execution",
                    subject="Re: Your maintenance options",
                    body="We can offer SAVE15 on your next visit.",
                    to=request.contact.email,
                    metadata={"provider_thread_id": request.provider_thread_id},
                )
            ],
            crm_updates=[
                CRMUpdate(
                    provider="crm",
                    action="add_note",
                    status="pending_execution",
                    metadata={"body": "Customer raised a price objection."},
                ),
                CRMUpdate(
                    provider="crm",
                    action="update_status",
                    status="pending_execution",
                    metadata={"status_label": "reply_ready_for_review"},
                ),
            ],
        )


class FakeCRMProvider:
    def fetch_contact_context(self, query: CRMContextQuery) -> CRMContextBundle:
        return CRMContextBundle(
            contact=ContactProfile(
                external_id=query.external_id or "contact-123",
                first_name="Jane",
                last_name="Doe",
                email=query.email,
                phone=query.phone,
            ),
            purchase_history=[
                PurchaseRecord(external_id="purchase-1", product_name="Kitchen Remodel")
            ],
            support_history=[
                SupportTicket(external_id="ticket-1", subject="Past service", status="resolved")
            ],
            known_incentives=[
                Incentive(code="SAVE15", description="Loyalty discount"),
            ],
        )

    def add_reactivation_note(self, payload: CRMNotePayload) -> CRMUpdate:
        return CRMUpdate(
            provider="hubspot",
            action="add_note",
            external_id="note-1",
            status="success",
            metadata={"body": payload.body},
        )

    def update_reactivation_status(self, payload: CRMStatusUpdatePayload) -> CRMUpdate:
        return CRMUpdate(
            provider="hubspot",
            action="update_status",
            external_id=payload.contact_external_id,
            status="success",
            metadata={"status": payload.status},
        )

    def lookup_incentives(self, query: CRMContextQuery) -> list[Incentive]:
        return [Incentive(code="SAVE15", description="Loyalty discount")]


class FakeMessagingProvider:
    def create_outbound_draft(self, request: DraftRequest) -> DraftArtifact:
        return DraftArtifact(
            channel=request.channel,
            provider="gmail",
            draft_id="draft-outbound-1",
            subject=request.subject,
            body=request.body,
            to=request.recipient_email,
        )

    def create_reply_draft(self, request: DraftRequest) -> DraftArtifact:
        return DraftArtifact(
            channel=request.channel,
            provider="gmail",
            draft_id="draft-reply-1",
            subject=request.subject,
            body=request.body,
            to=request.recipient_email,
            metadata={"provider_thread_id": request.provider_thread_id},
        )


def test_provider_runtime_enriches_outbound_request_and_executes_actions() -> None:
    reasoner = FakeReasoner()
    runtime = ProviderBackedRuntime(
        reasoner=reasoner,
        crm_providers={CRMProviderKind.HUBSPOT: FakeCRMProvider()},
        messaging_providers={MessagingProviderKind.GMAIL: FakeMessagingProvider()},
    )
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

    result = runtime.handle_outbound(request)

    assert reasoner.outbound_request is not None
    assert reasoner.outbound_request.purchase_history[0].product_name == "Kitchen Remodel"
    assert result.drafts[0].draft_id == "draft-outbound-1"
    assert [update.status for update in result.crm_updates] == ["success", "success"]


def test_provider_runtime_enriches_reply_metadata_and_executes_actions() -> None:
    reasoner = FakeReasoner()
    runtime = ProviderBackedRuntime(
        reasoner=reasoner,
        crm_providers={CRMProviderKind.HUBSPOT: FakeCRMProvider()},
        messaging_providers={MessagingProviderKind.GMAIL: FakeMessagingProvider()},
    )
    request = ReplyReactivationRequest(
        tenant_id="tenant-123",
        crm_provider=CRMProviderKind.HUBSPOT,
        messaging_provider=MessagingProviderKind.GMAIL,
        composio_entity_id="entity-123",
        channel=Channel.EMAIL,
        provider_thread_id="thread-123",
        contact=ContactProfile(
            external_id="contact-123",
            first_name="Jane",
            last_name="Doe",
            email="jane@example.com",
        ),
        inbound_message=InboundMessage(
            body="Too expensive right now",
            provider_message_id="message-123",
            provider_thread_id="thread-123",
        ),
    )

    result = runtime.handle_reply(request)

    assert reasoner.reply_request is not None
    assert reasoner.reply_request.metadata["known_incentives"][0]["code"] == "SAVE15"
    assert result.drafts[0].draft_id == "draft-reply-1"
    assert [update.status for update in result.crm_updates] == ["success", "success"]
