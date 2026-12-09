"""Domain intelligence analyzers for seasonality, weather, crowds, attractions, and restaurants."""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any

from .models import DEFAULT_CURRENCY, ValidationError, parse_iso_date, utc_now_iso

MONTH_NAMES = (
    "January",
    "February",
    "March",
    "April",
    "May",
    "June",
    "July",
    "August",
    "September",
    "October",
    "November",
    "December",
)

CROWD_LEVEL_ORDER = ("low", "moderate", "high")


def resolve_travel_months(start_date: str | None, end_date: str | None) -> tuple[list[int], bool]:
    """Return unique 1-based month numbers covered by dates and whether any weekend falls in range."""
    if start_date and end_date:
        start_dt = parse_iso_date(start_date)
        end_dt = parse_iso_date(end_date)
        if end_dt < start_dt:
            raise ValidationError(f"end_date ({end_date}) cannot be earlier than start_date ({start_date}).")
    elif start_date:
        start_dt = parse_iso_date(start_date)
        end_dt = start_dt
    elif end_date:
        end_dt = parse_iso_date(end_date)
        start_dt = end_dt
    else:
        now = datetime.now()
        return [now.month], False

    months: list[int] = []
    includes_weekend = False
    cursor = start_dt
    # Cap iteration at 366 days so extreme inputs stay bounded while covering full annual cycle.
    for _ in range(366):
        if cursor.month not in months:
            months.append(cursor.month)
        if cursor.weekday() >= 4:  # Fri/Sat/Sun travel surge
            includes_weekend = True
        if cursor >= end_dt:
            break
        cursor += timedelta(days=1)

    return months, includes_weekend


def analyze_weather(
    raw_dest: dict[str, Any],
    months: list[int],
    live_weather: dict[str, Any] | None = None,
) -> tuple[str, dict[str, Any]]:
    """Compute weather summary and structured weather intelligence."""
    monthly_profiles: dict[str, dict[str, Any]] = raw_dest.get("monthly_profiles", {})
    selected = [monthly_profiles[str(m)] for m in months if str(m) in monthly_profiles]

    if not selected:
        return (
            "Weather data unavailable for the selected period.",
            {
                "information_type": "estimated",
                "source": raw_dest.get("source", "local_catalog"),
                "retrieved_at": utc_now_iso(),
            },
        )

    avg_high = round(sum(p["avg_high_c"] for p in selected) / len(selected), 1)
    avg_low = round(sum(p["avg_low_c"] for p in selected) / len(selected), 1)
    avg_rain = round(sum(p["rainfall_mm"] for p in selected) / len(selected), 1)
    avg_humidity = round(sum(p["humidity_pct"] for p in selected) / len(selected))
    conditions = list(dict.fromkeys(p["condition"] for p in selected))
    month_label = ", ".join(MONTH_NAMES[m - 1] for m in months)

    advisories: list[str] = []
    if avg_rain >= 180:
        advisories.append("Heavy rainfall expected; prioritize indoor attractions and carry waterproof gear.")
    elif avg_rain >= 70:
        advisories.append("Periodic showers possible; keep flexible outdoor slots.")
    if avg_high >= 36:
        advisories.append("High daytime heat; plan outdoor sightseeing early morning or evening.")
    if avg_low <= 5:
        advisories.append("Cold temperatures; pack thermal layers and check road/pass closures.")
    if not advisories:
        advisories.append("Generally comfortable sightseeing weather.")

    if live_weather:
        summary = (
            f"Live {live_weather['days_covered']}-day forecast: {live_weather['condition']}, "
            f"{live_weather['avg_low_c']}–{live_weather['avg_high_c']}°C, "
            f"~{live_weather['forecast_precipitation_mm']} mm rain; "
            f"historical ({month_label}) averages {avg_low}–{avg_high}°C."
        )
        details = {
            "month_scope": [MONTH_NAMES[m - 1] for m in months],
            "avg_high_c": live_weather["avg_high_c"],
            "avg_low_c": live_weather["avg_low_c"],
            "historical_avg_high_c": avg_high,
            "historical_avg_low_c": avg_low,
            "historical_monthly_rainfall_mm": avg_rain,
            "forecast_precipitation_mm": live_weather["forecast_precipitation_mm"],
            "humidity_pct": avg_humidity,
            "condition": live_weather["condition"],
            "advisory": " ".join(advisories),
            "information_type": "live",
            "source": live_weather["source"],
            "retrieved_at": live_weather["retrieved_at"],
        }
        return summary, details

    summary = (
        f"Historical {month_label}: {', '.join(conditions)}, "
        f"{avg_low}–{avg_high}°C, ~{avg_rain} mm monthly rainfall, {avg_humidity}% humidity."
    )
    details = {
        "month_scope": [MONTH_NAMES[m - 1] for m in months],
        "avg_high_c": avg_high,
        "avg_low_c": avg_low,
        "rainfall_mm": avg_rain,
        "humidity_pct": avg_humidity,
        "conditions": conditions,
        "advisory": " ".join(advisories),
        "information_type": "historical",
        "source": raw_dest.get("weather_source", raw_dest.get("source", "local_historical_climate_catalog")),
        "retrieved_at": raw_dest.get("retrieved_at") or utc_now_iso(),
    }
    return summary, details


