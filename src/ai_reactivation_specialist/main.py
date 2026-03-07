#!/usr/bin/env python
from __future__ import annotations

import uvicorn

from ai_reactivation_specialist.app import create_app
from ai_reactivation_specialist.persistence import SQLiteReactivationStore
from ai_reactivation_specialist.runtime import UnconfiguredRuntime
from ai_reactivation_specialist.settings import AppSettings


settings = AppSettings()
app = create_app(
    runtime=UnconfiguredRuntime(),
    store=SQLiteReactivationStore(settings.state_db_path),
)


def run() -> None:
    uvicorn.run(
        "ai_reactivation_specialist.main:app",
        host=settings.app_host,
        port=settings.app_port,
        log_level=settings.app_log_level,
    )
