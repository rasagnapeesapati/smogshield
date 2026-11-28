"""Deterministic impact calculator for indoor PM2.5 exposure and CO2e savings."""

from app.models import AQIInfo, HouseholdProfile, ImpactSummary

_COMMUTE_KG_PER_KM = {
    "car": 0.192,
    "two_wheeler": 0.084,
    "carpool": 0.096,
    "public_transit": 0.045,
    "walk_cycle": 0.0,
    "remote": 0.0,
}

_COOKING_PM25_LOAD = {"biomass_wood": 45.0, "lpg_gas": 8.0, "electric_induction": 0.0}
_HEATING_PM25_LOAD = {"wood_coal_stove": 55.0, "gas_heater": 10.0, "electric_space_heater": 0.0, "none": 0.0}
_COOKING_CO2_SAVED = {"biomass_wood": 14.0, "lpg_gas": 2.8, "electric_induction": 0.0}
_HEATING_CO2_SAVED = {"wood_coal_stove": 22.0, "gas_heater": 6.5, "electric_space_heater": 0.0, "none": 0.0}

INFILTRATION_WITH_PURIFIER = 0.45
INFILTRATION_NO_PURIFIER = 0.62
BASE_REDUCTION_PCT = 38
MAX_REDUCTION_PCT = 80
MIN_PROJECTED_PM25 = 5.0
WORKDAYS_PER_WEEK = 5.0
WEEKS_PER_YEAR = 52.0
COMMUTE_SHIFT_FRACTION = 0.6


def _compute_commute_savings_kg(mode: str, daily_km: float) -> float:
    """Estimate weekly CO2e savings (kg) from shifting high-emission commutes."""
    weekly_km = daily_km * WORKDAYS_PER_WEEK
    current_kg = weekly_km * _COMMUTE_KG_PER_KM[mode]
    if mode in ("car", "two_wheeler"):
        transit_kg = weekly_km * _COMMUTE_KG_PER_KM["public_transit"]
        return max(0.0, (current_kg - transit_kg) * COMMUTE_SHIFT_FRACTION)
    if mode == "carpool":
        return max(0.0, weekly_km * 0.03)
    return 0.0


def calculate_household_impact(profile: HouseholdProfile, aqi: AQIInfo) -> ImpactSummary:
    """Estimate indoor PM2.5 reduction and weekly CO2e savings from tailored interventions."""
    infiltration = INFILTRATION_WITH_PURIFIER if profile.has_air_purifier else INFILTRATION_NO_PURIFIER
    indoor_load = _COOKING_PM25_LOAD[profile.cooking_fuel] + _HEATING_PM25_LOAD[profile.heating_type]
    baseline_indoor = round(aqi.pm25_ug_m3 * infiltration + indoor_load, 1)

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
    projected_indoor = round(max(MIN_PROJECTED_PM25, baseline_indoor * (1.0 - reduction_pct / 100.0)), 1)

    commute_saved = _compute_commute_savings_kg(profile.commute_mode, profile.commute_km_per_day)
    fuel_saved = _COOKING_CO2_SAVED[profile.cooking_fuel] + _HEATING_CO2_SAVED[profile.heating_type]
    weekly_co2e_saved = round(commute_saved + fuel_saved, 1)

    return ImpactSummary(
        baseline_indoor_pm25=baseline_indoor,
        projected_indoor_pm25=projected_indoor,
        pm25_exposure_reduction_pct=reduction_pct,
        weekly_co2e_saved_kg=weekly_co2e_saved,
        annual_co2e_saved_kg=round(weekly_co2e_saved * WEEKS_PER_YEAR, 1),
        methodology_note=(
            "Estimates combine outdoor-to-indoor PM2.5 infiltration ratios (0.45–0.62) with indoor "
            "cooking/heating source loads, 5-day commute emission factors, and standard IAQ filtration gains."
        ),
    )
