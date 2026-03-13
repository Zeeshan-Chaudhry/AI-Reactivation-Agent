from __future__ import annotations

from uuid import uuid4

from ai_reactivation_specialist.contracts import (
    CRMUpdate,
    Channel,
    DraftArtifact,
    EscalationDecision,
    OutboundReactivationRequest,
    ReactivationResult,
    ReplyReactivationRequest,
)
from ai_reactivation_specialist.reasoning.agents import ReasoningAgentFactory, ReasoningAgentSpec
from ai_reactivation_specialist.reasoning.models import (
    CopyDraftPlan,
    CustomerAnalysis,
    EscalationAssessment,
    RecoveryStrategy,
    ReplyResolution,
)
from ai_reactivation_specialist.reasoning.prompts import (
    build_customer_analysis_prompt,
    build_escalation_prompt,
    build_outbound_copy_prompt,
    build_recovery_strategy_prompt,
    build_reply_copy_prompt,
    build_reply_resolution_prompt,
)
from ai_reactivation_specialist.reasoning.runner import CrewAIStructuredRunner, StructuredAgentRunner


HOSTILE_KEYWORDS = ("lawyer", "attorney", "report", "sue", "legal")


def _default_runner() -> CrewAIStructuredRunner:
    runner = CrewAIStructuredRunner(ReasoningAgentFactory())
    for spec in (
        ReasoningAgentSpec(
            role_id="customer_analyst",
            role="Customer Analyst",
            goal="Classify churned customers and recommend the most appropriate recovery channel.",
            backstory="You analyze customer history, support context, and recent inactivity to identify why accounts lapsed.",
            response_format=CustomerAnalysis,
            reasoning=True,
        ),
        ReasoningAgentSpec(
            role_id="recovery_strategist",
            role="Recovery Strategist",
            goal="Design a relevant win-back strategy for a lapsed customer.",
            backstory="You specialize in customer recovery offers that match prior purchases and avoid generic promotions.",
            response_format=RecoveryStrategy,
            reasoning=True,
        ),
        ReasoningAgentSpec(
            role_id="copywriter",
            role="Reactivation Copywriter",
            goal="Draft concise, reviewable reactivation and objection-handling messages.",
            backstory="You write empathetic, customer-specific drafts that are ready for human review.",
            response_format=CopyDraftPlan,
        ),
        ReasoningAgentSpec(
            role_id="objection_handler",
            role="Objection Handler",
            goal="Interpret customer objections and identify the right response goal.",
            backstory="You handle price, timing, dissatisfaction, and competitor objections without escalating prematurely.",
            response_format=ReplyResolution,
            reasoning=True,
        ),
        ReasoningAgentSpec(
            role_id="escalation_classifier",
            role="Escalation Classifier",
            goal="Identify when a customer scenario should stop automation and go to a human owner.",
            backstory="You protect the business from sending risky automated messages in high-friction conversations.",
            response_format=EscalationAssessment,
            reasoning=True,
        ),
    ):
        runner.register(spec)
    return runner


