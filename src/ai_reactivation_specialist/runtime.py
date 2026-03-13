from __future__ import annotations

from typing import Callable, Protocol

from ai_reactivation_specialist.contracts import (
    CRMContextQuery,
    CRMNotePayload,
    CRMProvider,
    CRMProviderKind,
    CRMStatusUpdatePayload,
    DraftRequest,
    MessagingProvider,
    MessagingProviderKind,
    OutboundReactivationRequest,
    ReactivationResult,
    ReplyReactivationRequest,
)
from ai_reactivation_specialist.persistence import SQLiteReactivationStore
from ai_reactivation_specialist.providers.composio import (
    ComposioConnectionResolver,
    GmailMessagingProvider,
    HubSpotCRMProvider,
    SDKComposioGateway,
)
from ai_reactivation_specialist.reasoning import ReactivationReasoningFlow, ReactivationReasoner


class OrchestratorRuntime(Protocol):
    def ready(self) -> bool:
        ...

    def handle_outbound(
        self, request: OutboundReactivationRequest
    ) -> ReactivationResult:
        ...

    def handle_reply(self, request: ReplyReactivationRequest) -> ReactivationResult:
        ...


class FlowRunner(Protocol):
    def kickoff(self, *, inputs: dict[str, object]) -> ReactivationResult:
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


class ConfiguredRuntime:
    def __init__(
        self,
        *,
        crm_providers: dict[CRMProviderKind, CRMProvider],
        messaging_providers: dict[MessagingProviderKind, MessagingProvider],
        flow_factory: Callable[[], FlowRunner],
        store: SQLiteReactivationStore | None = None,
    ) -> None:
        self.crm_providers = crm_providers
        self.messaging_providers = messaging_providers
        self.flow_factory = flow_factory
        self.store = store

    def ready(self) -> bool:
        return bool(self.crm_providers and self.messaging_providers)

    def handle_outbound(
        self, request: OutboundReactivationRequest
    ) -> ReactivationResult:
        previous = self._find_pending_review(
            tenant_id=request.tenant_id,
            contact_external_id=request.contact.external_id,
        )
        if previous is not None:
            return ReactivationResult(
                request_id=f"suppressed-{previous.request_id}",
                tenant_id=request.tenant_id,
                mode="outbound",
                status="suppressed",
                recommended_channel=request.allowed_channels[0],
                human_review_required=True,
                next_step="already_pending_review",
                metadata={"previous_request_id": previous.request_id},
            )

        crm_provider = self._crm_provider_for(request.crm_provider)
        messaging_provider = self._messaging_provider_for(request.messaging_provider)
        context = crm_provider.fetch_contact_context(self._context_query(request))
        effective_request = request.model_copy(
            update={
                "contact": context.contact,
                "purchase_history": context.purchase_history or request.purchase_history,
                "support_history": context.support_history or request.support_history,
                "prior_attempts": context.prior_attempts or request.prior_attempts,
                "known_incentives": context.known_incentives or request.known_incentives,
                "metadata": {
                    **request.metadata,
                    "known_incentives": [item.model_dump() for item in context.known_incentives],
                },
            }
        )
        result = self.flow_factory().kickoff(
            inputs={"mode": "outbound", "request": effective_request.model_dump(mode="json")}
        )
        return self._materialize_result(
            request=effective_request,
            result=result,
            crm_provider=crm_provider,
            messaging_provider=messaging_provider,
            is_reply=False,
        )

    def handle_reply(self, request: ReplyReactivationRequest) -> ReactivationResult:
        crm_provider = self._crm_provider_for(request.crm_provider)
        messaging_provider = self._messaging_provider_for(request.messaging_provider)
        context = crm_provider.fetch_contact_context(self._context_query(request))
        incentives = context.known_incentives or crm_provider.lookup_incentives(
            self._context_query(request)
        )
        effective_request = request.model_copy(
            update={
                "contact": context.contact,
                "prior_attempts": context.prior_attempts or request.prior_attempts,
                "metadata": {
                    **request.metadata,
                    "known_incentives": [item.model_dump() for item in incentives],
                    "purchase_history": [item.model_dump() for item in context.purchase_history],
                    "support_history": [item.model_dump() for item in context.support_history],
                },
            }
        )
        result = self.flow_factory().kickoff(
            inputs={"mode": "reply", "request": effective_request.model_dump(mode="json")}
        )
        return self._materialize_result(
            request=effective_request,
            result=result,
            crm_provider=crm_provider,
            messaging_provider=messaging_provider,
            is_reply=True,
        )

    def _materialize_result(
        self,
        *,
        request: OutboundReactivationRequest | ReplyReactivationRequest,
        result: ReactivationResult,
        crm_provider: CRMProvider,
        messaging_provider: MessagingProvider,
        is_reply: bool,
    ) -> ReactivationResult:
        executed_drafts = []
        if result.drafts:
            draft = result.drafts[0]
            draft_request = DraftRequest(
                tenant_id=request.tenant_id,
                composio_entity_id=request.composio_entity_id,
                channel=draft.channel,
                recipient_email=request.contact.email,
                recipient_phone=request.contact.phone,
                subject=draft.subject,
                body=draft.body,
                provider_thread_id=(
                    draft.metadata.get("provider_thread_id")
                    if is_reply
                    else None
                ),
                metadata=draft.metadata,
            )
            executed_drafts.append(
                messaging_provider.create_reply_draft(draft_request)
                if is_reply
                else messaging_provider.create_outbound_draft(draft_request)
            )

        executed_updates = []
        for update in result.crm_updates:
            if update.action == "add_note":
                executed_updates.append(
                    crm_provider.add_reactivation_note(
                        CRMNotePayload(
                            tenant_id=request.tenant_id,
                            composio_entity_id=request.composio_entity_id,
                            contact_external_id=request.contact.external_id,
                            body=str(update.metadata.get("body", "")),
                            metadata=update.metadata,
                        )
                    )
                )
            elif update.action == "update_status":
                executed_updates.append(
                    crm_provider.update_reactivation_status(
                        CRMStatusUpdatePayload(
                            tenant_id=request.tenant_id,
                            composio_entity_id=request.composio_entity_id,
                            contact_external_id=request.contact.external_id,
                            status=str(
                                update.metadata.get("status_label")
                                or update.metadata.get("status")
                                or result.status
                            ),
                            metadata=update.metadata,
                        )
                    )
                )
            else:
                executed_updates.append(update)

        return result.model_copy(
            update={
                "drafts": executed_drafts,
                "crm_updates": executed_updates,
                "metadata": {**result.metadata, "executed_via_runtime": True},
            }
        )

    def _find_pending_review(
        self, *, tenant_id: str, contact_external_id: str
    ) -> ReactivationResult | None:
        if self.store is None:
            return None
        for result in reversed(
            self.store.list_results_for_contact(tenant_id, contact_external_id)
        ):
            if result.mode == "outbound" and result.next_step == "awaiting_review":
                return result
        return None

    def _context_query(
        self,
        request: OutboundReactivationRequest | ReplyReactivationRequest,
    ) -> CRMContextQuery:
        return CRMContextQuery(
            tenant_id=request.tenant_id,
            composio_entity_id=request.composio_entity_id,
            external_id=request.contact.external_id,
            email=request.contact.email,
            phone=request.contact.phone,
        )

    def _crm_provider_for(self, provider_kind: CRMProviderKind) -> CRMProvider:
        try:
            return self.crm_providers[provider_kind]
        except KeyError as exc:
            raise RuntimeError(f"Unsupported CRM provider: {provider_kind.value}") from exc

    def _messaging_provider_for(
        self, provider_kind: MessagingProviderKind
    ) -> MessagingProvider:
        try:
            return self.messaging_providers[provider_kind]
        except KeyError as exc:
            raise RuntimeError(
                f"Unsupported messaging provider: {provider_kind.value}"
            ) from exc