def estimate_crowds(
    raw_dest: dict[str, Any],
    months: list[int],
    includes_weekend: bool = False,
) -> tuple[str, dict[str, Any]]:
    """Estimate crowd_level ('low' | 'moderate' | 'high' | 'unknown') and detailed forecast."""
    monthly_profiles: dict[str, dict[str, Any]] = raw_dest.get("monthly_profiles", {})
    selected = [monthly_profiles[str(m)] for m in months if str(m) in monthly_profiles]

    if not selected:
        return "unknown", {
            "crowd_index": None,
            "information_type": "estimated",
            "notes": "Insufficient monthly crowd baseline.",
        }

    base_index = sum(p["crowd_index"] for p in selected) / len(selected)
    weekend_uplift = 8.0 if includes_weekend else 0.0
    adjusted_index = min(100, round(base_index + weekend_uplift))

    if adjusted_index >= 70:
        level = "high"
        tip = "Book popular monuments and restaurants in advance; visit major sights before 08:30."
    elif adjusted_index >= 40:
        level = "moderate"
        tip = "Balanced footfall; midday queues are manageable on weekdays."
    else:
        level = "low"
        tip = "Quiet travel window with minimal queues and flexible local availability."

    prediction = {
        "crowd_index": adjusted_index,
        "base_monthly_index": round(base_index),
        "weekend_uplift_applied": includes_weekend,
        "quietest_visit_window": "06:30–09:00 local time",
        "tip": tip,
        "information_type": "estimated",
        "source": raw_dest.get("crowd_source", "historical_seasonality_model"),
    }
    return level, prediction


def analyze_seasonality(
    raw_dest: dict[str, Any],
    months: list[int],
    weather_details: dict[str, Any],
    crowd_prediction: dict[str, Any],
    preferences: dict[str, Any] | None = None,
) -> tuple[float, dict[str, Any]]:
    """Calculate overall suitability_score (0–100) and seasonal breakdown."""
    monthly_profiles: dict[str, dict[str, Any]] = raw_dest.get("monthly_profiles", {})
    selected = [monthly_profiles[str(m)] for m in months if str(m) in monthly_profiles]

    # 1. Seasonal calendar alignment (0..40)
    season_scores = {"peak": 38.0, "shoulder": 33.0, "off-peak": 14.0}
    if selected:
        season_labels = [p.get("season", "shoulder") for p in selected]
        season_points = sum(season_scores.get(lbl, 25.0) for lbl in season_labels) / len(season_labels)
        dominant_season = max(set(season_labels), key=season_labels.count)
    else:
        season_points = 25.0
        dominant_season = "unknown"

    # 2. Weather comfort score (0..30)
    avg_high = weather_details.get("avg_high_c", 25.0)
    avg_low = weather_details.get("avg_low_c", 15.0)
    rainfall = weather_details.get(
        "historical_monthly_rainfall_mm",
        weather_details.get("rainfall_mm", 40.0),
    )

    temp_mid = (avg_high + avg_low) / 2.0
    if 16 <= temp_mid <= 28:
        temp_points = 20.0
    elif 10 <= temp_mid < 16 or 28 < temp_mid <= 33:
        temp_points = 14.0
    elif 4 <= temp_mid < 10 or 33 < temp_mid <= 37:
        temp_points = 8.0
    else:
        temp_points = 3.0

    if rainfall <= 40:
        rain_points = 10.0
    elif rainfall <= 120:
        rain_points = 6.0
    elif rainfall <= 220:
        rain_points = 3.0
    else:
        rain_points = 1.0

    weather_points = temp_points + rain_points

    # 3. Crowd comfort score (0..15) — moderate/low crowds score higher than extreme congestion
    crowd_idx = crowd_prediction.get("crowd_index")
    if crowd_idx is None:
        crowd_points = 9.0
    elif crowd_idx <= 45:
        crowd_points = 15.0
    elif crowd_idx <= 70:
        crowd_points = 11.0
    else:
        crowd_points = 6.0

    # 4. Preference alignment score (0..15)
    pref_points = 11.0
    matched_tags: list[str] = []
    if preferences:
        desired_interests = {
            str(item).strip().lower()
            for item in (preferences.get("interests") or [])
            if str(item).strip()
        }
        dest_tags = {str(t).lower() for t in raw_dest.get("tags", [])}
        if desired_interests:
            overlap = sorted(desired_interests & dest_tags)
            matched_tags = overlap
            ratio = len(overlap) / len(desired_interests)
            pref_points = round(3.0 + 12.0 * ratio, 1)

        budget_inr = preferences.get("daily_budget_inr")
        avg_daily = (raw_dest.get("estimated_daily_budget_inr") or {}).get("midrange")
        if budget_inr is not None and avg_daily is not None and budget_inr < avg_daily * 0.7:
            pref_points = max(0.0, pref_points - 4.0)

    total = round(min(100.0, max(0.0, season_points + weather_points + crowd_points + pref_points)), 1)
    breakdown = {
        "season_classification": dominant_season,
        "selected_months": [MONTH_NAMES[m - 1] for m in months],
        "score_breakdown": {
            "season_alignment": round(season_points, 1),
            "weather_comfort": round(weather_points, 1),
            "crowd_comfort": round(crowd_points, 1),
            "preference_match": round(pref_points, 1),
        },
        "matched_interests": matched_tags,
        "information_type": "estimated",
    }
    return total, breakdown


