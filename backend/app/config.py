"""Application configuration and runtime simulation flags for ReliefGrid."""

from dataclasses import dataclass, field
from pathlib import Path
import os


BASE_DIR = Path(__file__).resolve().parent.parent


@dataclass
class Settings:
    """Runtime settings for ReliefGrid MVP."""

    db_path: Path = field(
        default_factory=lambda: Path(
            os.environ.get("RELIEFGRID_DB_PATH", str(BASE_DIR / "reliefgrid.db"))
        )
    )
    inventory_freshness_hours: int = 6
    vehicle_freshness_hours: int = 4
    cors_origins: list[str] = field(
        default_factory=lambda: [
            "http://localhost:5173",
            "http://127.0.0.1:5173",
            "http://localhost:8000",
            "http://127.0.0.1:8000",
        ]
    )
    # Demo failure-mode toggles (mutable in-memory for live degraded-state demos)
    simulate_weather_outage: bool = False
    simulate_routing_outage: bool = False
    simulate_malformed_agent: bool = False
    use_live_weather: bool = False


settings = Settings()