class ProviderBackedRuntime(ConfiguredRuntime):
    def __init__(
        self,
        *,
        reasoner: ReactivationReasoner,
        crm_providers: dict[CRMProviderKind, CRMProvider],
        messaging_providers: dict[MessagingProviderKind, MessagingProvider],
        store: SQLiteReactivationStore | None = None,
    ) -> None:
        super().__init__(
            crm_providers=crm_providers,
            messaging_providers=messaging_providers,
            store=store,
            flow_factory=lambda: ReactivationReasoningFlow(reasoner=reasoner),
        )


def build_default_runtime(
    *,
    composio_api_key: str | None = None,
    store: SQLiteReactivationStore | None = None,
) -> OrchestratorRuntime:
    if not composio_api_key:
        return UnconfiguredRuntime()
    try:
        gateway = SDKComposioGateway(api_key=composio_api_key)
    except ImportError:
        return UnconfiguredRuntime()
    resolver = ComposioConnectionResolver(gateway)
    return ProviderBackedRuntime(
        reasoner=ReactivationReasoner(),
        crm_providers={
            CRMProviderKind.HUBSPOT: HubSpotCRMProvider(
                gateway=gateway,
                resolver=resolver,
            ),
        },
        messaging_providers={
            MessagingProviderKind.GMAIL: GmailMessagingProvider(
                gateway=gateway,
                resolver=resolver,
            ),
        },
        store=store,
    )
