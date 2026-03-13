from __future__ import annotations

from ai_reactivation_specialist.contracts import OutboundReactivationRequest, ReplyReactivationRequest
from ai_reactivation_specialist.reasoning.models import CustomerAnalysis, RecoveryStrategy, ReplyResolution


def build_customer_analysis_prompt(request: OutboundReactivationRequest) -> str:
    return (
        "Analyze this churned customer for a reactivation campaign. "
        "Return a structured segmentation and channel recommendation.\n\n"
        f"{request.model_dump_json(indent=2)}"
    )


def build_recovery_strategy_prompt(
    request: OutboundReactivationRequest,
    analysis: CustomerAnalysis,
) -> str:
    return (
        "Create a win-back strategy for this customer. Focus on relevance, "
        "not generic discounts, and include a CRM note summary.\n\n"
        f"customer_request={request.model_dump_json(indent=2)}\n"
        f"analysis={analysis.model_dump_json(indent=2)}"
    )


def build_outbound_copy_prompt(
    request: OutboundReactivationRequest,
    analysis: CustomerAnalysis,
    strategy: RecoveryStrategy,
) -> str:
    return (
        "Draft a concise, reviewable reactivation message for the recommended channel. "
        "Keep it customer-specific and mention any relevant follow-up offer.\n\n"
        f"customer_request={request.model_dump_json(indent=2)}\n"
        f"analysis={analysis.model_dump_json(indent=2)}\n"
        f"strategy={strategy.model_dump_json(indent=2)}"
    )


def build_reply_resolution_prompt(request: ReplyReactivationRequest) -> str:
    return (
        "Interpret this inbound reply, classify the objection, and explain the best "
        "response goal in structured form.\n\n"
        f"{request.model_dump_json(indent=2)}"
    )


def build_reply_copy_prompt(
    request: ReplyReactivationRequest,
    resolution: ReplyResolution,
) -> str:
    return (
        "Draft a respectful reply for this customer response. Keep the tone calm and "
        "reviewable. If an offer is present, integrate it naturally.\n\n"
        f"reply_request={request.model_dump_json(indent=2)}\n"
        f"resolution={resolution.model_dump_json(indent=2)}"
    )


def build_escalation_prompt(summary: str, context: str) -> str:
    return (
        "Decide whether this situation requires human escalation. Escalate for legal, "
        "hostile, unresolved-support, or other high-risk scenarios.\n\n"
        f"summary={summary}\ncontext={context}"
    )
