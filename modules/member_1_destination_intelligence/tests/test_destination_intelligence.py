"""Unit and contract tests for Member 1: Destination Intelligence."""

from __future__ import annotations

import io
import json
import sys
import unittest
from contextlib import redirect_stderr, redirect_stdout
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

MODULE_ROOT = Path(__file__).resolve().parent.parent
REPO_ROOT = MODULE_ROOT.parent.parent
if str(MODULE_ROOT) not in sys.path:
    sys.path.insert(0, str(MODULE_ROOT))

from src.cli import main as cli_main
from src.models import DestinationNotFoundError, ValidationError, validate_destination_record
from src.providers import OpenMeteoWeatherAdapter
from src.service import DestinationIntelligenceService


class TestDestinationIntelligence(unittest.TestCase):
    """Test suite for Destination Intelligence service, analyzers, contract, and CLI."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.service = DestinationIntelligenceService()
        schema_path = REPO_ROOT / "contracts" / "destination_schema.json"
        with schema_path.open("r", encoding="utf-8") as handle:
            cls.contract_schema = json.load(handle)

    def _assert_matches_contract(self, record: dict) -> None:
        validate_destination_record(record)
        for req_key in self.contract_schema["required"]:
            self.assertIn(req_key, record)

        props = self.contract_schema["properties"]
        self.assertIsInstance(record["name"], str)
        self.assertIsInstance(record["country"], str)
        self.assertIsInstance(record["description"], str)
        if record["suitability_score"] is not None:
            self.assertGreaterEqual(record["suitability_score"], props["suitability_score"]["minimum"])
            self.assertLessEqual(record["suitability_score"], props["suitability_score"]["maximum"])
        self.assertIsInstance(record["best_seasons"], list)
        self.assertIn(record["crowd_level"], props["crowd_level"]["enum"])
        self.assertIsInstance(record["attractions"], list)
        self.assertIsInstance(record["restaurants"], list)
        if record["retrieved_at"] is not None:
            datetime.fromisoformat(record["retrieved_at"].replace("Z", "+00:00"))

    def test_analyze_destination_peak_vs_off_peak_season(self) -> None:
        goa_dec = self.service.analyze_destination("Goa", start_date="2026-12-10", end_date="2026-12-15")
        goa_jul = self.service.analyze_destination("Goa", start_date="2026-07-10", end_date="2026-07-15")

        self._assert_matches_contract(goa_dec)
        self._assert_matches_contract(goa_jul)
        self.assertGreater(goa_dec["suitability_score"], goa_jul["suitability_score"])
        self.assertEqual(goa_dec["crowd_level"], "high")
        self.assertEqual(goa_jul["crowd_level"], "low")
        self.assertEqual(goa_dec["currency"], "INR")
        self.assertEqual(goa_dec["weather_details"]["information_type"], "historical")

    def test_alias_lookup_resolves_destination(self) -> None:
        record = self.service.analyze_destination("Pink City", start_date="2026-11-10", end_date="2026-11-12")
        self._assert_matches_contract(record)
        self.assertEqual(record["name"], "Jaipur")

        leh = self.service.analyze_destination("Leh", start_date="2026-07-05", end_date="2026-07-10")
        self._assert_matches_contract(leh)
        self.assertEqual(leh["name"], "Leh-Ladakh")

    def test_discover_destinations_ranks_and_filters_by_country(self) -> None:
        results = self.service.discover_destinations(
            start_date="2026-11-10",
            end_date="2026-11-15",
            preferences={"interests": ["heritage", "food"]},
            country="India",
            limit=4,
        )
        self.assertEqual(len(results), 4)
        for item in results:
            self._assert_matches_contract(item)
            self.assertEqual(item["country"], "India")

        scores = [item["suitability_score"] for item in results]
        self.assertEqual(scores, sorted(scores, reverse=True))

    def test_weekend_crowd_uplift(self) -> None:
        # 2026-11-10 is Tuesday; 2026-11-14 is Saturday
        weekday = self.service.analyze_destination("Munnar", start_date="2026-11-10", end_date="2026-11-11")
        weekend = self.service.analyze_destination("Munnar", start_date="2026-11-14", end_date="2026-11-15")
        self.assertFalse(weekday["crowd_prediction"]["weekend_uplift_applied"])
        self.assertTrue(weekend["crowd_prediction"]["weekend_uplift_applied"])
        self.assertGreater(
            weekend["crowd_prediction"]["crowd_index"],
            weekday["crowd_prediction"]["crowd_index"],
        )

    def test_restaurant_dietary_and_budget_filtering(self) -> None:
        record = self.service.analyze_destination(
            "Jaipur",
            start_date="2026-11-10",
            end_date="2026-11-12",
            preferences={"dietary": ["vegan"], "max_meal_cost_for_two_inr": 1000},
        )
        self.assertGreaterEqual(len(record["restaurants"]), 1)
        for rest in record["restaurants"]:
            self.assertIn("vegan", rest["dietary_options"])
            self.assertLessEqual(rest["avg_cost_for_two_inr"], 1000)
            self.assertEqual(rest["currency"], "INR")

    def test_rainy_weather_boosts_indoor_attractions(self) -> None:
        monsoon_goa = self.service.analyze_destination("Goa", start_date="2026-07-10", end_date="2026-07-12")
        self.assertTrue(monsoon_goa["attractions"][0]["indoor"])

    def test_analyze_from_trip_fixture(self) -> None:
        trip_path = MODULE_ROOT / "sample_data" / "sample_trip_request.json"
        with trip_path.open("r", encoding="utf-8") as handle:
            trip_payload = json.load(handle)

        records = self.service.analyze_from_trip(trip_payload)
        self.assertEqual(len(records), 2)
        self.assertEqual([r["name"] for r in records], ["Jaipur", "Goa"])
        for record in records:
            self._assert_matches_contract(record)
            self.assertEqual(record["trip_context"]["trip_id"], "trip-sample-001")
            for rest in record["restaurants"]:
                self.assertIn("vegetarian", rest["dietary_options"])

    def test_non_inr_trip_emits_explicit_currency_warning(self) -> None:
        records = self.service.analyze_from_trip(
            {
                "trip_id": "trip-usd-1",
                "origin": "Tokyo",
                "destinations": ["Kyoto"],
                "start_date": "2026-04-05",
                "end_date": "2026-04-08",
                "currency": "USD",
                "budget": 1200,
            }
        )
        self.assertEqual(len(records), 1)
        self.assertTrue(any("USD" in w for w in records[0]["warnings"]))

    def test_live_weather_adapter_success_and_fallback(self) -> None:
        mock_live = {
            "avg_high_c": 30.2,
            "avg_low_c": 22.1,
            "forecast_precipitation_mm": 0.0,
            "condition": "Clear sky",
            "days_covered": 7,
            "information_type": "live",
            "source": "open-meteo.com forecast API",
            "retrieved_at": "2026-12-09T08:00:00Z",
        }
        with patch.object(OpenMeteoWeatherAdapter, "try_fetch_forecast", return_value=(mock_live, None)):
            live_record = self.service.analyze_destination(
                "Goa", start_date="2026-12-10", end_date="2026-12-12", use_live_weather=True
            )
        self._assert_matches_contract(live_record)
        self.assertEqual(live_record["information_type"], "live")
        self.assertEqual(live_record["weather_details"]["information_type"], "live")
        self.assertIn("open-meteo.com", live_record["source"])

        with patch.object(
            OpenMeteoWeatherAdapter,
            "try_fetch_forecast",
            return_value=(None, "Live weather lookup unavailable (offline); fell back to historical profile."),
        ):
            fallback_record = self.service.analyze_destination(
                "Goa", start_date="2026-12-10", end_date="2026-12-12", use_live_weather=True
            )
        self._assert_matches_contract(fallback_record)
        self.assertEqual(fallback_record["information_type"], "cached")
        self.assertTrue(any("Live weather lookup unavailable" in w for w in fallback_record["warnings"]))

    def test_validation_and_unknown_destination_errors(self) -> None:
        with self.assertRaises(DestinationNotFoundError):
            self.service.analyze_destination("Atlantis")

        with self.assertRaises(ValidationError):
            self.service.analyze_destination("Jaipur", start_date="2026-11-20", end_date="2026-11-10")

        with self.assertRaises(ValidationError):
            self.service.analyze_destination("Jaipur", start_date="10-11-2026")

        with self.assertRaises(ValidationError):
            validate_destination_record({"name": "Test", "suitability_score": 150})

    def test_cli_modes_and_error_exit_code(self) -> None:
        stdout_buf = io.StringIO()
        with redirect_stdout(stdout_buf):
            code = cli_main(["--destination", "Jaipur", "--start-date", "2026-11-10", "--end-date", "2026-11-12"])
        self.assertEqual(code, 0)
        parsed = json.loads(stdout_buf.getvalue())
        self._assert_matches_contract(parsed)

        discover_buf = io.StringIO()
        with redirect_stdout(discover_buf):
            code2 = cli_main(["--discover", "--limit", "2", "--compact"])
        self.assertEqual(code2, 0)
        discovered = json.loads(discover_buf.getvalue())
        self.assertEqual(len(discovered), 2)

        err_buf = io.StringIO()
        with redirect_stderr(err_buf):
            err_code = cli_main(["--destination", "NonExistentPlace"])
        self.assertEqual(err_code, 1)
        self.assertEqual(json.loads(err_buf.getvalue())["status"], "error")


if __name__ == "__main__":
    unittest.main()
