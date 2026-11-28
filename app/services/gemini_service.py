"""Gemini API advisory generator with structured JSON output, caching, and offline fallback."""

import hashlib
import json
import logging
import time
from typing import Any, Dict, Tuple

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

logger = logging.getLogger(__name__)

# In-memory TTL cache for advisory plans
_ADVISORY_CACHE: Dict[str, Tuple[float, AdvisoryResponse]] = {}
AQI_BUCKET_SIZE = 25


def _build_cache_key(profile: HouseholdProfile, aqi: AQIInfo) -> str:
    aqi_bucket = (aqi.us_aqi // AQI_BUCKET_SIZE) * AQI_BUCKET_SIZE
    payload = {
        "profile": model_to_dict(profile),
        "aqi_bucket": aqi_bucket,
        "resolved": aqi.resolved_location,
    }
    raw = json.dumps(payload, sort_keys=True)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def _build_fallback_advisory(
    profile: HouseholdProfile,
    aqi: AQIInfo,
    impact: ImpactSummary,
) -> AdvisoryResponse:
    """Deterministic, context-aware fallback when Gemini API key is absent or unavailable."""
    vulnerable_group = []
    if profile.has_children:
        vulnerable_group.append("children")
    if profile.has_seniors:
        vulnerable_group.append("older adults")
    if profile.respiratory_sensitivity:
        vulnerable_group.append("members with respiratory sensitivity")

    audience_note = (
        f" Extra protection is prioritized for {', '.join(vulnerable_group)}."
        if vulnerable_group
        else ""
    )

    headline = (
        f"{aqi.category} Air Alert in {aqi.resolved_location} (US AQI {aqi.us_aqi}): "
        f"Cut indoor PM2.5 by ~{impact.pm25_exposure_reduction_pct}%"
    )
    risk_summary = (
        f"Outdoor PM2.5 is {aqi.pm25_ug_m3} µg/m³ ({aqi.category}). During winter temperature "
        f"inversions, fine particles trap near ground level in the early morning and late evening."
        f"{audience_note}"
    )

    outdoor_guidance = (
        "Avoid outdoor exercise; wear a well-fitted N95/KN95 mask for essential errands."
        if aqi.us_aqi >= 151
        else "Keep outdoor activity light to moderate and prefer low-traffic side streets."
    )

    daily_routine = [
        RoutineItem(
            time_window="06:00 – 10:30 (Morning Inversion Peak)",
            action="Keep windows sealed; run indoor filtration or wet-mop entryways. " + outdoor_guidance,
            why_it_helps="Morning cold air traps tailpipe and heating smoke close to breathing height.",
        ),
        RoutineItem(
            time_window="12:30 – 15:30 (Midday Dispersion Window)",
            action="Cross-ventilate for 15–20 minutes only if outdoor AQI dips below 150; otherwise keep recirculating.",
            why_it_helps="Solar warming lifts the inversion layer briefly, diluting indoor CO2 without heavy smog.",
        ),
        RoutineItem(
            time_window="17:30 – 22:00 (Evening Smog Build-up)",
            action="Close balcony doors before dusk, use exhaust/lid-on cooking, and shift errands to remote/consolidated trips.",
            why_it_helps="Evening traffic and cooler air rapidly spike PM2.5; sealing early prevents overnight buildup.",
        ),
    ]

    indoor_hacks = [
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
            steps="Wipe floors and window sills with a damp cloth daily instead of dry brooms or un-filtered vacuums.",
            cost_tier="Zero Cost",
            estimated_pm25_drop_pct=15,
        ),
    ]

    commute_swap = (
        SustainableAlternative(
            current_habit=f"Daily {profile.commute_km_per_day:.0f} km {profile.commute_mode.replace('_', ' ')} commute",
            sustainable_swap="Shift 3 days/week to metro/bus or carpool + batch errands into one trip",
            direct_impact="Cuts tailpipe NOx and PM2.5 in your neighborhood while shielding you inside filtered transit.",
            co2e_saved_kg_per_week=round(max(1.5, impact.weekly_co2e_saved_kg * 0.65), 1),
        )
        if profile.commute_mode in ("car", "two_wheeler", "carpool")
        else SustainableAlternative(
            current_habit=f"Current {profile.commute_mode.replace('_', ' ')} routine",
            sustainable_swap="Combine household deliveries and wear N95 protection during peak traffic hours",
            direct_impact="Minimizes personal PM2.5 inhalation while keeping your transport footprint near zero.",
            co2e_saved_kg_per_week=1.2,
        )
    )

    home_swap = SustainableAlternative(
        current_habit=f"Home cooking ({profile.cooking_fuel.replace('_', ' ')}) & heating ({profile.heating_type.replace('_', ' ')})",
        sustainable_swap="Use lids/pressure cooking, electric kettle/induction where available, and thermal curtains at night",
        direct_impact="Directly removes indoor NO2 and ultrafine particles while cutting winter energy waste.",
        co2e_saved_kg_per_week=round(max(1.0, impact.weekly_co2e_saved_kg * 0.35), 1),
    )

    community_action = (
        "Share daily midday ventilation alerts in your apartment or school group, organize a "
        "carpool/walking-bus for school runs, and report open leaf or waste burning to local civic helplines."
    )

    return AdvisoryResponse(
        aqi=aqi,
        headline=headline,
        risk_summary=risk_summary,
        daily_routine=daily_routine,
        indoor_hacks=indoor_hacks,
        sustainable_alternatives=[commute_swap, home_swap],
        impact=impact,
        community_action=community_action,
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

    prompt = f"""
You are SmogShield, a practical, science-grounded winter smog and urban air quality advisor.
Generate a personalized, actionable plan for this household in JSON format ONLY.

Location & Live Air Quality:
- Location: {aqi.resolved_location}
- US AQI: {aqi.us_aqi} ({aqi.category})
- PM2.5: {aqi.pm25_ug_m3} µg/m³, PM10: {aqi.pm10_ug_m3} µg/m³

Household Context:
- Household size: {profile.household_size}
- Children under 12: {profile.has_children}
- Older adults 65+: {profile.has_seniors}
- Respiratory sensitivity (asthma/COPD): {profile.respiratory_sensitivity}
- Commute: {profile.commute_mode}, {profile.commute_km_per_day} km/day
- Cooking fuel: {profile.cooking_fuel}
- Heating type: {profile.heating_type}
- Owns HEPA purifier: {profile.has_air_purifier}
- Budget tier for IAQ hacks: {profile.budget_tier}
- Additional notes: {profile.lifestyle_notes or "None"}

Pre-computed Quantified Impact (keep consistent with these numbers):
- Estimated indoor PM2.5 exposure reduction: {impact.pm25_exposure_reduction_pct}%
- Estimated weekly CO2e saved: {impact.weekly_co2e_saved_kg} kg/week

Return valid JSON matching this exact schema:
{{
  "headline": "concise 1-sentence alert + key action",
  "risk_summary": "2-sentence plain-language explanation of current smog risk for this household",
  "daily_routine": [
    {{"time_window": "e.g. 06:00 - 10:30", "action": "...", "why_it_helps": "..."}}
  ],
  "indoor_hacks": [
    {{"title": "...", "steps": "...", "cost_tier": "...", "estimated_pm25_drop_pct": 25}}
  ],
  "sustainable_alternatives": [
    {{"current_habit": "...", "sustainable_swap": "...", "direct_impact": "...", "co2e_saved_kg_per_week": 4.5}}
  ],
  "community_action": "1-2 sentences on a neighborhood/school/community smog-reduction action"
}}
Provide exactly 3 daily_routine items, 3 indoor_hacks, and 2 sustainable_alternatives.
"""

    response = client.models.generate_content(
        model=settings.gemini_model,
        contents=prompt,
        config=types.GenerateContentConfig(
            response_mime_type="application/json",
            temperature=0.35,
        ),
    )
    text = (response.text or "").strip()
    return json.loads(text)


async def generate_advisory(
    profile: HouseholdProfile,
    aqi: AQIInfo,
    impact: ImpactSummary,
) -> AdvisoryResponse:
    """Generate a tailored SmogShield advisory using Gemini API with caching and fallback."""
    cache_key = _build_cache_key(profile, aqi)
    now = time.time()

    cached = _ADVISORY_CACHE.get(cache_key)
    if cached and cached[0] > now:
        return copy_model_with(cached[1], cached=True)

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
            _ADVISORY_CACHE[cache_key] = (now + settings.cache_ttl_seconds, advisory)
            return advisory
        except (ValueError, KeyError, TypeError, json.JSONDecodeError) as exc:
            logger.warning("Gemini response parsing failed (%s); using fallback.", type(exc).__name__)
        except Exception as exc:
            logger.warning("Gemini API request failed (%s); using fallback.", type(exc).__name__)

    fallback = _build_fallback_advisory(profile, aqi, impact)
    _ADVISORY_CACHE[cache_key] = (now + settings.cache_ttl_seconds, fallback)
    return fallback


def clear_advisory_cache() -> None:
    """Clear advisory cache (useful in unit tests)."""
    _ADVISORY_CACHE.clear()
