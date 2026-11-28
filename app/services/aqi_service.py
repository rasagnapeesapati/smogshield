"""Air Quality Index (AQI) lookup with Open-Meteo integration, TTL cache, and offline fallback."""

import logging
from typing import Dict, Tuple
import httpx

from app.config import settings
from app.models import AQIInfo, RiskLevel
from app.services.cache import TTLCache

logger = logging.getLogger(__name__)

OPEN_METEO_GEO_URL = "https://geocoding-api.open-meteo.com/v1/search"
OPEN_METEO_AQ_URL = "https://air-quality-api.open-meteo.com/v1/air-quality"
REQUEST_TIMEOUT_SECONDS = 5.0
DEFAULT_BASELINE_AQI = (175, 92.0, 145.0)

_aqi_cache: TTLCache[AQIInfo] = TTLCache(ttl_seconds=settings.cache_ttl_seconds)

_WINTER_BASELINES: Dict[str, Tuple[str, int, float, float]] = {
    "delhi": ("Delhi, India", 318, 178.0, 265.0),
    "new delhi": ("New Delhi, India", 318, 178.0, 265.0),
    "lahore": ("Lahore, Pakistan", 295, 162.0, 240.0),
    "beijing": ("Beijing, China", 165, 82.0, 128.0),
    "mumbai": ("Mumbai, India", 158, 68.0, 122.0),
    "kolkata": ("Kolkata, India", 210, 112.0, 174.0),
    "bengaluru": ("Bengaluru, India", 92, 31.5, 58.0),
    "london": ("London, United Kingdom", 68, 19.8, 32.0),
    "los angeles": ("Los Angeles, United States", 112, 39.5, 64.0),
}

_AQI_THRESHOLDS: Tuple[Tuple[int, str, RiskLevel], ...] = (
    (50, "Good", "low"),
    (100, "Moderate", "moderate"),
    (150, "Unhealthy for Sensitive Groups", "high"),
    (200, "Unhealthy", "high"),
    (300, "Very Unhealthy", "very_high"),
)


def classify_aqi(us_aqi: int) -> Tuple[str, RiskLevel]:
    """Map US AQI score to (human category, internal risk_level)."""
    for ceiling, category, risk_level in _AQI_THRESHOLDS:
        if us_aqi <= ceiling:
            return category, risk_level
    return "Hazardous", "severe"


def _build_baseline_aqi(city: str) -> AQIInfo:
    """Construct a deterministic winter-smog baseline for offline or unknown cities."""
    key = city.strip().lower()
    if key in _WINTER_BASELINES:
        resolved, aqi, pm25, pm10 = _WINTER_BASELINES[key]
    else:
        aqi, pm25, pm10 = DEFAULT_BASELINE_AQI
        resolved = city.strip()
    category, risk_level = classify_aqi(aqi)
    return AQIInfo(
        city=city.strip(),
        resolved_location=resolved,
        us_aqi=aqi,
        pm25_ug_m3=pm25,
        pm10_ug_m3=pm10,
        category=category,
        risk_level=risk_level,
        source="estimated_baseline",
    )


async def _query_open_meteo(city: str) -> AQIInfo:
    """Query Open-Meteo Geocoding and Air Quality endpoints for live metrics."""
    async with httpx.AsyncClient(timeout=REQUEST_TIMEOUT_SECONDS) as client:
        geo_resp = await client.get(
            OPEN_METEO_GEO_URL,
            params={"name": city.strip(), "count": 1, "language": "en", "format": "json"},
        )
        geo_resp.raise_for_status()
        results = geo_resp.json().get("results") or []
        if not results:
            return _build_baseline_aqi(city)

        loc = results[0]
        resolved_parts = [p for p in (loc.get("name"), loc.get("admin1"), loc.get("country")) if p]
        resolved_location = ", ".join(resolved_parts)

        aq_resp = await client.get(
            OPEN_METEO_AQ_URL,
            params={
                "latitude": loc["latitude"],
                "longitude": loc["longitude"],
                "current": "us_aqi,pm2_5,pm10",
            },
        )
        aq_resp.raise_for_status()
        current = aq_resp.json().get("current") or {}

        us_aqi = int(round(float(current.get("us_aqi") or 120)))
        pm25 = round(float(current.get("pm2_5") or 42.0), 1)
        pm10 = round(float(current.get("pm10") or 75.0), 1)
        category, risk_level = classify_aqi(us_aqi)

        return AQIInfo(
            city=city.strip(),
            resolved_location=resolved_location,
            us_aqi=max(0, min(1000, us_aqi)),
            pm25_ug_m3=max(0.0, pm25),
            pm10_ug_m3=max(0.0, pm10),
            category=category,
            risk_level=risk_level,
            source="open_meteo_live",
        )


async def fetch_city_aqi(city: str) -> AQIInfo:
    """Fetch current AQI for a city using Open-Meteo, with TTL caching and safe fallback."""
    cache_key = city.strip().lower()
    cached = _aqi_cache.get(cache_key)
    if cached is not None:
        return cached

    try:
        info = await _query_open_meteo(city)
    except (httpx.HTTPError, KeyError, ValueError, TypeError) as exc:
        logger.warning("Live AQI lookup failed for '%s' (%s); using baseline.", city, type(exc).__name__)
        info = _build_baseline_aqi(city)

    _aqi_cache.set(cache_key, info)
    return info


def clear_aqi_cache() -> None:
    """Clear AQI cache (useful in unit tests)."""
    _aqi_cache.clear()
