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


def calculate_household_impact(profile: HouseholdProfile, aqi: AQIInfo) -> ImpactSummary:
    """Estimate indoor PM2.5 reduction and weekly CO2e savings from tailored interventions.

    Methodology:
    - Without mitigation, indoor PM2.5 during winter smog typically infiltrates at ~55% of
      outdoor PM2.5, plus indoor sources (biomass/gas cooking or solid-fuel heating).
    - Sealing drafts, timed midday ventilation, wet mopping, and HEPA or DIY box-fan
      filtration reduce indoor PM2.5 by 35% to 75% depending on purifier & budget tier.
    - Commute shifts (5 days/week) and clean cooking/heating swaps yield direct weekly CO2e savings.
    """
    # 1. Baseline indoor PM2.5 (infiltration + indoor source penalty)
    infiltration_ratio = 0.45 if profile.has_air_purifier else 0.62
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

    # 2. Expected PM2.5 reduction from recommended IAQ interventions
    reduction_pct = 38  # Window sealing + midday-only ventilation + wet dusting
    if profile.has_air_purifier:
        reduction_pct += 24
    elif profile.budget_tier in ("low_budget", "moderate"):
        reduction_pct += 18  # DIY Corsi-Rosenthal / MERV-13 box fan filter

    if profile.cooking_fuel == "biomass_wood":
        reduction_pct += 12  # Switching/exhausting cooking emissions
    if profile.heating_type == "wood_coal_stove":
        reduction_pct += 10

    reduction_pct = min(80, reduction_pct)
    projected_indoor = round(max(5.0, baseline_indoor * (1.0 - reduction_pct / 100.0)), 1)

    # 3. Weekly CO2e savings from commute + home energy swaps (5 workdays/week)
    weekly_km = profile.commute_km_per_day * 5.0
    current_commute_kg = weekly_km * _COMMUTE_KG_PER_KM[profile.commute_mode]

    if profile.commute_mode in ("car", "two_wheeler"):
        # Shift 3 days/week to public transit or carpool, or 2 days remote
        target_rate = _COMMUTE_KG_PER_KM["public_transit"]
        commute_saved_kg = max(0.0, (current_commute_kg - weekly_km * target_rate) * 0.6)
    elif profile.commute_mode == "carpool":
        commute_saved_kg = max(0.0, weekly_km * 0.03)  # Shifting 2 days to transit/remote
    else:
        commute_saved_kg = 0.0

    fuel_saved_kg = 0.0
    if profile.cooking_fuel == "biomass_wood":
        fuel_saved_kg += 14.0
    elif profile.cooking_fuel == "lpg_gas":
        fuel_saved_kg += 2.8  # Pressure cooking + lid-on efficiency / partial induction

    if profile.heating_type == "wood_coal_stove":
        fuel_saved_kg += 22.0
    elif profile.heating_type == "gas_heater":
        fuel_saved_kg += 6.5  # Draft sealing + thermal curtains + 2°C thermostat setback

    weekly_co2e_saved = round(commute_saved_kg + fuel_saved_kg, 1)
    annual_co2e_saved = round(weekly_co2e_saved * 52.0, 1)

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
