"""High-level Destination Intelligence orchestration service."""

from __future__ import annotations

from typing import Any

from .analyzers import (
    analyze_seasonality,
    analyze_weather,
    discover_attractions,
    estimate_crowds,
    recommend_restaurants,
    resolve_travel_months,
)
from .models import (
    DEFAULT_CURRENCY,
    DestinationRecord,
    ValidationError,
    parse_iso_date,
    utc_now_iso,
)
from .providers import (
    DestinationDataProvider,
    LocalMockDestinationProvider,
    OpenMeteoWeatherAdapter,
)


class DestinationIntelligenceService:
    """Independent service producing contract-compliant destination intelligence records."""

    def __init__(
        self,
        provider: DestinationDataProvider | None = None,
        weather_adapter: OpenMeteoWeatherAdapter | None = None,
    ) -> None:
        self.provider = provider or LocalMockDestinationProvider()
        self.weather_adapter = weather_adapter or OpenMeteoWeatherAdapter()

    def _build_record(
        self,
        raw_dest: dict[str, Any],
        months: list[int],
        includes_weekend: bool,
        preferences: dict[str, Any] | None = None,
        use_live_weather: bool = False,
        max_attractions: int = 10,
        max_restaurants: int = 10,
    ) -> dict[str, Any]:
        warnings: list[str] = []
        live_weather: dict[str, Any] | None = None
        coords = raw_dest.get("coordinates")

        if use_live_weather and coords:
            live_weather, warn = self.weather_adapter.try_fetch_forecast(
                coords["lat"], coords["lon"]
            )
            if warn:
                warnings.append(warn)
        elif use_live_weather and not coords:
            warnings.append("Missing coordinates for live weather lookup; using historical profile.")

        weather_summary, weather_details = analyze_weather(raw_dest, months, live_weather=live_weather)
        crowd_level, crowd_prediction = estimate_crowds(
            raw_dest, months, includes_weekend=includes_weekend
        )
        suitability_score, seasonal_analysis = analyze_seasonality(
            raw_dest,
            months,
            weather_details=weather_details,
            crowd_prediction=crowd_prediction,
            preferences=preferences,
        )
        attractions = discover_attractions(
            raw_dest,
            preferences=preferences,
            weather_details=weather_details,
            limit=max_attractions,
        )
        restaurants = recommend_restaurants(
            raw_dest,
            preferences=preferences,
            limit=max_restaurants,
        )

        info_type = "live" if live_weather else raw_dest.get("information_type", "cached")
        source = (
            f"{raw_dest.get('source', 'local_catalog')} + {live_weather['source']}"
            if live_weather
            else raw_dest.get("source", "travelwise_curated_local_catalog")
        )
        retrieved_at = (
            live_weather["retrieved_at"]
            if live_weather
            else raw_dest.get("retrieved_at") or utc_now_iso()
        )
        confidence = "high" if live_weather else raw_dest.get("confidence", "medium")

        assumptions = [
            "Suitability score blends seasonal fit, weather comfort, estimated crowds, and stated preferences.",
            "All prices and budget estimates are expressed in INR unless otherwise noted.",
            "Crowd levels are estimated from monthly seasonality baselines with weekend travel uplift.",
        ]
        if not live_weather:
            assumptions.append("Weather figures reflect historical monthly climate normals (not live forecast).")

        record = DestinationRecord(
            name=raw_dest["name"],
            country=raw_dest.get("country", ""),
            description=raw_dest.get("description", ""),
            suitability_score=suitability_score,
            best_seasons=list(raw_dest.get("best_seasons", [])),
            weather_summary=weather_summary,
            crowd_level=crowd_level,
            attractions=attractions,
            restaurants=restaurants,
            source=source,
            retrieved_at=retrieved_at,
            information_type=info_type,
            currency=DEFAULT_CURRENCY,
            coordinates=coords,
            estimated_daily_budget_inr=raw_dest.get("estimated_daily_budget_inr"),
            seasonal_analysis=seasonal_analysis,
            weather_details=weather_details,
            crowd_prediction=crowd_prediction,
            confidence=confidence,
            assumptions=assumptions,
            warnings=warnings,
        )
        return record.to_dict()

    def analyze_destination(
        self,
        destination_name: str,
        start_date: str | None = None,
        end_date: str | None = None,
        preferences: dict[str, Any] | None = None,
        use_live_weather: bool = False,
        max_attractions: int = 10,
        max_restaurants: int = 10,
    ) -> dict[str, Any]:
        """Return full destination intelligence for a single named destination."""
        months, includes_weekend = resolve_travel_months(start_date, end_date)
        raw_dest = self.provider.get_destination(destination_name)
        return self._build_record(
            raw_dest=raw_dest,
            months=months,
            includes_weekend=includes_weekend,
            preferences=preferences,
            use_live_weather=use_live_weather,
            max_attractions=max_attractions,
            max_restaurants=max_restaurants,
        )

    def discover_destinations(
        self,
        start_date: str | None = None,
        end_date: str | None = None,
        preferences: dict[str, Any] | None = None,
        country: str | None = None,
        use_live_weather: bool = False,
        limit: int = 5,
        max_attractions: int = 5,
        max_restaurants: int = 5,
    ) -> list[dict[str, Any]]:
        """Discover and rank destinations matching travel dates, country, and preferences."""
        if limit < 1:
            raise ValidationError("limit must be at least 1.")

        months, includes_weekend = resolve_travel_months(start_date, end_date)
        candidates = self.provider.list_destinations()

        if country:
            country_norm = country.strip().lower()
            candidates = [
                d for d in candidates if d.get("country", "").strip().lower() == country_norm
            ]

        records = [
            self._build_record(
                raw_dest=dest,
                months=months,
                includes_weekend=includes_weekend,
                preferences=preferences,
                use_live_weather=use_live_weather,
                max_attractions=max_attractions,
                max_restaurants=max_restaurants,
            )
            for dest in candidates
        ]
        records.sort(key=lambda r: (-(r["suitability_score"] or 0.0), r["name"]))
        return records[:limit]

    def analyze_from_trip(
        self,
        trip_payload: dict[str, Any],
        use_live_weather: bool = False,
    ) -> list[dict[str, Any]]:
        """Analyze all destinations specified in a contracts/trip_schema.json-compatible payload."""
        if not isinstance(trip_payload, dict):
            raise ValidationError("Trip payload must be a JSON object.")

        destinations = trip_payload.get("destinations")
        if not isinstance(destinations, list) or not destinations:
            raise ValidationError("Trip payload must include a non-empty 'destinations' list.")

        start_date = trip_payload.get("start_date")
        end_date = trip_payload.get("end_date")
        if not start_date or not end_date:
            raise ValidationError("Trip payload must include 'start_date' and 'end_date'.")

        start_dt = parse_iso_date(start_date)
        end_dt = parse_iso_date(end_date)
        if end_dt < start_dt:
            raise ValidationError("Trip 'end_date' cannot be earlier than 'start_date'.")

        trip_days = max(1, (end_dt - start_dt).days + 1)
        travellers = int(trip_payload.get("traveller_count", 1) or 1)
        currency = str(trip_payload.get("currency", DEFAULT_CURRENCY) or DEFAULT_CURRENCY).upper()
        preferences = dict(trip_payload.get("preferences") or {})

        budget = trip_payload.get("budget")
        if budget is not None and currency == DEFAULT_CURRENCY and "daily_budget_inr" not in preferences:
            preferences["daily_budget_inr"] = round(float(budget) / (trip_days * max(1, travellers)), 2)

        results: list[dict[str, Any]] = []
        for dest_name in destinations:
            record = self.analyze_destination(
                destination_name=str(dest_name),
                start_date=start_date,
                end_date=end_date,
                preferences=preferences,
                use_live_weather=use_live_weather,
            )
            if currency != DEFAULT_CURRENCY:
                record["warnings"].append(
                    f"Trip currency is {currency}; destination budget estimates remain in INR."
                )
            record["trip_context"] = {
                "trip_id": trip_payload.get("trip_id"),
                "origin": trip_payload.get("origin"),
                "trip_days": trip_days,
                "traveller_count": travellers,
                "requested_currency": currency,
            }
            results.append(record)
        return results
