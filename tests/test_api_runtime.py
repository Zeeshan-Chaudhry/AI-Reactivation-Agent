from __future__ import annotations

from datetime import datetime

from fastapi.testclient import TestClient

from ai_reactivation_specialist.app import create_app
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
from ai_reactivation_specialist.persistence import SQLiteReactivationStore
from ai_reactivation_specialist.runtime import OrchestratorRuntime


class FakeRuntime(OrchestratorRuntime):
    def __init__(self) -> None:
        self.outbound_calls = 0
        self.reply_calls = 0

    def ready(self) -> bool:
        return True

    def handle_outbound(
        self, request: OutboundReactivationRequest
    ) -> ReactivationResult:
        self.outbound_calls += 1
        return ReactivationResult(
            request_id="outbound-1",
            tenant_id=request.tenant_id,
            mode="outbound",
            recommended_channel=Channel.EMAIL,
            message_brief="Offer a maintenance reminder.",
            drafts=[
                DraftArtifact(
                    channel=Channel.EMAIL,
                    provider="gmail",
                    draft_id="draft-outbound-1",
                    subject="A quick follow-up",
                    body="Would you like to schedule a maintenance visit?",
                )
            ],
        )

    def handle_reply(self, request: ReplyReactivationRequest) -> ReactivationResult:
        self.reply_calls += 1
        return ReactivationResult(
            request_id="reply-1",
            tenant_id=request.tenant_id,
            mode="reply",
            recommended_channel=request.channel,
            message_brief="Offer the loyalty discount and acknowledge the concern.",
            drafts=[
                DraftArtifact(
                    channel=request.channel,
                    provider="gmail",
                    draft_id="draft-reply-1",
                    subject="Re: Your note",
                    body="I can offer a loyalty discount on the next service.",
                )
            ],
        )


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
            last_purchase_at=datetime(2025, 1, 1),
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
        ),
    )


def test_health_endpoint_reports_ok(tmp_path) -> None:
    app = create_app(
        runtime=FakeRuntime(),
        store=SQLiteReactivationStore(tmp_path / "state.db"),
    )

    response = TestClient(app).get("/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_ready_endpoint_reflects_runtime_and_store_health(tmp_path) -> None:
    app = create_app(
        runtime=FakeRuntime(),
        store=SQLiteReactivationStore(tmp_path / "state.db"),
    )

    response = TestClient(app).get("/ready")

    assert response.status_code == 200
    assert response.json() == {"status": "ready"}


def test_outbound_endpoint_returns_result_and_persists_it(tmp_path) -> None:
    runtime = FakeRuntime()
    store = SQLiteReactivationStore(tmp_path / "state.db")
    client = TestClient(create_app(runtime=runtime, store=store))

    response = client.post(
        "/reactivation/outbound",
        json=build_outbound_request().model_dump(mode="json"),
    )

    assert response.status_code == 200
    assert response.json()["request_id"] == "outbound-1"
    assert runtime.outbound_calls == 1
    assert store.list_results_for_contact("tenant-123", "contact-123")[0].request_id == "outbound-1"


def test_reply_endpoint_returns_result_and_persists_it(tmp_path) -> None:
    runtime = FakeRuntime()
    store = SQLiteReactivationStore(tmp_path / "state.db")
    client = TestClient(create_app(runtime=runtime, store=store))

    response = client.post(
        "/reactivation/reply",
        json=build_reply_request().model_dump(mode="json"),
    )

    assert response.status_code == 200
    assert response.json()["request_id"] == "reply-1"
    assert runtime.reply_calls == 1
    assert store.list_results_for_contact("tenant-123", "contact-123")[0].request_id == "reply-1"
