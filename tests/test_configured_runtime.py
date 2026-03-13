from __future__ import annotations

from datetime import datetime
from pathlib import Path

from ai_reactivation_specialist.contracts import (
    CRMContextBundle,
    CRMContextQuery,
    CRMNotePayload,
    CRMProvider,
    CRMProviderKind,
    CRMStatusUpdatePayload,
    CRMUpdate,
    Channel,
    ContactProfile,
    DraftArtifact,
    DraftRequest,
    Incentive,
    MessagingProvider,
    MessagingProviderKind,
    OutboundReactivationRequest,
    PurchaseRecord,
    ReactivationAttempt,
    ReactivationResult,
    ReplyReactivationRequest,
    InboundMessage,
    SupportTicket,
)
from ai_reactivation_specialist.persistence import SQLiteReactivationStore
from ai_reactivation_specialist.runtime import ConfiguredRuntime, UnconfiguredRuntime, build_default_runtime


class FakeCRMProvider(CRMProvider):
    def __init__(self) -> None:
        self.note_payloads: list[CRMNotePayload] = []
        self.status_payloads: list[CRMStatusUpdatePayload] = []

    def fetch_contact_context(self, query: CRMContextQuery) -> CRMContextBundle:
        return CRMContextBundle(
            contact=ContactProfile(
                external_id=query.external_id or "contact-123",
                first_name="Jane",
                last_name="Doe",
                email=query.email,
                company_name="Example Co",
                last_purchase_at=datetime(2025, 1, 15),
            ),
            purchase_history=[
                PurchaseRecord(
                    external_id="purchase-1",
                    product_name="Kitchen Remodel",
                    amount=1800.0,
                )
            ],
            support_history=[
                SupportTicket(
                    external_id="ticket-1",
                    subject="Maintenance question",
                    status="resolved",
                )
            ],
            prior_attempts=[
                ReactivationAttempt(
                    external_id="attempt-1",
                    channel=Channel.EMAIL,
                    status="drafted",
                    summary="Prior draft generated",
                )
            ],
            known_incentives=[
                Incentive(
                    code="SAVE10",
                    description="Loyalty offer",
                    percent_off=10.0,
                )
            ],
        )

    def add_reactivation_note(self, payload: CRMNotePayload) -> CRMUpdate:
        self.note_payloads.append(payload)
        return CRMUpdate(
            provider="hubspot",
            action="add_note",
            external_id="note-123",
            status="success",
        )

    def update_reactivation_status(self, payload: CRMStatusUpdatePayload) -> CRMUpdate:
        self.status_payloads.append(payload)
        return CRMUpdate(
            provider="hubspot",
            action="update_status",
            external_id=payload.contact_external_id,
            status="success",
            metadata={"status": payload.status},
        )

    def lookup_incentives(self, query: CRMContextQuery) -> list[Incentive]:
        return [Incentive(code="SAVE10", description="Loyalty offer", percent_off=10.0)]


class FakeMessagingProvider(MessagingProvider):
    def __init__(self) -> None:
        self.outbound_requests: list[DraftRequest] = []
        self.reply_requests: list[DraftRequest] = []

    def create_outbound_draft(self, request: DraftRequest) -> DraftArtifact:
        self.outbound_requests.append(request)
        return DraftArtifact(
            channel=request.channel,
            provider="gmail",
            draft_id="draft-outbound-123",
            subject=request.subject,
            body=request.body,
            to=request.recipient_email,
        )

    def create_reply_draft(self, request: DraftRequest) -> DraftArtifact:
        self.reply_requests.append(request)
        return DraftArtifact(
            channel=request.channel,
            provider="gmail",
            draft_id="draft-reply-123",
            subject=request.subject,
            body=request.body,
            to=request.recipient_email,
            metadata={"thread_id": request.provider_thread_id},
        )


class FakeFlow:
    def __init__(self, result: ReactivationResult) -> None:
        self.result = result
        self.inputs: list[dict[str, object]] = []

    def kickoff(self, *, inputs: dict[str, object]) -> ReactivationResult:
        self.inputs.append(inputs)
        return self.result.model_copy(deep=True)


