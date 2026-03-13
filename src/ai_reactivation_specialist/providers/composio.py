from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Protocol

from ai_reactivation_specialist.contracts import (
    CRMContextBundle,
    CRMContextQuery,
    CRMNotePayload,
    CRMProvider,
    CRMStatusUpdatePayload,
    CRMUpdate,
    Channel,
    ContactProfile,
    DraftArtifact,
    DraftRequest,
    Incentive,
    MessagingProvider,
    PurchaseRecord,
    ReactivationAttempt,
    SupportTicket,
)


@dataclass(frozen=True)
class ComposioConnectedAccount:
    id: str
    toolkit_slug: str
    status: str


class ComposioConnectionResolverError(RuntimeError):
    pass


class ComposioGateway(Protocol):
    def list_connected_accounts(self, user_id: str) -> list[ComposioConnectedAccount]:
        ...

    def search_tools(self, user_id: str, query: str, limit: int = 5) -> list[dict[str, Any]]:
        ...

    def execute_tool(self, *, user_id: str, slug: str, arguments: dict[str, Any]) -> dict[str, Any]:
        ...


class SDKComposioGateway:
    def __init__(self, api_key: str | None = None) -> None:
        from composio import Composio
        from composio_crewai import CrewAIProvider

        self._client = Composio(api_key=api_key, provider=CrewAIProvider()) if api_key else Composio(
            provider=CrewAIProvider()
        )
        self._http_client = self._client.client

    def list_connected_accounts(self, user_id: str) -> list[ComposioConnectedAccount]:
        response = self._http_client.connected_accounts.list(
            user_ids=[user_id],
            limit=100,
        )
        return [
            ComposioConnectedAccount(
                id=getattr(item, "id", ""),
                toolkit_slug=getattr(
                    item,
                    "toolkit_slug",
                    getattr(getattr(item, "toolkit", None), "slug", ""),
                ),
                status=getattr(item, "status", ""),
            )
            for item in getattr(response, "items", [])
        ]

    def search_tools(self, user_id: str, query: str, limit: int = 5) -> list[dict[str, Any]]:
        toolkit_slug = query.split()[0]
        response = self._http_client.tools.list(
            search=query,
            toolkit_slug=toolkit_slug,
            limit=limit,
        )
        return [
            {
                "slug": getattr(item, "slug", None),
                "name": getattr(item, "name", None),
                "description": getattr(item, "description", None),
            }
            for item in getattr(response, "items", [])
        ]

    def execute_tool(self, *, user_id: str, slug: str, arguments: dict[str, Any]) -> dict[str, Any]:
        response = self._http_client.tools.execute(
            tool_slug=slug,
            user_id=user_id,
            arguments=arguments,
        )
        return {
            "successful": getattr(response, "successful", True),
            "error": getattr(response, "error", None),
            "data": getattr(response, "data", None),
        }


class ComposioConnectionResolver:
    def __init__(self, gateway: ComposioGateway) -> None:
        self.gateway = gateway

    def resolve(self, *, user_id: str, toolkit_slug: str) -> ComposioConnectedAccount:
        for account in self.gateway.list_connected_accounts(user_id):
            if account.toolkit_slug == toolkit_slug and account.status == "ACTIVE":
                return account
        raise ComposioConnectionResolverError(
            f"Missing active Composio connection for toolkit '{toolkit_slug}'"
        )


