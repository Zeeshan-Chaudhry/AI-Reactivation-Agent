#!/usr/bin/env python
from __future__ import annotations

import uvicorn

from ai_reactivation_specialist.app import create_app
from ai_reactivation_specialist.persistence import SQLiteReactivationStore
from ai_reactivation_specialist.runtime import build_default_runtime
from ai_reactivation_specialist.settings import AppSettings


settings = AppSettings()
store = SQLiteReactivationStore(settings.state_db_path)
runtime = build_default_runtime(
    composio_api_key=settings.composio_api_key,
    store=store,
)
app = create_app(runtime=runtime, store=store)


def run() -> None:
    uvicorn.run(
        "ai_reactivation_specialist.main:app",
        host=settings.app_host,
        port=settings.app_port,
        log_level=settings.app_log_level,
    )