def build_outbound_request() -> OutboundReactivationRequest:
    return OutboundReactivationRequest(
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


def build_reply_request() -> ReplyReactivationRequest:
    return ReplyReactivationRequest(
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


def test_configured_runtime_executes_outbound_flow_and_actions(tmp_path: Path) -> None:
    store = SQLiteReactivationStore(tmp_path / "reactivation.db")
    crm_provider = FakeCRMProvider()
    messaging_provider = FakeMessagingProvider()
    flow = FakeFlow(
        ReactivationResult(
            request_id="outbound-123",
            tenant_id="tenant-123",
            mode="outbound",
            recommended_channel=Channel.EMAIL,
            message_brief="Offer a maintenance reminder.",
            drafts=[
                DraftArtifact(
                    channel=Channel.EMAIL,
                    provider="gmail",
                    draft_id="pending_execution",
                    subject="A quick follow-up",
                    body="Would you like to schedule a maintenance visit?",
                    to="jane@example.com",
                )
            ],
            crm_updates=[
                CRMUpdate(
                    provider="crm",
                    action="add_note",
                    status="pending_execution",
                    metadata={"body": "Reactivation in progress"},
                ),
                CRMUpdate(
                    provider="crm",
                    action="update_status",
                    status="pending_execution",
                    metadata={"status_label": "reactivation_in_progress"},
                ),
            ],
        )
    )
    runtime = ConfiguredRuntime(
        crm_providers={CRMProviderKind.HUBSPOT: crm_provider},
        messaging_providers={MessagingProviderKind.GMAIL: messaging_provider},
        store=store,
        flow_factory=lambda: flow,
    )

    result = runtime.handle_outbound(build_outbound_request())

    assert flow.inputs[0]["mode"] == "outbound"
    effective_request = OutboundReactivationRequest.model_validate(flow.inputs[0]["request"])
    assert effective_request.purchase_history[0].product_name == "Kitchen Remodel"
    assert effective_request.prior_attempts[-1].status == "drafted"
    assert result.drafts[0].draft_id == "draft-outbound-123"
    assert result.crm_updates[0].status == "success"
    assert crm_provider.note_payloads[0].body == "Reactivation in progress"
    assert crm_provider.status_payloads[0].status == "reactivation_in_progress"


def test_configured_runtime_suppresses_duplicate_outbound_pending_review(tmp_path: Path) -> None:
    store = SQLiteReactivationStore(tmp_path / "reactivation.db")
    existing = ReactivationResult(
        request_id="existing-123",
        tenant_id="tenant-123",
        mode="outbound",
        recommended_channel=Channel.EMAIL,
        next_step="awaiting_review",
        drafts=[
            DraftArtifact(
                channel=Channel.EMAIL,
                provider="gmail",
                draft_id="draft-existing",
                subject="Existing draft",
                body="Pending review",
                to="jane@example.com",
            )
        ],
    )
    store.save_result(contact_external_id="contact-123", result=existing)
    runtime = ConfiguredRuntime(
        crm_providers={CRMProviderKind.HUBSPOT: FakeCRMProvider()},
        messaging_providers={MessagingProviderKind.GMAIL: FakeMessagingProvider()},
        store=store,
        flow_factory=lambda: FakeFlow(existing),
    )

    result = runtime.handle_outbound(build_outbound_request())

    assert result.status == "suppressed"
    assert result.next_step == "already_pending_review"
    assert result.drafts == []
    assert result.metadata["previous_request_id"] == "existing-123"


def test_configured_runtime_executes_reply_flow_and_threaded_draft(tmp_path: Path) -> None:
    store = SQLiteReactivationStore(tmp_path / "reactivation.db")
    crm_provider = FakeCRMProvider()
    messaging_provider = FakeMessagingProvider()
    flow = FakeFlow(
        ReactivationResult(
            request_id="reply-123",
            tenant_id="tenant-123",
            mode="reply",
            recommended_channel=Channel.EMAIL,
            message_brief="Offer the loyalty discount.",
            drafts=[
                DraftArtifact(
                    channel=Channel.EMAIL,
                    provider="gmail",
                    draft_id="pending_execution",
                    subject="Re: Your question",
                    body="I can offer a loyalty discount on the next service.",
                    to="jane@example.com",
                    metadata={"provider_thread_id": "thread-123"},
                )
            ],
            crm_updates=[
                CRMUpdate(
                    provider="crm",
                    action="add_note",
                    status="pending_execution",
                    metadata={"body": "Customer raised a price objection"},
                ),
                CRMUpdate(
                    provider="crm",
                    action="update_status",
                    status="pending_execution",
                    metadata={"status_label": "reply_ready_for_review"},
                ),
            ],
        )
    )
    runtime = ConfiguredRuntime(
        crm_providers={CRMProviderKind.HUBSPOT: crm_provider},
        messaging_providers={MessagingProviderKind.GMAIL: messaging_provider},
        store=store,
        flow_factory=lambda: flow,
    )

    result = runtime.handle_reply(build_reply_request())

    assert flow.inputs[0]["mode"] == "reply"
    assert messaging_provider.reply_requests[0].provider_thread_id == "thread-123"
    assert result.drafts[0].draft_id == "draft-reply-123"
    assert result.crm_updates[1].metadata["status"] == "reply_ready_for_review"


def test_build_default_runtime_returns_unconfigured_without_api_key(tmp_path: Path) -> None:
    runtime = build_default_runtime(
        composio_api_key=None,
        store=SQLiteReactivationStore(tmp_path / "reactivation.db"),
    )

    assert isinstance(runtime, UnconfiguredRuntime)
