"""Data models and contract validation for Member 1 Destination Intelligence."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from typing import Any

ALLOWED_CROWD_LEVELS = ("low", "moderate", "high", "unknown", None)
ALLOWED_INFO_TYPES = ("live", "cached", "historical", "simulated", "estimated")
DEFAULT_CURRENCY = "INR"


class DestinationNotFoundError(LookupError):
    """Raised when a requested destination is not present in the data provider."""


class ValidationError(ValueError):
    """Raised when inputs or destination outputs violate contract expectations."""


def utc_now_iso() -> str:
    """Return current UTC timestamp formatted in ISO 8601."""
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def parse_iso_date(value: str) -> datetime:
    """Parse an ISO 8601 YYYY-MM-DD date string into a datetime object."""
    try:
        return datetime.strptime(value, "%Y-%m-%d")
    except ValueError as exc:
        raise ValidationError(f"Invalid ISO date '{value}'; expected YYYY-MM-DD.") from exc


@dataclass
class DestinationRecord:
    """Contract-aligned destination intelligence record (contracts/destination_schema.json)."""

    name: str
    country: str
    description: str
    suitability_score: float | None
    best_seasons: list[str]
    weather_summary: str | None
    crowd_level: str | None
    attractions: list[dict[str, Any]] = field(default_factory=list)
    restaurants: list[dict[str, Any]] = field(default_factory=list)
    source: str | None = None
    retrieved_at: str | None = None
    # Extended intelligence fields allowed by additionalProperties: true
    information_type: str = "cached"
    currency: str = DEFAULT_CURRENCY
    coordinates: dict[str, float] | None = None
    estimated_daily_budget_inr: dict[str, int] | None = None
    seasonal_analysis: dict[str, Any] = field(default_factory=dict)
    weather_details: dict[str, Any] = field(default_factory=dict)
    crowd_prediction: dict[str, Any] = field(default_factory=dict)
    confidence: str = "medium"
    assumptions: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        """Serialize to a contract-compliant dictionary and validate before returning."""
        payload = asdict(self)
        validate_destination_record(payload)
        return payload


def validate_destination_record(record: dict[str, Any]) -> None:
    """Validate a destination dictionary against contracts/destination_schema.json."""
    if not isinstance(record, dict):
        raise ValidationError("Destination record must be a JSON object.")

    name = record.get("name")
    if not isinstance(name, str) or not name.strip():
        raise ValidationError("Field 'name' is required and must be a non-empty string.")

    for str_field in ("country", "description"):
        if str_field in record and not isinstance(record[str_field], str):
            raise ValidationError(f"Field '{str_field}' must be a string.")

    score = record.get("suitability_score")
    if score is not None:
        if isinstance(score, bool) or not isinstance(score, (int, float)):
            raise ValidationError("Field 'suitability_score' must be a number or null.")
        if not (0 <= float(score) <= 100):
            raise ValidationError("Field 'suitability_score' must be between 0 and 100.")

    best_seasons = record.get("best_seasons", [])
    if not isinstance(best_seasons, list) or not all(isinstance(s, str) for s in best_seasons):
        raise ValidationError("Field 'best_seasons' must be an array of strings.")

    weather_summary = record.get("weather_summary")
    if weather_summary is not None and not isinstance(weather_summary, str):
        raise ValidationError("Field 'weather_summary' must be a string or null.")

    crowd_level = record.get("crowd_level")
    if crowd_level not in ALLOWED_CROWD_LEVELS:
        raise ValidationError(
            f"Field 'crowd_level' must be one of {ALLOWED_CROWD_LEVELS}, got {crowd_level!r}."
        )

    for list_field in ("attractions", "restaurants"):
        items = record.get(list_field, [])
        if not isinstance(items, list) or not all(isinstance(item, dict) for item in items):
            raise ValidationError(f"Field '{list_field}' must be an array of objects.")

    source = record.get("source")
    if source is not None and not isinstance(source, str):
        raise ValidationError("Field 'source' must be a string or null.")

    retrieved_at = record.get("retrieved_at")
    if retrieved_at is not None:
        if not isinstance(retrieved_at, str):
            raise ValidationError("Field 'retrieved_at' must be an ISO 8601 date-time string or null.")
        try:
            datetime.fromisoformat(retrieved_at.replace("Z", "+00:00"))
        except ValueError as exc:
            raise ValidationError(f"Field 'retrieved_at' is not valid ISO 8601 date-time: {retrieved_at}") from exc
