"""Unit tests for Gemini advisory service, JSON parsing recovery, and caching."""

import asyncio
import json
import unittest
from unittest.mock import patch

from app.models import AQIInfo, HouseholdProfile
from app.services.gemini_service import clear_advisory_cache, generate_advisory
from app.services.impact_calculator import calculate_household_impact


class TestGeminiService(unittest.TestCase):
    def setUp(self) -> None:
        clear_advisory_cache()
        self.profile = HouseholdProfile(
            city="Delhi",
            household_size=4,
            has_children=True,
            commute_mode="car",
            commute_km_per_day=18.0,
        )
        self.aqi = AQIInfo(
            city="Delhi",
            resolved_location="Delhi, India",
            us_aqi=310,
            pm25_ug_m3=170.0,
            pm10_ug_m3=250.0,
            category="Hazardous",
            risk_level="severe",
            source="estimated_baseline",
        )
        self.impact = calculate_household_impact(self.profile, self.aqi)

    def test_live_gemini_json_response_and_cache(self) -> None:
        fake_payload = {
            "headline": "Hazardous smog in Delhi: seal bedrooms and filter air.",
            "risk_summary": "PM2.5 is 170 ug/m3; children should stay indoors during morning peaks.",
            "daily_routine": [
                {"time_window": "06:00 - 10:00", "action": "Stay indoors", "why_it_helps": "Peak inversion"},
                {"time_window": "13:00 - 15:00", "action": "Brief vent", "why_it_helps": "Dispersion"},
                {"time_window": "18:00 - 22:00", "action": "Close windows", "why_it_helps": "Evening spike"},
            ],
            "indoor_hacks": [
                {"title": "DIY Box Fan", "steps": "Attach MERV-13", "cost_tier": "Low", "estimated_pm25_drop_pct": 38},
                {"title": "Wet Mop", "steps": "Damp cloth daily", "cost_tier": "Zero", "estimated_pm25_drop_pct": 15},
                {"title": "Door Seal", "steps": "Block gaps", "cost_tier": "Zero", "estimated_pm25_drop_pct": 20},
            ],
            "sustainable_alternatives": [
                {
                    "current_habit": "Car commute",
                    "sustainable_swap": "Metro 3 days/week",
                    "direct_impact": "Cuts tailpipe PM2.5",
                    "co2e_saved_kg_per_week": 10.2,
                },
                {
                    "current_habit": "Open pan cooking",
                    "sustainable_swap": "Lid-on pressure cooking",
                    "direct_impact": "Reduces indoor NO2",
                    "co2e_saved_kg_per_week": 2.8,
                },
            ],
            "community_action": "Coordinate school carpools.",
        }

        with (
            patch("app.services.gemini_service.settings") as mock_settings,
            patch("app.services.gemini_service._call_gemini_sync", return_value=fake_payload) as mock_call,
        ):
            mock_settings.has_gemini_key = True
            mock_settings.cache_ttl_seconds = 900

            res1 = asyncio.run(generate_advisory(self.profile, self.aqi, self.impact))
            self.assertEqual(res1.generation_mode, "gemini_live")
            self.assertFalse(res1.cached)
            self.assertEqual(mock_call.call_count, 1)

            res2 = asyncio.run(generate_advisory(self.profile, self.aqi, self.impact))
            self.assertTrue(res2.cached)
            self.assertEqual(mock_call.call_count, 1)

    def test_invalid_gemini_json_recovers_to_fallback(self) -> None:
        with (
            patch("app.services.gemini_service.settings") as mock_settings,
            patch(
                "app.services.gemini_service._call_gemini_sync",
                side_effect=json.JSONDecodeError("bad json", "", 0),
            ),
        ):
            mock_settings.has_gemini_key = True
            mock_settings.cache_ttl_seconds = 900

            res = asyncio.run(generate_advisory(self.profile, self.aqi, self.impact))
            self.assertEqual(res.generation_mode, "deterministic_fallback")
            self.assertEqual(len(res.daily_routine), 3)


if __name__ == "__main__":
    unittest.main()