def discover_attractions(
    raw_dest: dict[str, Any],
    preferences: dict[str, Any] | None = None,
    weather_details: dict[str, Any] | None = None,
    limit: int = 10,
) -> list[dict[str, Any]]:
    """Rank and filter tourist attractions by interests, entry fee, and weather fit."""
    interests = {
        str(item).strip().lower()
        for item in ((preferences or {}).get("interests") or [])
        if str(item).strip()
    }
    max_fee = (preferences or {}).get("max_attraction_fee_inr")
    rain_mm = (weather_details or {}).get(
        "historical_monthly_rainfall_mm",
        (weather_details or {}).get("rainfall_mm", 0.0),
    )
    rainy = rain_mm >= 140

    scored: list[tuple[float, dict[str, Any]]] = []
    for item in raw_dest.get("attractions", []):
        entry_fee = item.get("entry_fee_inr", 0)
        if max_fee is not None and entry_fee > max_fee:
            continue

        score = float(item.get("rating", 4.0)) * 10.0
        category = str(item.get("category", "")).lower()
        tags = {str(t).lower() for t in item.get("tags", [])}
        if interests and (category in interests or bool(interests & tags)):
            score += 18.0
        if rainy and item.get("indoor", False):
            score += 8.0
        elif rainy and not item.get("indoor", False):
            score -= 5.0

        enriched = {
            "name": item["name"],
            "category": item.get("category", "sightseeing"),
            "description": item.get("description", ""),
            "rating": item.get("rating"),
            "estimated_duration_hours": item.get("estimated_duration_hours"),
            "entry_fee_inr": entry_fee,
            "currency": item.get("currency", DEFAULT_CURRENCY),
            "indoor": bool(item.get("indoor", False)),
            "best_time_of_day": item.get("best_time_of_day", "morning"),
            "tags": item.get("tags", []),
            "information_type": "cached",
        }
        scored.append((score, enriched))

    scored.sort(key=lambda pair: (-pair[0], pair[1]["name"]))
    return [entry for _, entry in scored[:limit]]


def recommend_restaurants(
    raw_dest: dict[str, Any],
    preferences: dict[str, Any] | None = None,
    limit: int = 10,
) -> list[dict[str, Any]]:
    """Filter and rank restaurant recommendations by dietary needs, cuisine, and budget."""
    prefs = preferences or {}
    dietary = {str(d).strip().lower() for d in (prefs.get("dietary") or []) if str(d).strip()}
    cuisines = {str(c).strip().lower() for c in (prefs.get("cuisines") or []) if str(c).strip()}
    max_cost = prefs.get("max_meal_cost_for_two_inr")

    scored: list[tuple[float, dict[str, Any]]] = []
    for item in raw_dest.get("restaurants", []):
        cost_for_two = item.get("avg_cost_for_two_inr", 0)
        if max_cost is not None and cost_for_two > max_cost:
            continue

        supported_dietary = {str(d).lower() for d in item.get("dietary_options", [])}
        if dietary and not dietary.issubset(supported_dietary):
            continue

        score = float(item.get("rating", 4.0)) * 10.0
        item_cuisines = {str(c).lower() for c in item.get("cuisine", [])}
        if cuisines and (cuisines & item_cuisines):
            score += 15.0

        enriched = {
            "name": item["name"],
            "cuisine": item.get("cuisine", []),
            "neighborhood": item.get("neighborhood", ""),
            "price_tier": item.get("price_tier", "moderate"),
            "avg_cost_for_two_inr": cost_for_two,
            "currency": item.get("currency", DEFAULT_CURRENCY),
            "rating": item.get("rating"),
            "dietary_options": item.get("dietary_options", []),
            "signature_dishes": item.get("signature_dishes", []),
            "reservation_note": "Information only; reservation requires explicit traveller approval.",
            "information_type": "cached",
        }
        scored.append((score, enriched))

    scored.sort(key=lambda pair: (-pair[0], pair[1]["name"]))
    return [entry for _, entry in scored[:limit]]
