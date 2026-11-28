"""Unit tests for bounded TTLCache expiration and eviction."""

import time
import unittest
from unittest.mock import patch

from app.services.cache import TTLCache


class TestTTLCache(unittest.TestCase):
    def test_set_get_and_expiry(self) -> None:
        cache: TTLCache[str] = TTLCache(ttl_seconds=10, max_size=5)
        with patch("app.services.cache.time.time", return_value=1000.0):
            cache.set("k1", "v1")
            self.assertEqual(cache.get("k1"), "v1")

        with patch("app.services.cache.time.time", return_value=1011.0):
            self.assertIsNone(cache.get("k1"))

    def test_max_size_evicts_oldest(self) -> None:
        cache: TTLCache[int] = TTLCache(ttl_seconds=60, max_size=2)
        with patch("app.services.cache.time.time", side_effect=[100.0, 101.0, 102.0, 103.0, 103.0, 103.0]):
            cache.set("a", 1)
            cache.set("b", 2)
            cache.set("c", 3)
            self.assertIsNone(cache.get("a"))
            self.assertEqual(cache.get("b"), 2)
            self.assertEqual(cache.get("c"), 3)


if __name__ == "__main__":
    unittest.main()
