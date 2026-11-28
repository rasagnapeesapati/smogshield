"""Deterministic impact calculator for indoor PM2.5 exposure and CO2e savings."""

from app.models import AQIInfo, HouseholdProfile, ImpactSummary

# Simplified emission factors (kg CO2e per km) for passenger commute modes
_COMMUTE_KG_PER_KM = {
    "car": 0.192,
    "two_wheeler": 0.084,
    "carpool": 0.096,
    "public_transit": 0.045,
    "walk_cycle": 0.0,
    "remote": 0.0,
}

INFILTRATION_WITH_PURIFIER = 0.45
INFILTRATION_NO_PURIFIER = 0.62
BASE_REDUCTION_PCT = 38
MAX_REDUCTION_PCT = 80
MIN_PROJECTED_PM25 = 5.0
WORKDAYS_PER_WEEK = 5.0
WEEKS_PER_YEAR = 52.0
COMMUTE_SHIFT_FRACTION = 0.6


def calculate_household_impact(profile: HouseholdProfile, aqi: AQIInfo) -> ImpactSummary:
    """Estimate indoor PM2.5 reduction and weekly CO2e savings from tailored interventions."""
    infiltration_ratio = (
        INFILTRATION_WITH_PURIFIER if profile.has_air_purifier else INFILTRATION_NO_PURIFIER
    )
    indoor_source_ug = 0.0
    if profile.cooking_fuel == "biomass_wood":
        indoor_source_ug += 45.0
    elif profile.cooking_fuel == "lpg_gas":
        indoor_source_ug += 8.0

    if profile.heating_type == "wood_coal_stove":
        indoor_source_ug += 55.0
    elif profile.heating_type == "gas_heater":
        indoor_source_ug += 10.0

    baseline_indoor = round(aqi.pm25_ug_m3 * infiltration_ratio + indoor_source_ug, 1)

    reduction_pct = BASE_REDUCTION_PCT
    if profile.has_air_purifier:
        reduction_pct += 24
    elif profile.budget_tier in ("low_budget", "moderate"):
        reduction_pct += 18

    if profile.cooking_fuel == "biomass_wood":
        reduction_pct += 12
    if profile.heating_type == "wood_coal_stove":
        reduction_pct += 10

    reduction_pct = min(MAX_REDUCTION_PCT, reduction_pct)
    projected_indoor = round(
        max(MIN_PROJECTED_PM25, baseline_indoor * (1.0 - reduction_pct / 100.0)),
        1,
    )

    weekly_km = profile.commute_km_per_day * WORKDAYS_PER_WEEK
    current_commute_kg = weekly_km * _COMMUTE_KG_PER_KM[profile.commute_mode]

    if profile.commute_mode in ("car", "two_wheeler"):
        target_rate = _COMMUTE_KG_PER_KM["public_transit"]
        commute_saved_kg = max(
            0.0,
            (current_commute_kg - weekly_km * target_rate) * COMMUTE_SHIFT_FRACTION,
        )
    elif profile.commute_mode == "carpool":
        commute_saved_kg = max(0.0, weekly_km * 0.03)
    else:
        commute_saved_kg = 0.0

    fuel_saved_kg = 0.0
    if profile.cooking_fuel == "biomass_wood":
        fuel_saved_kg += 14.0
    elif profile.cooking_fuel == "lpg_gas":
        fuel_saved_kg += 2.8

    if profile.heating_type == "wood_coal_stove":
        fuel_saved_kg += 22.0
    elif profile.heating_type == "gas_heater":
        fuel_saved_kg += 6.5

    weekly_co2e_saved = round(commute_saved_kg + fuel_saved_kg, 1)
    annual_co2e_saved = round(weekly_co2e_saved * WEEKS_PER_YEAR, 1)

    methodology_note = (
        "Estimates combine outdoor-to-indoor PM2.5 infiltration ratios (0.45–0.62) with indoor "
        "cooking/heating source loads, 5-day commute emission factors, and standard IAQ filtration gains."
    )

    return ImpactSummary(
        baseline_indoor_pm25=baseline_indoor,
        projected_indoor_pm25=projected_indoor,
        pm25_exposure_reduction_pct=reduction_pct,
        weekly_co2e_saved_kg=weekly_co2e_saved,
        annual_co2e_saved_kg=annual_co2e_saved,
        methodology_note=methodology_note,
    )
