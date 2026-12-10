"""Weather integration adapter with simulated scenario fixture, optional live Open-Meteo, and outage handling."""

from typing import Any
import httpx

from app.config import settings
from app.db import utc_now_iso


def get_weather_snapshot(lat: float, lng: float, area_name: str) -> dict[str, Any]:
    """Retrieve normalized weather conditions; never fabricate live status on outage."""
    now = utc_now_iso()

    if settings.simulate_weather_outage:
        return {
            "status": "unavailable",
            "is_simulated": False,
            "location": area_name,
            "condition": "Unavailable",
            "temperature_c": None,
            "precipitation_mm_hr": None,
            "wind_kph": None,
            "visibility_km": None,
            "severity": "unknown",
            "summary": "Live weather feed timed out (simulated outage). Manual verification required.",
            "source": "Weather Adapter (UNAVAILABLE)",
            "observed_at": now,
            "retrieved_at": now,
            "warnings": [
                "Weather provider unreachable; weather conditions are unverified.",
                "System operating in degraded fallback mode.",
            ],
        }

    if settings.use_live_weather:
        try:
            url = (
                "https://api.open-meteo.com/v1/forecast"
                f"?latitude={lat:.4f}&longitude={lng:.4f}"
                "&current=temperature_2m,precipitation,wind_speed_10m,weather_code"
            )
            with httpx.Client(timeout=3.0) as client:
                resp = client.get(url)
                resp.raise_for_status()
                data = resp.json()
            current = data.get("current", {})
            precip = float(current.get("precipitation", 0.0) or 0.0)
            wind = float(current.get("wind_speed_10m", 0.0) or 0.0)
            temp = float(current.get("temperature_2m", 0.0) or 0.0)
            return {
                "status": "ok",
                "is_simulated": False,
                "location": area_name,
                "condition": "Heavy Rain" if precip >= 5 else ("Rain" if precip > 0 else "Overcast/Clear"),
                "temperature_c": temp,
                "precipitation_mm_hr": precip,
                "wind_kph": wind,
                "visibility_km": 4.0 if precip >= 5 else 10.0,
                "severity": "severe" if precip >= 10 or wind >= 45 else "moderate",
                "summary": f"Live Open-Meteo observation: {precip:.1f} mm/h rain, {wind:.1f} km/h wind, {temp:.1f}°C.",
                "source": "Open-Meteo API (LIVE)",
                "observed_at": str(current.get("time", now)),
                "retrieved_at": now,
                "warnings": (
                    ["Heavy precipitation may create new road flooding not yet mapped."]
                    if precip >= 5
                    else []
                ),
            }
        except Exception as exc:
            return {
                "status": "degraded",
                "is_simulated": True,
                "location": area_name,
                "condition": "Heavy Monsoon Rain (Fallback Fixture)",
                "temperature_c": 26.5,
                "precipitation_mm_hr": 18.4,
                "wind_kph": 38.0,
                "visibility_km": 2.5,
                "severity": "severe",
                "summary": "Live weather fetch failed; showing clearly labelled SIMULATED fallback snapshot.",
                "source": "SIMULATED FALLBACK (Live Error)",
                "observed_at": now,
                "retrieved_at": now,
                "warnings": [
                    f"Live weather API error ({type(exc).__name__}); using SIMULATED fallback fixture."
                ],
            }

    return {
        "status": "ok",
        "is_simulated": True,
        "location": area_name,
        "condition": "Heavy Monsoon Rain & Flood Advisory",
        "temperature_c": 26.5,
        "precipitation_mm_hr": 18.4,
        "wind_kph": 38.0,
        "visibility_km": 2.5,
        "severity": "severe",
        "summary": (
            "SIMULATED scenario weather: 18.4 mm/hr rainfall, 38 km/h gusts, reduced 2.5 km visibility. "
            "Low-lying river crossings at elevated flood risk."
        ),
        "source": "SIMULATED SCENARIO FIXTURE",
        "observed_at": now,
        "retrieved_at": now,
        "warnings": [
            "Weather data is SIMULATED for demonstration; verify official meteorological advisories in real operations."
        ],
    }

