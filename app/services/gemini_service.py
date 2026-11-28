"""Gemini API advisory generator with structured JSON output, caching, and offline fallback."""

import hashlib
import json
import logging
from typing import Any, Dict, List

from app.config import settings
from app.models import (
    AQIInfo,
    AdvisoryResponse,
    HouseholdProfile,
    ImpactSummary,
    IndoorHack,
    RoutineItem,
    SustainableAlternative,
    copy_model_with,
    model_to_dict,
)
from app.services.cache import TTLCache
from app.services.prompt_builder import build_advisory_prompt

logger = logging.getLogger(__name__)

AQI_BUCKET_SIZE = 25
_advisory_cache: TTLCache[AdvisoryResponse] = TTLCache(ttl_seconds=settings.cache_ttl_seconds)


def _build_cache_key(profile: HouseholdProfile, aqi: AQIInfo) -> str:
    """Create a deterministic SHA-256 cache key bucketed by 25-point AQI bands."""
    aqi_bucket = (aqi.us_aqi // AQI_BUCKET_SIZE) * AQI_BUCKET_SIZE
    payload = {
        "profile": model_to_dict(profile),
        "aqi_bucket": aqi_bucket,
        "resolved": aqi.resolved_location,
    }
    return hashlib.sha256(json.dumps(payload, sort_keys=True).encode("utf-8")).hexdigest()


def _build_routine_items(us_aqi: int) -> List[RoutineItem]:
    """Generate time-windowed winter inversion routine guidance."""
    outdoor = (
        "Avoid outdoor exercise; wear a well-fitted N95/KN95 mask for essential errands."
        if us_aqi >= 151
        else "Keep outdoor activity light to moderate and prefer low-traffic side streets."
    )
    return [
        RoutineItem(
            time_window="06:00 – 10:30 (Morning Inversion Peak)",
            action=f"Keep windows sealed; run indoor filtration or wet-mop entryways. {outdoor}",
            why_it_helps="Morning cold air traps tailpipe and heating smoke close to breathing height.",
        ),
        RoutineItem(
            time_window="12:30 – 15:30 (Midday Dispersion Window)",
            action="Cross-ventilate for 15–20 minutes only if outdoor AQI dips below 150; otherwise recirculate.",
            why_it_helps="Solar warming lifts the inversion layer briefly, diluting indoor CO2 without heavy smog.",
        ),
        RoutineItem(
            time_window="17:30 – 22:00 (Evening Smog Build-up)",
            action="Close balcony doors before dusk, use exhaust/lid-on cooking, and consolidate evening trips.",
            why_it_helps="Evening traffic and cooler air rapidly spike PM2.5; sealing early prevents overnight buildup.",
        ),
    ]


def _build_indoor_hacks(profile: HouseholdProfile) -> List[IndoorHack]:
    """Generate budget-matched indoor air quality hacks."""
    return [
        IndoorHack(
            title="Seal Door & Window Gaps with Rolled Towels or Weatherstripping",
            steps="Block bottom door gaps and loose window frames in bedrooms first to create a clean-air sleep zone.",
            cost_tier="Zero Cost" if profile.budget_tier == "zero_cost" else "Low Cost ($2–$5)",
            estimated_pm25_drop_pct=22,
        ),
        IndoorHack(
            title=(
                "Run Existing HEPA Purifier on Medium-Continuous in Main Bedroom"
                if profile.has_air_purifier
                else "DIY Box-Fan + MERV-13 Filter (Corsi-Rosenthal Mini)"
            ),
            steps=(
                "Place purifier away from walls, close bedroom doors, and clean pre-filter weekly."
                if profile.has_air_purifier
                else "Tape a 20x20 MERV-13 furnace filter securely to the intake side of a standard box fan."
            ),
            cost_tier="Existing Gear" if profile.has_air_purifier else "Low Budget ($20–$35)",
            estimated_pm25_drop_pct=45 if profile.has_air_purifier else 38,
        ),
        IndoorHack(
            title="Switch Dry Sweeping to Damp Microfiber Mopping",
            steps="Wipe floors and window sills with a damp cloth daily instead of dry brooms or unfiltered vacuums.",
            cost_tier="Zero Cost",
            estimated_pm25_drop_pct=15,
        ),
    ]


def _build_sustainable_alternatives(
    profile: HouseholdProfile,
    impact: ImpactSummary,
) -> List[SustainableAlternative]:
    """Generate commute and home-energy swaps paired with CO2e impact."""
    if profile.commute_mode in ("car", "two_wheeler", "carpool"):
        commute_swap = SustainableAlternative(
            current_habit=f"Daily {profile.commute_km_per_day:.0f} km {profile.commute_mode.replace('_', ' ')} commute",
            sustainable_swap="Shift 3 days/week to metro/bus or carpool + batch errands into one trip",
            direct_impact="Cuts tailpipe NOx and PM2.5 in your neighborhood while shielding you inside filtered transit.",
            co2e_saved_kg_per_week=round(max(1.5, impact.weekly_co2e_saved_kg * 0.65), 1),
        )
    else:
        commute_swap = SustainableAlternative(
            current_habit=f"Current {profile.commute_mode.replace('_', ' ')} routine",
            sustainable_swap="Combine household deliveries and wear N95 protection during peak traffic hours",
            direct_impact="Minimizes personal PM2.5 inhalation while keeping your transport footprint near zero.",
            co2e_saved_kg_per_week=1.2,
        )

    home_swap = SustainableAlternative(
        current_habit=f"Home cooking ({profile.cooking_fuel.replace('_', ' ')}) & heating ({profile.heating_type.replace('_', ' ')})",
        sustainable_swap="Use lids/pressure cooking, electric kettle/induction where available, and thermal curtains at night",
        direct_impact="Directly removes indoor NO2 and ultrafine particles while cutting winter energy waste.",
        co2e_saved_kg_per_week=round(max(1.0, impact.weekly_co2e_saved_kg * 0.35), 1),
    )
    return [commute_swap, home_swap]


def _build_fallback_advisory(
    profile: HouseholdProfile,
    aqi: AQIInfo,
    impact: ImpactSummary,
) -> AdvisoryResponse:
    """Assemble deterministic fallback advisory when Gemini API is unavailable."""
    vulnerable = [
        label
        for flag, label in (
            (profile.has_children, "children"),
            (profile.has_seniors, "older adults"),
            (profile.respiratory_sensitivity, "members with respiratory sensitivity"),
        )
        if flag
    ]
    audience_note = f" Extra protection is prioritized for {', '.join(vulnerable)}." if vulnerable else ""

    return AdvisoryResponse(
        aqi=aqi,
        headline=(
            f"{aqi.category} Air Alert in {aqi.resolved_location} (US AQI {aqi.us_aqi}): "
            f"Cut indoor PM2.5 by ~{impact.pm25_exposure_reduction_pct}%"
        ),
        risk_summary=(
            f"Outdoor PM2.5 is {aqi.pm25_ug_m3} µg/m³ ({aqi.category}). During winter temperature "
            f"inversions, fine particles trap near ground level in early morning and late evening.{audience_note}"
        ),
        daily_routine=_build_routine_items(aqi.us_aqi),
        indoor_hacks=_build_indoor_hacks(profile),
        sustainable_alternatives=_build_sustainable_alternatives(profile, impact),
        impact=impact,
        community_action=(
            "Share daily midday ventilation alerts in your apartment or school group, organize a "
            "carpool/walking-bus for school runs, and report open leaf or waste burning to civic helplines."
        ),
        generation_mode="deterministic_fallback",
        cached=False,
    )


def _call_gemini_sync(
    profile: HouseholdProfile,
    aqi: AQIInfo,
    impact: ImpactSummary,
) -> Dict[str, Any]:
    """Call Google Gemini API using google-genai SDK and return parsed JSON dict."""
    from google import genai
    from google.genai import types

    client = genai.Client(api_key=settings.gemini_api_key)
    prompt = build_advisory_prompt(profile, aqi, impact)
    response = client.models.generate_content(
        model=settings.gemini_model,
        contents=prompt,
        config=types.GenerateContentConfig(
            response_mime_type="application/json",
            temperature=0.35,
        ),
    )
    return json.loads((response.text or "").strip())


async def generate_advisory(
    profile: HouseholdProfile,
    aqi: AQIInfo,
    impact: ImpactSummary,
) -> AdvisoryResponse:
    """Generate a tailored SmogShield advisory using Gemini API with caching and fallback."""
    cache_key = _build_cache_key(profile, aqi)
    cached = _advisory_cache.get(cache_key)
    if cached is not None:
        return copy_model_with(cached, cached=True)

    if settings.has_gemini_key:
        try:
            data = _call_gemini_sync(profile, aqi, impact)
            advisory = AdvisoryResponse(
                aqi=aqi,
                headline=str(data["headline"])[:220],
                risk_summary=str(data["risk_summary"])[:500],
                daily_routine=[RoutineItem(**item) for item in data["daily_routine"][:4]],
                indoor_hacks=[IndoorHack(**item) for item in data["indoor_hacks"][:4]],
                sustainable_alternatives=[
                    SustainableAlternative(**item) for item in data["sustainable_alternatives"][:4]
                ],
                impact=impact,
                community_action=str(data["community_action"])[:400],
                generation_mode="gemini_live",
                cached=False,
            )
            _advisory_cache.set(cache_key, advisory)
            return advisory
        except (ValueError, KeyError, TypeError, json.JSONDecodeError) as exc:
            logger.warning("Gemini response parsing failed (%s); using fallback.", type(exc).__name__)
        except Exception as exc:
            logger.warning("Gemini API request failed (%s); using fallback.", type(exc).__name__)

    fallback = _build_fallback_advisory(profile, aqi, impact)
    _advisory_cache.set(cache_key, fallback)
    return fallback


def clear_advisory_cache() -> None:
    """Clear advisory cache (useful in unit tests)."""
    _advisory_cache.clear()
