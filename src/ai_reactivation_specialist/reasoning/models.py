from __future__ import annotations

from typing import Literal

from pydantic import BaseModel

from ai_reactivation_specialist.contracts import Channel


class CustomerAnalysis(BaseModel):
    segment: str
    churn_reason: str
    urgency: Literal["low", "medium", "high"]
    recommended_channel: Channel
    recommended_send_window: str
    relationship_summary: str
    should_pause_outreach: bool = False
    pause_reason: str | None = None


class RecoveryStrategy(BaseModel):
    offer_summary: str | None = None
    angle: str
    message_goal: str
    supporting_points: list[str]
    crm_note: str
    status_label: str = "reactivation_in_progress"


class CopyDraftPlan(BaseModel):
    subject: str | None = None
    body: str
    summary: str


class ReplyResolution(BaseModel):
    objection_category: str
    response_goal: str
    offer_summary: str | None = None
    crm_note: str


class EscalationAssessment(BaseModel):
    required: bool = False
    reason: str | None = None
    destination: str | None = None
