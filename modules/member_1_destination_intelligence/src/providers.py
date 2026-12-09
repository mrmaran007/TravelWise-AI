"""Data providers and external adapters for Destination Intelligence."""

from __future__ import annotations

import json
import os
import urllib.error
import urllib.parse
import urllib.request
from abc import ABC, abstractmethod
from pathlib import Path
from typing import Any

from .models import DestinationNotFoundError, utc_now_iso

DEFAULT_SAMPLE_DATA_PATH = Path(__file__).resolve().parent.parent / "sample_data" / "destinations.json"

WMO_WEATHER_CODES: dict[int, str] = {
    0: "Clear sky",
    1: "Mainly clear",
    2: "Partly cloudy",
    3: "Overcast",
    45: "Foggy",
    48: "Depositing rime fog",
    51: "Light drizzle",
    53: "Moderate drizzle",
    55: "Dense drizzle",
    61: "Slight rain",
    63: "Moderate rain",
    65: "Heavy rain",
    71: "Slight snow",
    73: "Moderate snow",
    75: "Heavy snow",
    80: "Rain showers",
    81: "Moderate rain showers",
    82: "Violent rain showers",
    95: "Thunderstorm",
}


class DestinationDataProvider(ABC):
    """Abstract provider for raw destination catalog and weather lookup."""

    @abstractmethod
    def list_destinations(self) -> list[dict[str, Any]]:
        """Return all available raw destination profiles."""

    @abstractmethod
    def get_destination(self, name: str) -> dict[str, Any]:
        """Return raw profile for a named destination or raise DestinationNotFoundError."""


class LocalMockDestinationProvider(DestinationDataProvider):
    """Loads curated local sample/cached destination profiles from JSON."""

    def __init__(self, data_path: str | Path | None = None) -> None:
        self.data_path = Path(data_path) if data_path else DEFAULT_SAMPLE_DATA_PATH
        self._catalog_meta: dict[str, Any] = {}
        self._destinations: list[dict[str, Any]] = []
        self._load()

    def _load(self) -> None:
        with self.data_path.open("r", encoding="utf-8") as handle:
            raw = json.load(handle)
        self._catalog_meta = raw.get("metadata", {})
        self._destinations = raw.get("destinations", [])

    @property
    def catalog_metadata(self) -> dict[str, Any]:
        """Return dataset-level provenance metadata."""
        return dict(self._catalog_meta)

    def list_destinations(self) -> list[dict[str, Any]]:
        """Return shallow copies of all destinations in the local catalog."""
        return [dict(item) for item in self._destinations]

    def get_destination(self, name: str) -> dict[str, Any]:
        """Find a destination by exact name, alias, or substring match."""
        query = (name or "").strip().lower()
        if not query:
            raise DestinationNotFoundError("Destination name must not be empty.")

        for dest in self._destinations:
            if dest["name"].lower() == query:
                return dict(dest)
            aliases = [a.lower() for a in dest.get("aliases", [])]
            if query in aliases:
                return dict(dest)

        for dest in self._destinations:
            if query in dest["name"].lower():
                return dict(dest)

        available = ", ".join(d["name"] for d in self._destinations)
        raise DestinationNotFoundError(
            f"Destination '{name}' not found in local catalog. Available: {available}"
        )


class OpenMeteoWeatherAdapter:
    """Optional live weather adapter using the public Open-Meteo API (no API key required)."""

    BASE_URL = "https://api.open-meteo.com/v1/forecast"

    def __init__(self, timeout_seconds: float | None = None) -> None:
        env_timeout = os.getenv("WEATHER_TIMEOUT_SECONDS", "5")
        self.timeout_seconds = timeout_seconds if timeout_seconds is not None else float(env_timeout)

    def fetch_forecast(self, latitude: float, longitude: float) -> dict[str, Any]:
        """Fetch 7-day daily weather forecast from Open-Meteo."""
        params = urllib.parse.urlencode(
            {
                "latitude": f"{latitude:.4f}",
                "longitude": f"{longitude:.4f}",
                "daily": "temperature_2m_max,temperature_2m_min,precipitation_sum,weathercode",
                "timezone": "auto",
            }
        )
        url = f"{self.BASE_URL}?{params}"
        req = urllib.request.Request(url, headers={"User-Agent": "TravelWiseAI-Member1/1.0"})
        with urllib.request.urlopen(req, timeout=self.timeout_seconds) as resp:
            payload = json.loads(resp.read().decode("utf-8"))

        daily = payload.get("daily", {})
        max_temps = daily.get("temperature_2m_max", [])
        min_temps = daily.get("temperature_2m_min", [])
        precip = daily.get("precipitation_sum", [])
        codes = daily.get("weathercode", [])

        if not max_temps or not min_temps:
            raise ValueError("Open-Meteo response missing daily temperature arrays.")

        avg_high = round(sum(max_temps) / len(max_temps), 1)
        avg_low = round(sum(min_temps) / len(min_temps), 1)
        total_precip = round(sum(precip), 1) if precip else 0.0
        dominant_code = int(codes[0]) if codes else 0
        condition = WMO_WEATHER_CODES.get(dominant_code, "Variable conditions")

        return {
            "avg_high_c": avg_high,
            "avg_low_c": avg_low,
            "forecast_precipitation_mm": total_precip,
            "condition": condition,
            "days_covered": len(max_temps),
            "information_type": "live",
            "source": "open-meteo.com forecast API",
            "retrieved_at": utc_now_iso(),
        }

    def try_fetch_forecast(self, latitude: float, longitude: float) -> tuple[dict[str, Any] | None, str | None]:
        """Attempt live weather fetch, returning (data, warning) without raising on network errors."""
        try:
            return self.fetch_forecast(latitude, longitude), None
        except (urllib.error.URLError, TimeoutError, ValueError, json.JSONDecodeError) as exc:
            return None, f"Live weather lookup unavailable ({exc}); fell back to historical profile."
