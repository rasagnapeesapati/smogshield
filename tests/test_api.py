"""Integration tests for FastAPI endpoints, security headers, and input validation."""

import unittest
from unittest.mock import AsyncMock, patch
import httpx
from fastapi.testclient import TestClient

from app.main import app
from app.services.aqi_service import clear_aqi_cache
from app.services.gemini_service import clear_advisory_cache


class TestSmogShieldAPI(unittest.TestCase):
    def setUp(self) -> None:
        clear_aqi_cache()
        clear_advisory_cache()
        self.client = TestClient(app)

    def test_root_serves_accessible_html(self) -> None:
        resp = self.client.get("/")
        self.assertEqual(resp.status_code, 200)
        self.assertIn("text/html", resp.headers.get("content-type", ""))
        self.assertIn("Skip to main content", resp.text)

    def test_health_endpoint_and_security_headers(self) -> None:
        resp = self.client.get("/health")
        self.assertEqual(resp.status_code, 200)
        body = resp.json()
        self.assertEqual(body["status"], "ok")
        self.assertIn("gemini_configured", body)
        self.assertEqual(resp.headers.get("X-Content-Type-Options"), "nosniff")
        self.assertEqual(resp.headers.get("X-Frame-Options"), "DENY")

    def test_aqi_endpoint_returns_baseline_on_offline(self) -> None:
        with patch("app.services.aqi_service.httpx.AsyncClient.get", new_callable=AsyncMock) as mock_get:
            mock_get.side_effect = httpx.ConnectError("Offline")
            resp = self.client.get("/api/aqi", params={"city": "Delhi"})
            self.assertEqual(resp.status_code, 200)
            self.assertEqual(resp.json()["source"], "estimated_baseline")

    def test_advise_endpoint_validation_rejects_invalid_inputs(self) -> None:
        self.assertEqual(self.client.post("/api/advise", json={"city": "A"}).status_code, 422)
        self.assertEqual(
            self.client.post("/api/advise", json={"city": "Delhi", "household_size": 0}).status_code,
            422,
        )
        self.assertEqual(
            self.client.post("/api/advise", json={"city": "Delhi", "commute_km_per_day": -5}).status_code,
            422,
        )

    def test_advise_endpoint_returns_structured_plan_and_caches(self) -> None:
        payload = {
            "city": "Delhi",
            "household_size": 4,
            "has_children": True,
            "has_seniors": True,
            "respiratory_sensitivity": False,
            "commute_mode": "car",
            "commute_km_per_day": 18,
            "cooking_fuel": "lpg_gas",
            "heating_type": "electric_space_heater",
            "has_air_purifier": False,
            "budget_tier": "low_budget",
            "lifestyle_notes": "School run at 7:45 AM",
        }
        with patch("app.services.aqi_service.httpx.AsyncClient.get", new_callable=AsyncMock) as mock_get:
            mock_get.side_effect = httpx.ConnectError("Offline test")
            resp1 = self.client.post("/api/advise", json=payload)
            self.assertEqual(resp1.status_code, 200)
            data1 = resp1.json()
            self.assertEqual(len(data1["daily_routine"]), 3)
            self.assertEqual(len(data1["indoor_hacks"]), 3)
            self.assertGreaterEqual(len(data1["sustainable_alternatives"]), 2)
            self.assertFalse(data1["cached"])

            resp2 = self.client.post("/api/advise", json=payload)
            self.assertEqual(resp2.status_code, 200)
            self.assertTrue(resp2.json()["cached"])


if __name__ == "__main__":
    unittest.main()
