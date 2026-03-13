from __future__ import annotations

from fastapi import Depends, FastAPI, HTTPException

from ai_reactivation_specialist.contracts import (
    OutboundReactivationRequest,
    ReactivationResult,
    ReplyReactivationRequest,
)
from ai_reactivation_specialist.persistence import SQLiteReactivationStore
from ai_reactivation_specialist.runtime import OrchestratorRuntime, UnconfiguredRuntime


def create_app(
    *,
    runtime: OrchestratorRuntime | None = None,
    store: SQLiteReactivationStore | None = None,
) -> FastAPI:
    app = FastAPI(title="AI Reactivation Specialist", version="0.1.0")
    orchestrator = runtime or UnconfiguredRuntime()
    result_store = store or SQLiteReactivationStore("./data/reactivation.db")

    def get_runtime() -> OrchestratorRuntime:
        return orchestrator

    def get_store() -> SQLiteReactivationStore:
        return result_store

    @app.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    @app.get("/ready")
    def ready(
        runtime: OrchestratorRuntime = Depends(get_runtime),
        store: SQLiteReactivationStore = Depends(get_store),
    ) -> dict[str, str]:
        if not runtime.ready():
            raise HTTPException(status_code=503, detail="runtime not ready")
        if not store.is_healthy():
            raise HTTPException(status_code=503, detail="store not ready")
        return {"status": "ready"}

    @app.post("/reactivation/outbound", response_model=ReactivationResult)
    def reactivate_outbound(
        request: OutboundReactivationRequest,
        runtime: OrchestratorRuntime = Depends(get_runtime),
        store: SQLiteReactivationStore = Depends(get_store),
    ) -> ReactivationResult:
        try:
            result = runtime.handle_outbound(request)
        except RuntimeError as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc
        store.save_result(contact_external_id=request.contact.external_id, result=result)
        return result

    @app.post("/reactivation/reply", response_model=ReactivationResult)
    def reactivate_reply(
        request: ReplyReactivationRequest,
        runtime: OrchestratorRuntime = Depends(get_runtime),
        store: SQLiteReactivationStore = Depends(get_store),
    ) -> ReactivationResult:
        try:
            result = runtime.handle_reply(request)
        except RuntimeError as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc
        store.save_result(contact_external_id=request.contact.external_id, result=result)
        return result

    return app
