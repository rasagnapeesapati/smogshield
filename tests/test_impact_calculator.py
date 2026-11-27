"""Unit tests for deterministic household PM2.5 and CO2e impact calculations."""

import unittest

from app.models import AQIInfo, HouseholdProfile
from app.services.impact_calculator import calculate_household_impact


class TestImpactCalculator(unittest.TestCase):
    def setUp(self) -> None:
        self.severe_aqi = AQIInfo(
            city="Delhi",
            resolved_location="Delhi, India",
            us_aqi=318,
            pm25_ug_m3=178.0,
            pm10_ug_m3=265.0,
            category="Hazardous",
            risk_level="severe",
            source="estimated_baseline",
        )

    def test_high_emission_household_gets_measurable_reduction(self) -> None:
        profile = HouseholdProfile(
            city="Delhi",
            household_size=4,
            has_children=True,
            commute_mode="car",
            commute_km_per_day=20.0,
            cooking_fuel="biomass_wood",
            heating_type="wood_coal_stove",
            has_air_purifier=False,
            budget_tier="low_budget",
        )
        impact = calculate_household_impact(profile, self.severe_aqi)

        self.assertGreater(impact.baseline_indoor_pm25, impact.projected_indoor_pm25)
        self.assertGreaterEqual(impact.pm25_exposure_reduction_pct, 60)
        self.assertGreater(impact.weekly_co2e_saved_kg, 30.0)
        self.assertAlmostEqual(impact.annual_co2e_saved_kg, round(impact.weekly_co2e_saved_kg * 52.0, 1))

    def test_remote_clean_household_has_lower_baseline_and_safe_floor(self) -> None:
        profile = HouseholdProfile(
            city="London",
            household_size=1,
            commute_mode="remote",
            commute_km_per_day=0.0,
            cooking_fuel="electric_induction",
            heating_type="electric_space_heater",
            has_air_purifier=True,
            budget_tier="moderate",
        )
        mild_aqi = AQIInfo(
            city="London",
            resolved_location="London, United Kingdom",
            us_aqi=42,
            pm25_ug_m3=10.0,
            pm10_ug_m3=18.0,
            category="Good",
            risk_level="low",
            source="estimated_baseline",
        )
        impact = calculate_household_impact(profile, mild_aqi)

        self.assertGreaterEqual(impact.projected_indoor_pm25, 5.0)
        self.assertEqual(impact.weekly_co2e_saved_kg, 0.0)


if __name__ == "__main__":
    unittest.main()
