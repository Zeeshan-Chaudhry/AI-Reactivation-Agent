from __future__ import annotations

import pytest

from ai_reactivation_specialist.contracts import (
    CRMContextQuery,
    CRMNotePayload,
    CRMProviderKind,
    CRMStatusUpdatePayload,
    Channel,
    ContactProfile,
    DraftRequest,
)
from ai_reactivation_specialist.providers.composio import (
    ComposioConnectedAccount,
    ComposioConnectionResolver,
    ComposioConnectionResolverError,
    ComposioGateway,
    GmailMessagingProvider,
    HubSpotCRMProvider,
)


class FakeGateway(ComposioGateway):
    def __init__(self, connected_accounts=None, search_results=None, execution_results=None):
        self._connected_accounts = connected_accounts or []
        self._search_results = search_results or {}
        self._execution_results = execution_results or {}
        self.search_calls = []
        self.execute_calls = []

    def list_connected_accounts(self, user_id: str) -> list[ComposioConnectedAccount]:
        return list(self._connected_accounts)

    def search_tools(self, user_id: str, query: str, limit: int = 5) -> list[dict]:
        self.search_calls.append((user_id, query, limit))
        return list(self._search_results.get(query, []))

    def execute_tool(self, *, user_id: str, slug: str, arguments: dict) -> dict:
        self.execute_calls.append((user_id, slug, arguments))
        return self._execution_results[slug]


def test_connection_resolver_requires_toolkit_connection() -> None:
    resolver = ComposioConnectionResolver(
        gateway=FakeGateway(
            connected_accounts=[
                ComposioConnectedAccount(id="gmail-1", toolkit_slug="gmail", status="ACTIVE")
            ]
        )
    )

    with pytest.raises(ComposioConnectionResolverError, match="hubspot"):
        resolver.resolve(user_id="tenant-1", toolkit_slug="hubspot")


def test_hubspot_provider_builds_context_from_tool_results() -> None:
    gateway = FakeGateway(
        connected_accounts=[
            ComposioConnectedAccount(id="hubspot-1", toolkit_slug="hubspot", status="ACTIVE")
        ],
        search_results={
            "hubspot contact lookup": [{"slug": "hubspot_lookup_contact"}],
            "hubspot purchase history lookup": [{"slug": "hubspot_lookup_purchases"}],
            "hubspot support ticket lookup": [{"slug": "hubspot_lookup_tickets"}],
            "hubspot prior reactivation lookup": [{"slug": "hubspot_lookup_attempts"}],
            "hubspot incentive lookup": [{"slug": "hubspot_lookup_incentives"}],
        },
        execution_results={
            "hubspot_lookup_contact": {
                "successful": True,
                "error": None,
                "data": {
                    "id": "contact-1",
                    "firstname": "Jane",
                    "lastname": "Doe",
                    "email": "jane@example.com",
                    "phone": "+15555550123",
                    "company": "Example Co",
                },
            },
            "hubspot_lookup_purchases": {
                "successful": True,
                "error": None,
                "data": [
                    {
                        "id": "purchase-1",
                        "product_name": "Kitchen Remodel",
                        "amount": 1200.0,
                    }
                ],
            },
            "hubspot_lookup_tickets": {
                "successful": True,
                "error": None,
                "data": [
                    {"id": "ticket-1", "subject": "Broken hinge", "status": "closed"}
                ],
            },
            "hubspot_lookup_attempts": {
                "successful": True,
                "error": None,
                "data": [{"channel": "email", "status": "drafted"}],
            },
            "hubspot_lookup_incentives": {
                "successful": True,
                "error": None,
                "data": [{"code": "SAVE10", "description": "Loyalty discount"}],
            },
        },
    )
    provider = HubSpotCRMProvider(
        gateway=gateway,
        resolver=ComposioConnectionResolver(gateway),
    )

    bundle = provider.fetch_contact_context(
        CRMContextQuery(
            tenant_id="tenant-1",
            composio_entity_id="entity-1",
            external_id="contact-1",
            email="jane@example.com",
        )
    )

    assert bundle.contact.email == "jane@example.com"
    assert bundle.purchase_history[0].product_name == "Kitchen Remodel"
    assert bundle.support_history[0].subject == "Broken hinge"
    assert bundle.prior_attempts[0].channel is Channel.EMAIL
    assert bundle.known_incentives[0].code == "SAVE10"


def test_hubspot_provider_updates_notes_and_status() -> None:
    gateway = FakeGateway(
        connected_accounts=[
            ComposioConnectedAccount(id="hubspot-1", toolkit_slug="hubspot", status="ACTIVE")
        ],
        search_results={
            "hubspot add note": [{"slug": "hubspot_add_note"}],
            "hubspot update reactivation status": [{"slug": "hubspot_update_status"}],
        },
        execution_results={
            "hubspot_add_note": {
                "successful": True,
                "error": None,
                "data": {"id": "note-1"},
            },
            "hubspot_update_status": {
                "successful": True,
                "error": None,
                "data": {"id": "contact-1", "status": "reactivation_in_progress"},
            },
        },
    )
    provider = HubSpotCRMProvider(
        gateway=gateway,
        resolver=ComposioConnectionResolver(gateway),
    )

    note = provider.add_reactivation_note(
        CRMNotePayload(
            tenant_id="tenant-1",
            composio_entity_id="entity-1",
            contact_external_id="contact-1",
            body="Reactivation in progress",
        )
    )
    status = provider.update_reactivation_status(
        CRMStatusUpdatePayload(
            tenant_id="tenant-1",
            composio_entity_id="entity-1",
            contact_external_id="contact-1",
            status="reactivation_in_progress",
        )
    )

    assert note.status == "success"
    assert status.status == "success"
    assert gateway.execute_calls[0][1] == "hubspot_add_note"
    assert gateway.execute_calls[1][1] == "hubspot_update_status"


def test_gmail_provider_creates_outbound_and_reply_drafts() -> None:
    gateway = FakeGateway(
        connected_accounts=[
            ComposioConnectedAccount(id="gmail-1", toolkit_slug="gmail", status="ACTIVE")
        ],
        search_results={
            "gmail create email draft": [{"slug": "gmail_create_draft"}],
            "gmail reply to thread draft": [{"slug": "gmail_reply_draft"}],
        },
        execution_results={
            "gmail_create_draft": {
                "successful": True,
                "error": None,
                "data": {"id": "draft-1", "thread_id": "thread-1"},
            },
            "gmail_reply_draft": {
                "successful": True,
                "error": None,
                "data": {"id": "draft-2", "thread_id": "thread-1"},
            },
        },
    )
    provider = GmailMessagingProvider(
        gateway=gateway,
        resolver=ComposioConnectionResolver(gateway),
    )

    outbound = provider.create_outbound_draft(
        DraftRequest(
            tenant_id="tenant-1",
            composio_entity_id="entity-1",
            channel=Channel.EMAIL,
            recipient_email="jane@example.com",
            subject="Checking in",
            body="We have a maintenance offer for you.",
        )
    )
    reply = provider.create_reply_draft(
        DraftRequest(
            tenant_id="tenant-1",
            composio_entity_id="entity-1",
            channel=Channel.EMAIL,
            recipient_email="jane@example.com",
            subject="Re: Checking in",
            body="We can offer a loyalty discount.",
            provider_thread_id="thread-1",
        )
    )

    assert outbound.draft_id == "draft-1"
    assert reply.draft_id == "draft-2"
    assert gateway.execute_calls[1][2]["thread_id"] == "thread-1"
