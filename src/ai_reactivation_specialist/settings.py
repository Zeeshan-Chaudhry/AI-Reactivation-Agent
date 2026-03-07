from __future__ import annotations

from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class AppSettings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_prefix="REACTIVATION_",
        extra="ignore",
    )

    app_host: str = "0.0.0.0"
    app_port: int = Field(default=8000, alias="PORT")
    app_log_level: str = "info"
    state_dir: Path = Path("./data")
    state_db_name: str = "reactivation.db"

    @property
    def state_db_path(self) -> Path:
        return self.state_dir / self.state_db_name
