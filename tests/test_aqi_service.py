"""Unit tests for AQI classification, fallback logic, and caching."""

import asyncio
import unittest
from unittest.mock import AsyncMock, patch
import httpx

from app.services.aqi_service import classify_aqi, clear_aqi_cache, fetch_city_aqi


class TestAQIService(unittest.TestCase):
    def setUp(self) -> None:
        clear_aqi_cache()

    def test_classify_aqi_tiers(self) -> None:
        self.assertEqual(classify_aqi(35), ("Good", "low"))
        self.assertEqual(classify_aqi(85), ("Moderate", "moderate"))
        self.assertEqual(classify_aqi(135), ("Unhealthy for Sensitive Groups", "high"))
        self.assertEqual(classify_aqi(250), ("Very Unhealthy", "very_high"))
        self.assertEqual(classify_aqi(340), ("Hazardous", "severe"))

    def test_fetch_city_aqi_falls_back_gracefully_on_network_error(self) -> None:
        with patch("app.services.aqi_service.httpx.AsyncClient.get", new_callable=AsyncMock) as mock_get:
            mock_get.side_effect = httpx.ConnectError("Network unreachable")
            info = asyncio.run(fetch_city_aqi("Delhi"))

            self.assertEqual(info.source, "estimated_baseline")
            self.assertEqual(info.resolved_location, "Delhi, India")
            self.assertGreater(info.us_aqi, 200)

            # Second call should hit cache without invoking httpx again
            cached_info = asyncio.run(fetch_city_aqi("delhi"))
            self.assertEqual(cached_info.us_aqi, info.us_aqi)
            self.assertEqual(mock_get.call_count, 1)


if __name__ == "__main__":
    unittest.main()
