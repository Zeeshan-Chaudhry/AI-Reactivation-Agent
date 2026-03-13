from __future__ import annotations

from ai_reactivation_specialist.contracts import (
    Channel,
    ContactProfile,
    CRMProviderKind,
    EscalationDecision,
    InboundMessage,
    MessagingProviderKind,
    OutboundReactivationRequest,
    ReactivationResult,
    ReplyReactivationRequest,
    SupportTicket,
)
from ai_reactivation_specialist.reasoning import (
    CopyDraftPlan,
    CustomerAnalysis,
    EscalationAssessment,
    ReactivationReasoner,
    RecoveryStrategy,
    ReplyResolution,
)


class FakeRunner:
    def __init__(self, responses: dict[str, object]) -> None:
        self.responses = responses
        self.calls: list[str] = []

    def run_structured(self, role: str, prompt: str, response_format: type[object]) -> object:
        self.calls.append(role)
        return self.responses[role]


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
            company_name="Doe Homes",
        ),
    )


def build_reply_request(body: str) -> ReplyReactivationRequest:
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
            body=body,
            provider_message_id="message-123",
            provider_thread_id="thread-123",
        ),
    )


def test_process_outbound_returns_reviewable_reactivation_plan() -> None:
    runner = FakeRunner(
        {
            "customer_analyst": CustomerAnalysis(
                segment="loyal_but_lapsed",
                churn_reason="project_complete",
                urgency="medium",
                recommended_channel=Channel.EMAIL,
                recommended_send_window="Tuesday 10:00 local time",
                relationship_summary="Customer previously bought a kitchen remodel.",
            ),
            "recovery_strategist": RecoveryStrategy(
                offer_summary="Annual maintenance check",
                angle="Offer a relevant maintenance follow-up instead of a discount.",
                message_goal="Restart the conversation with a service-oriented win-back.",
                supporting_points=["Reference the prior kitchen remodel."],
                crm_note="Customer categorized as loyal but lapsed.",
                status_label="reactivation_in_progress",
            ),
            "copywriter": CopyDraftPlan(
                subject="Quick kitchen maintenance check",
                body="We'd love to help with a one-year maintenance checkup.",
                summary="Email draft focused on a maintenance checkup.",
            ),
            "escalation_classifier": EscalationAssessment(required=False),
        }
    )

    result = ReactivationReasoner(runner).process_outbound(build_outbound_request())

    assert result.contact_segment == "loyal_but_lapsed"
    assert result.churn_reason == "project_complete"
    assert result.recommended_channel is Channel.EMAIL
    assert result.human_review_required is True
    assert len(result.drafts) == 1
    assert result.drafts[0].subject == "Quick kitchen maintenance check"
    assert [update.action for update in result.crm_updates] == ["add_note", "update_status"]
    assert runner.calls == [
        "customer_analyst",
        "recovery_strategist",
        "copywriter",
        "escalation_classifier",
    ]


def test_process_outbound_escalates_dissatisfied_customer() -> None:
    request = build_outbound_request()
    request.support_history.append(
        SupportTicket(
            external_id="ticket-1",
            subject="Kitchen leak",
            status="open",
            summary="Customer says workmanship issue is unresolved and wants a manager.",
        )
    )
    runner = FakeRunner(
        {
            "customer_analyst": CustomerAnalysis(
                segment="dissatisfied",
                churn_reason="unresolved_support_issue",
                urgency="high",
                recommended_channel=Channel.EMAIL,
                recommended_send_window="ASAP",
                relationship_summary="Customer has an unresolved complaint.",
                should_pause_outreach=True,
                pause_reason="Open service complaint needs manual resolution first.",
            ),
            "recovery_strategist": RecoveryStrategy(
                offer_summary=None,
                angle="Acknowledge the issue and route to human support.",
                message_goal="Prevent further customer frustration.",
                supporting_points=["Open complaint in support history."],
                crm_note="Pause automation due to unresolved complaint.",
                status_label="manual_intervention_required",
            ),
            "copywriter": CopyDraftPlan(
                subject="We want to make this right",
                body="A manager will review your case.",
                summary="Human support follow-up.",
            ),
            "escalation_classifier": EscalationAssessment(
                required=True,
                reason="Open service complaint requires a human owner.",
                destination="customer_success_manager",
            ),
        }
    )

    result = ReactivationReasoner(runner).process_outbound(request)

    assert result.escalation == EscalationDecision(
        required=True,
        reason="Open service complaint requires a human owner.",
        destination="customer_success_manager",
    )
    assert result.drafts == []
    assert result.next_step == "manual_recovery_review"


def test_process_reply_uses_incentive_for_price_objection() -> None:
    request = build_reply_request("Too expensive right now.")
    runner = FakeRunner(
        {
            "objection_handler": ReplyResolution(
                objection_category="price",
                response_goal="Address price friction and offer a loyalty incentive.",
                offer_summary="Offer loyalty code SAVE15 for a maintenance visit.",
                crm_note="Customer cited price concern; loyalty offer is appropriate.",
            ),
            "copywriter": CopyDraftPlan(
                subject="A loyalty option for your next visit",
                body="We can offer SAVE15 toward your maintenance visit.",
                summary="Reply acknowledges price sensitivity and provides SAVE15.",
            ),
            "escalation_classifier": EscalationAssessment(required=False),
        }
    )

    result = ReactivationReasoner(runner).process_reply(request)

    assert result.churn_reason == "price"
    assert result.message_brief == "Reply acknowledges price sensitivity and provides SAVE15."
    assert "SAVE15" in result.drafts[0].body
    assert result.escalation is None or result.escalation.required is False


def test_process_reply_escalates_hostile_legal_language() -> None:
    request = build_reply_request("If you contact me again I'll report you to my lawyer.")
    runner = FakeRunner(
        {
            "objection_handler": ReplyResolution(
                objection_category="hostile",
                response_goal="De-escalate and stop automated outreach.",
                offer_summary=None,
                crm_note="Reply contains hostile/legal language.",
            ),
            "copywriter": CopyDraftPlan(
                subject=None,
                body="We will pause outreach while a manager reviews your concern.",
                summary="Pause automation and assign to a manager.",
            ),
            "escalation_classifier": EscalationAssessment(
                required=True,
                reason="Hostile or legal language requires human follow-up.",
                destination="account_manager",
            ),
        }
    )

    result = ReactivationReasoner(runner).process_reply(request)

    assert result.escalation == EscalationDecision(
        required=True,
        reason="Hostile or legal language requires human follow-up.",
        destination="account_manager",
    )
    assert result.drafts == []
    assert result.next_step == "manual_reply_review"