class ReactivationReasoner:
    def __init__(self, runner: StructuredAgentRunner | None = None) -> None:
        self.runner = runner or _default_runner()

    def process_outbound(self, request: OutboundReactivationRequest) -> ReactivationResult:
        analysis = self.runner.run_structured(
            "customer_analyst",
            build_customer_analysis_prompt(request),
            CustomerAnalysis,
        )
        strategy = self.runner.run_structured(
            "recovery_strategist",
            build_recovery_strategy_prompt(request, analysis),
            RecoveryStrategy,
        )
        copy = self.runner.run_structured(
            "copywriter",
            build_outbound_copy_prompt(request, analysis, strategy),
            CopyDraftPlan,
        )
        escalation = self.runner.run_structured(
            "escalation_classifier",
            build_escalation_prompt(
                summary=analysis.relationship_summary,
                context=strategy.crm_note,
            ),
            EscalationAssessment,
        )
        escalation_decision = self._coerce_outbound_escalation(request, analysis, escalation)
        draft = self._build_outbound_draft(request, analysis.recommended_channel, copy)
        return self._build_result(
            tenant_id=request.tenant_id,
            mode="outbound",
            recommended_channel=self._select_channel(analysis.recommended_channel, request.allowed_channels),
            segment=analysis.segment,
            churn_reason=analysis.churn_reason,
            send_window=analysis.recommended_send_window,
            message_brief=copy.summary,
            crm_note=strategy.crm_note,
            status_label=strategy.status_label,
            draft=draft if escalation_decision is None else None,
            escalation=escalation_decision,
            metadata={
                "relationship_summary": analysis.relationship_summary,
                "strategy_angle": strategy.angle,
                "supporting_points": strategy.supporting_points,
                "offer_summary": strategy.offer_summary,
            },
        )

    def process_reply(self, request: ReplyReactivationRequest) -> ReactivationResult:
        resolution = self.runner.run_structured(
            "objection_handler",
            build_reply_resolution_prompt(request),
            ReplyResolution,
        )
        copy = self.runner.run_structured(
            "copywriter",
            build_reply_copy_prompt(request, resolution),
            CopyDraftPlan,
        )
        escalation = self.runner.run_structured(
            "escalation_classifier",
            build_escalation_prompt(
                summary=resolution.response_goal,
                context=request.inbound_message.body,
            ),
            EscalationAssessment,
        )
        escalation_decision = self._coerce_reply_escalation(request, escalation)
        draft = self._build_reply_draft(request, copy)
        return self._build_result(
            tenant_id=request.tenant_id,
            mode="reply",
            recommended_channel=request.channel,
            segment=None,
            churn_reason=resolution.objection_category,
            send_window=None,
            message_brief=copy.summary,
            crm_note=resolution.crm_note,
            status_label="reply_ready_for_review",
            draft=draft if escalation_decision is None else None,
            escalation=escalation_decision,
            metadata={
                "response_goal": resolution.response_goal,
                "offer_summary": resolution.offer_summary,
                "provider_thread_id": request.provider_thread_id or request.inbound_message.provider_thread_id,
            },
        )

    def _select_channel(self, recommended: Channel, allowed: list[Channel]) -> Channel:
        if recommended in allowed:
            return recommended
        return allowed[0]

    def _build_outbound_draft(
        self,
        request: OutboundReactivationRequest,
        channel: Channel,
        copy: CopyDraftPlan,
    ) -> DraftArtifact:
        return DraftArtifact(
            channel=self._select_channel(channel, request.allowed_channels),
            provider=request.messaging_provider.value,
            draft_id="pending_execution",
            subject=copy.subject,
            body=copy.body,
            to=request.contact.email if channel is Channel.EMAIL else request.contact.phone,
        )

    def _build_reply_draft(
        self,
        request: ReplyReactivationRequest,
        copy: CopyDraftPlan,
    ) -> DraftArtifact:
        return DraftArtifact(
            channel=request.channel,
            provider=request.messaging_provider.value,
            draft_id="pending_execution",
            subject=copy.subject or "Re: Customer follow-up",
            body=copy.body,
            to=request.contact.email if request.channel is Channel.EMAIL else request.contact.phone,
            metadata={
                "provider_thread_id": request.provider_thread_id or request.inbound_message.provider_thread_id
            },
        )

    def _coerce_outbound_escalation(
        self,
        request: OutboundReactivationRequest,
        analysis: CustomerAnalysis,
        escalation: EscalationAssessment,
    ) -> EscalationDecision | None:
        unresolved_support = any(ticket.status.lower() != "resolved" for ticket in request.support_history)
        if analysis.should_pause_outreach or unresolved_support:
            return EscalationDecision(
                required=True,
                reason=escalation.reason or analysis.pause_reason or "Support history requires manual review.",
                destination=escalation.destination or "customer_success_manager",
            )
        if escalation.required:
            return EscalationDecision(
                required=True,
                reason=escalation.reason,
                destination=escalation.destination,
            )
        return None

    def _coerce_reply_escalation(
        self,
        request: ReplyReactivationRequest,
        escalation: EscalationAssessment,
    ) -> EscalationDecision | None:
        lowered_body = request.inbound_message.body.lower()
        if any(keyword in lowered_body for keyword in HOSTILE_KEYWORDS):
            return EscalationDecision(
                required=True,
                reason=escalation.reason or "Hostile or legal language requires human follow-up.",
                destination=escalation.destination or "account_manager",
            )
        if escalation.required:
            return EscalationDecision(
                required=True,
                reason=escalation.reason,
                destination=escalation.destination,
            )
        return None

    def _build_result(
        self,
        *,
        tenant_id: str,
        mode: str,
        recommended_channel: Channel,
        segment: str | None,
        churn_reason: str | None,
        send_window: str | None,
        message_brief: str | None,
        crm_note: str,
        status_label: str,
        draft: DraftArtifact | None,
        escalation: EscalationDecision | None,
        metadata: dict[str, object],
    ) -> ReactivationResult:
        request_id = f"{mode}-{uuid4().hex[:12]}"
        crm_updates = [
            CRMUpdate(
                provider="crm",
                action="add_note",
                status="pending_execution",
                metadata={"body": crm_note},
            ),
            CRMUpdate(
                provider="crm",
                action="update_status",
                status="pending_execution",
                metadata={"status_label": status_label},
            ),
        ]
        return ReactivationResult(
            request_id=request_id,
            tenant_id=tenant_id,
            mode=mode,
            contact_segment=segment,
            churn_reason=churn_reason,
            recommended_channel=recommended_channel,
            recommended_send_window=send_window,
            message_brief=message_brief,
            drafts=[draft] if draft else [],
            crm_updates=crm_updates,
            escalation=escalation,
            next_step="manual_recovery_review" if mode == "outbound" and escalation else (
                "manual_reply_review" if mode == "reply" and escalation else "awaiting_review"
            ),
            metadata=metadata,
        )