class HubSpotCRMProvider(CRMProvider):
    def __init__(self, *, gateway: ComposioGateway, resolver: ComposioConnectionResolver) -> None:
        self.gateway = gateway
        self.resolver = resolver

    def fetch_contact_context(self, query: CRMContextQuery) -> CRMContextBundle:
        self.resolver.resolve(user_id=query.composio_entity_id, toolkit_slug="hubspot")

        contact_data = self._execute_search(
            user_id=query.composio_entity_id,
            query="hubspot contact lookup",
            arguments={
                "contact_id": query.external_id,
                "email": query.email,
                "phone": query.phone,
            },
        )
        purchases = self._execute_search(
            user_id=query.composio_entity_id,
            query="hubspot purchase history lookup",
            arguments={"contact_id": query.external_id, "email": query.email},
        )
        tickets = self._execute_search(
            user_id=query.composio_entity_id,
            query="hubspot support ticket lookup",
            arguments={"contact_id": query.external_id, "email": query.email},
        )
        attempts = self._execute_search(
            user_id=query.composio_entity_id,
            query="hubspot prior reactivation lookup",
            arguments={"contact_id": query.external_id, "email": query.email},
        )
        incentives = self._execute_search(
            user_id=query.composio_entity_id,
            query="hubspot incentive lookup",
            arguments={"contact_id": query.external_id, "email": query.email},
        )

        return CRMContextBundle(
            contact=ContactProfile(
                external_id=str(contact_data.get("id") or query.external_id or ""),
                first_name=contact_data.get("firstname") or contact_data.get("first_name") or "",
                last_name=contact_data.get("lastname") or contact_data.get("last_name") or "",
                email=contact_data.get("email"),
                phone=contact_data.get("phone"),
                company_name=contact_data.get("company"),
            ),
            purchase_history=[
                PurchaseRecord(
                    external_id=str(item.get("id") or ""),
                    product_name=item.get("product_name") or item.get("name") or "Unknown product",
                    amount=item.get("amount"),
                    currency=item.get("currency"),
                    notes=item.get("notes"),
                )
                for item in purchases
            ],
            support_history=[
                SupportTicket(
                    external_id=str(item.get("id") or ""),
                    subject=item.get("subject") or "Support issue",
                    status=item.get("status") or "unknown",
                    summary=item.get("summary"),
                )
                for item in tickets
            ],
            prior_attempts=[
                ReactivationAttempt(
                    external_id=str(item.get("id") or ""),
                    channel=Channel(item.get("channel", "email")),
                    status=item.get("status") or "unknown",
                    summary=item.get("summary"),
                )
                for item in attempts
            ],
            known_incentives=[
                Incentive(
                    code=item.get("code") or "",
                    description=item.get("description") or "",
                    amount_off=item.get("amount_off"),
                    percent_off=item.get("percent_off"),
                )
                for item in incentives
            ],
        )

    def add_reactivation_note(self, payload: CRMNotePayload) -> CRMUpdate:
        self.resolver.resolve(user_id=payload.composio_entity_id, toolkit_slug="hubspot")
        data = self._execute_search(
            user_id=payload.composio_entity_id,
            query="hubspot add note",
            arguments={
                "contact_id": payload.contact_external_id,
                "body": payload.body,
            },
        )
        return CRMUpdate(
            provider="hubspot",
            action="add_note",
            external_id=str(data.get("id") or ""),
            status="success",
            metadata={"body": payload.body},
        )

    def update_reactivation_status(self, payload: CRMStatusUpdatePayload) -> CRMUpdate:
        self.resolver.resolve(user_id=payload.composio_entity_id, toolkit_slug="hubspot")
        data = self._execute_search(
            user_id=payload.composio_entity_id,
            query="hubspot update reactivation status",
            arguments={
                "contact_id": payload.contact_external_id,
                "status": payload.status,
            },
        )
        return CRMUpdate(
            provider="hubspot",
            action="update_status",
            external_id=str(data.get("id") or payload.contact_external_id),
            status="success",
            metadata={"status": data.get("status") or payload.status},
        )

    def lookup_incentives(self, query: CRMContextQuery) -> list[Incentive]:
        self.resolver.resolve(user_id=query.composio_entity_id, toolkit_slug="hubspot")
        incentives = self._execute_search(
            user_id=query.composio_entity_id,
            query="hubspot incentive lookup",
            arguments={"contact_id": query.external_id, "email": query.email},
        )
        return [
            Incentive(
                code=item.get("code") or "",
                description=item.get("description") or "",
                amount_off=item.get("amount_off"),
                percent_off=item.get("percent_off"),
            )
            for item in incentives
        ]

    def _execute_search(
        self,
        *,
        user_id: str,
        query: str,
        arguments: dict[str, Any],
    ) -> Any:
        tools = self.gateway.search_tools(user_id, query)
        if not tools:
            raise ComposioConnectionResolverError(f"No Composio tools found for query '{query}'")
        slug = tools[0]["slug"]
        result = self.gateway.execute_tool(user_id=user_id, slug=slug, arguments=arguments)
        if not result.get("successful", True):
            raise RuntimeError(result.get("error") or f"Tool execution failed for {slug}")
        return result.get("data")


class GmailMessagingProvider(MessagingProvider):
    def __init__(self, *, gateway: ComposioGateway, resolver: ComposioConnectionResolver) -> None:
        self.gateway = gateway
        self.resolver = resolver

    def create_outbound_draft(self, request: DraftRequest) -> DraftArtifact:
        self.resolver.resolve(user_id=request.composio_entity_id, toolkit_slug="gmail")
        data = self._execute_search(
            user_id=request.composio_entity_id,
            query="gmail create email draft",
            arguments={
                "to": request.recipient_email,
                "subject": request.subject,
                "body": request.body,
            },
        )
        return DraftArtifact(
            channel=request.channel,
            provider="gmail",
            draft_id=str(data.get("id") or ""),
            subject=request.subject,
            body=request.body,
            to=request.recipient_email,
            metadata={"thread_id": data.get("thread_id")},
        )

    def create_reply_draft(self, request: DraftRequest) -> DraftArtifact:
        self.resolver.resolve(user_id=request.composio_entity_id, toolkit_slug="gmail")
        data = self._execute_search(
            user_id=request.composio_entity_id,
            query="gmail reply to thread draft",
            arguments={
                "to": request.recipient_email,
                "subject": request.subject,
                "body": request.body,
                "thread_id": request.provider_thread_id,
            },
        )
        return DraftArtifact(
            channel=request.channel,
            provider="gmail",
            draft_id=str(data.get("id") or ""),
            subject=request.subject,
            body=request.body,
            to=request.recipient_email,
            metadata={"thread_id": data.get("thread_id") or request.provider_thread_id},
        )

    def _execute_search(
        self,
        *,
        user_id: str,
        query: str,
        arguments: dict[str, Any],
    ) -> dict[str, Any]:
        tools = self.gateway.search_tools(user_id, query)
        if not tools:
            raise ComposioConnectionResolverError(f"No Composio tools found for query '{query}'")
        slug = tools[0]["slug"]
        result = self.gateway.execute_tool(user_id=user_id, slug=slug, arguments=arguments)
        if not result.get("successful", True):
            raise RuntimeError(result.get("error") or f"Tool execution failed for {slug}")
        return result.get("data") or {}
