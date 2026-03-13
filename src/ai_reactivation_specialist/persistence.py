from __future__ import annotations

import sqlite3
from pathlib import Path

from ai_reactivation_specialist.contracts import ReactivationAttempt, ReactivationResult


class SQLiteReactivationStore:
    def __init__(self, database_path: str | Path) -> None:
        self.database_path = Path(database_path)
        self.database_path.parent.mkdir(parents=True, exist_ok=True)
        self._initialize()

    def _connect(self) -> sqlite3.Connection:
        return sqlite3.connect(self.database_path)

    def _initialize(self) -> None:
        with self._connect() as connection:
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS reactivation_results (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    tenant_id TEXT NOT NULL,
                    contact_external_id TEXT NOT NULL,
                    request_id TEXT NOT NULL,
                    mode TEXT NOT NULL,
                    payload_json TEXT NOT NULL,
                    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
                )
                """
            )

    def is_healthy(self) -> bool:
        with self._connect() as connection:
            connection.execute("SELECT 1")
        return True

    def save_result(
        self, *, contact_external_id: str, result: ReactivationResult
    ) -> None:
        with self._connect() as connection:
            connection.execute(
                """
                INSERT INTO reactivation_results (
                    tenant_id,
                    contact_external_id,
                    request_id,
                    mode,
                    payload_json
                ) VALUES (?, ?, ?, ?, ?)
                """,
                (
                    result.tenant_id,
                    contact_external_id,
                    result.request_id,
                    result.mode,
                    result.model_dump_json(),
                ),
            )

    def list_results_for_contact(
        self, tenant_id: str, contact_external_id: str
    ) -> list[ReactivationResult]:
        with self._connect() as connection:
            rows = connection.execute(
                """
                SELECT payload_json
                FROM reactivation_results
                WHERE tenant_id = ? AND contact_external_id = ?
                ORDER BY id ASC
                """,
                (tenant_id, contact_external_id),
            ).fetchall()

        return [ReactivationResult.model_validate_json(row[0]) for row in rows]

    def last_result_for_contact(
        self, tenant_id: str, contact_external_id: str
    ) -> ReactivationResult | None:
        results = self.list_results_for_contact(tenant_id, contact_external_id)
        if not results:
            return None
        return results[-1]

    def list_attempts_for_contact(
        self, tenant_id: str, contact_external_id: str
    ) -> list[ReactivationAttempt]:
        results = self.list_results_for_contact(tenant_id, contact_external_id)
        attempts: list[ReactivationAttempt] = []
        for result in results:
            attempts.append(
                ReactivationAttempt(
                    external_id=result.request_id,
                    channel=result.recommended_channel,
                    status=result.status,
                    summary=result.message_brief,
                )
            )
        return attempts
