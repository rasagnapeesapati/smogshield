"""Air Quality Index (AQI) lookup with Open-Meteo integration, TTL cache, and offline fallback."""

import logging
import time
from typing import Dict, Tuple
import httpx

from app.config import settings
from app.models import AQIInfo, RiskLevel

logger = logging.getLogger(__name__)

OPEN_METEO_GEO_URL = "https://geocoding-api.open-meteo.com/v1/search"
OPEN_METEO_AQ_URL = "https://air-quality-api.open-meteo.com/v1/air-quality"
REQUEST_TIMEOUT_SECONDS = 5.0
DEFAULT_BASELINE_AQI = (175, 92.0, 145.0)

# In-memory TTL cache: city_key -> (expires_at_epoch, AQIInfo)
_AQI_CACHE: Dict[str, Tuple[float, AQIInfo]] = {}

# Representative winter-smog fallback baselines used only if live API is unreachable.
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


def classify_aqi(us_aqi: int) -> Tuple[str, RiskLevel]:
    """Map US AQI score to (human category, internal risk_level)."""
    if us_aqi <= 50:
        return "Good", "low"
    if us_aqi <= 100:
        return "Moderate", "moderate"
    if us_aqi <= 150:
        return "Unhealthy for Sensitive Groups", "high"
    if us_aqi <= 200:
        return "Unhealthy", "high"
    if us_aqi <= 300:
        return "Very Unhealthy", "very_high"
    return "Hazardous", "severe"


def _build_baseline_aqi(city: str) -> AQIInfo:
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


async def fetch_city_aqi(city: str) -> AQIInfo:
    """Fetch current AQI for a city using Open-Meteo, with TTL caching and safe fallback."""
    cache_key = city.strip().lower()
    now = time.time()

    cached = _AQI_CACHE.get(cache_key)
    if cached and cached[0] > now:
        return cached[1]

    try:
        async with httpx.AsyncClient(timeout=REQUEST_TIMEOUT_SECONDS) as client:
            geo_resp = await client.get(
                OPEN_METEO_GEO_URL,
                params={"name": city.strip(), "count": 1, "language": "en", "format": "json"},
            )
            geo_resp.raise_for_status()
            results = geo_resp.json().get("results") or []
            if not results:
                baseline = _build_baseline_aqi(city)
                _AQI_CACHE[cache_key] = (now + settings.cache_ttl_seconds, baseline)
                return baseline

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

            info = AQIInfo(
                city=city.strip(),
                resolved_location=resolved_location,
                us_aqi=max(0, min(1000, us_aqi)),
                pm25_ug_m3=max(0.0, pm25),
                pm10_ug_m3=max(0.0, pm10),
                category=category,
                risk_level=risk_level,
                source="open_meteo_live",
            )
            _AQI_CACHE[cache_key] = (now + settings.cache_ttl_seconds, info)
            return info
    except (httpx.HTTPError, KeyError, ValueError, TypeError) as exc:
        logger.warning("Live AQI lookup failed for '%s' (%s); using baseline.", city, type(exc).__name__)
        baseline = _build_baseline_aqi(city)
        _AQI_CACHE[cache_key] = (now + settings.cache_ttl_seconds, baseline)
        return baseline


def clear_aqi_cache() -> None:
    """Clear AQI cache (useful in unit tests)."""
    _AQI_CACHE.clear()
