from __future__ import annotations

from abc import ABC, abstractmethod
from datetime import datetime
from enum import Enum
from typing import Any

from pydantic import BaseModel, Field, model_validator


class Channel(str, Enum):
    EMAIL = "email"
    SMS = "sms"


class CRMProviderKind(str, Enum):
    HUBSPOT = "hubspot"
    HIGHLEVEL = "highlevel"


class MessagingProviderKind(str, Enum):
    GMAIL = "gmail"
    SMS_GENERIC = "sms_generic"


class ContactProfile(BaseModel):
    external_id: str
    first_name: str
    last_name: str
    email: str | None = None
    phone: str | None = None
    company_name: str | None = None
    timezone: str | None = None
    last_purchase_at: datetime | None = None
    last_interaction_at: datetime | None = None
    tags: list[str] = Field(default_factory=list)
    metadata: dict[str, Any] = Field(default_factory=dict)


class PurchaseRecord(BaseModel):
    external_id: str
    product_name: str
    purchased_at: datetime | None = None
    amount: float | None = None
    currency: str | None = None
    notes: str | None = None


class SupportTicket(BaseModel):
    external_id: str
    subject: str
    status: str
    summary: str | None = None
    opened_at: datetime | None = None
    resolved_at: datetime | None = None


class ReactivationAttempt(BaseModel):
    external_id: str | None = None
    attempted_at: datetime | None = None
    channel: Channel
    status: str
    summary: str | None = None


class Incentive(BaseModel):
    code: str
    description: str
    amount_off: float | None = None
    percent_off: float | None = None
    expires_at: datetime | None = None


class InboundMessage(BaseModel):
    body: str
    provider_message_id: str | None = None
    provider_thread_id: str | None = None
    received_at: datetime | None = None
    subject: str | None = None


class OutboundReactivationRequest(BaseModel):
    tenant_id: str
    crm_provider: CRMProviderKind
    messaging_provider: MessagingProviderKind
    composio_entity_id: str
    allowed_channels: list[Channel] = Field(default_factory=lambda: [Channel.EMAIL])
    contact: ContactProfile
    purchase_history: list[PurchaseRecord] = Field(default_factory=list)
    support_history: list[SupportTicket] = Field(default_factory=list)
    prior_attempts: list[ReactivationAttempt] = Field(default_factory=list)
    known_incentives: list[Incentive] = Field(default_factory=list)
    metadata: dict[str, Any] = Field(default_factory=dict)

    @model_validator(mode="after")
    def validate_channels(self) -> "OutboundReactivationRequest":
        if Channel.EMAIL in self.allowed_channels and not self.contact.email:
            raise ValueError("email channel requires contact.email")
        if Channel.SMS in self.allowed_channels and not self.contact.phone:
            raise ValueError("sms channel requires contact.phone")
        if not self.allowed_channels:
            raise ValueError("at least one allowed channel is required")
        return self


class ReplyReactivationRequest(BaseModel):
    tenant_id: str
    crm_provider: CRMProviderKind
    messaging_provider: MessagingProviderKind
    composio_entity_id: str
    channel: Channel
    contact: ContactProfile
    inbound_message: InboundMessage
    provider_thread_id: str | None = None
    prior_attempts: list[ReactivationAttempt] = Field(default_factory=list)
    metadata: dict[str, Any] = Field(default_factory=dict)

    @model_validator(mode="after")
    def validate_reply_context(self) -> "ReplyReactivationRequest":
        if self.channel is Channel.EMAIL and not (
            self.provider_thread_id or self.inbound_message.provider_thread_id
        ):
            raise ValueError("email replies require provider_thread_id context")
        if self.channel is Channel.EMAIL and not self.contact.email:
            raise ValueError("email channel requires contact.email")
        if self.channel is Channel.SMS and not self.contact.phone:
            raise ValueError("sms channel requires contact.phone")
        return self


class DraftArtifact(BaseModel):
    channel: Channel
    provider: str
    draft_id: str
    subject: str | None = None
    body: str
    to: str | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)


class CRMUpdate(BaseModel):
    provider: str
    action: str
    external_id: str | None = None
    status: str = "pending"
    metadata: dict[str, Any] = Field(default_factory=dict)


class EscalationDecision(BaseModel):
    required: bool = False
    reason: str | None = None
    destination: str | None = None


class ReactivationResult(BaseModel):
    request_id: str
    tenant_id: str
    mode: str
    status: str = "ready_for_review"
    contact_segment: str | None = None
    churn_reason: str | None = None
    recommended_channel: Channel
    recommended_send_window: str | None = None
    message_brief: str | None = None
    drafts: list[DraftArtifact] = Field(default_factory=list)
    crm_updates: list[CRMUpdate] = Field(default_factory=list)
    escalation: EscalationDecision | None = None
    human_review_required: bool = True
    next_step: str = "awaiting_review"
    metadata: dict[str, Any] = Field(default_factory=dict)


class CRMContextQuery(BaseModel):
    tenant_id: str
    composio_entity_id: str
    external_id: str | None = None
    email: str | None = None
    phone: str | None = None


class CRMContextBundle(BaseModel):
    contact: ContactProfile
    purchase_history: list[PurchaseRecord] = Field(default_factory=list)
    support_history: list[SupportTicket] = Field(default_factory=list)
    prior_attempts: list[ReactivationAttempt] = Field(default_factory=list)
    known_incentives: list[Incentive] = Field(default_factory=list)
    metadata: dict[str, Any] = Field(default_factory=dict)


class CRMNotePayload(BaseModel):
    tenant_id: str
    composio_entity_id: str
    contact_external_id: str
    body: str
    metadata: dict[str, Any] = Field(default_factory=dict)


class CRMStatusUpdatePayload(BaseModel):
    tenant_id: str
    composio_entity_id: str
    contact_external_id: str
    status: str
    metadata: dict[str, Any] = Field(default_factory=dict)


class DraftRequest(BaseModel):
    tenant_id: str
    composio_entity_id: str
    channel: Channel
    recipient_email: str | None = None
    recipient_phone: str | None = None
    subject: str | None = None
    body: str
    provider_thread_id: str | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)


class CRMProvider(ABC):
    @abstractmethod
    def fetch_contact_context(self, query: CRMContextQuery) -> CRMContextBundle:
        raise NotImplementedError

    @abstractmethod
    def add_reactivation_note(self, payload: CRMNotePayload) -> CRMUpdate:
        raise NotImplementedError

    @abstractmethod
    def update_reactivation_status(self, payload: CRMStatusUpdatePayload) -> CRMUpdate:
        raise NotImplementedError

    @abstractmethod
    def lookup_incentives(self, query: CRMContextQuery) -> list[Incentive]:
        raise NotImplementedError


class MessagingProvider(ABC):
    @abstractmethod
    def create_outbound_draft(self, request: DraftRequest) -> DraftArtifact:
        raise NotImplementedError

    @abstractmethod
    def create_reply_draft(self, request: DraftRequest) -> DraftArtifact:
        raise NotImplementedError
