from __future__ import annotations

from pathlib import Path

from ai_reactivation_specialist.contracts import Channel, ReactivationResult
from ai_reactivation_specialist.persistence import SQLiteReactivationStore


def test_sqlite_store_round_trips_saved_results(tmp_path: Path) -> None:
    store = SQLiteReactivationStore(tmp_path / "reactivation.db")
    result = ReactivationResult(
        request_id="req-123",
        tenant_id="tenant-123",
        mode="outbound",
        recommended_channel=Channel.EMAIL,
    )

    store.save_result(contact_external_id="contact-123", result=result)

    loaded = store.list_results_for_contact("tenant-123", "contact-123")

    assert len(loaded) == 1
    assert loaded[0].request_id == "req-123"
