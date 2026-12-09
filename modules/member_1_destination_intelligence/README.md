# Member 1 – Destination Intelligence

## Purpose
Independent workstream responsible for destination intelligence in **TravelWise AI**:
- **Destination discovery & retrieval** – rank and return destination profiles filtered by dates, country, interests, and budget.
- **Seasonal suitability analysis** – score destinations (`0–100`) by seasonal calendar fit, weather comfort, estimated crowd comfort, and traveller preferences.
- **Weather intelligence** – provide historical monthly climate summaries with optional live Open-Meteo 7-day forecast enrichment (`--live`).
- **Tourist crowd estimation & prediction** – estimate `crowd_level` (`low`, `moderate`, `high`, `unknown`) from monthly seasonality baselines and weekend surge adjustments.
- **Attraction discovery** – filter and rank attractions by interests, entry fee (`INR`), and rainy-day indoor suitability.
- **Restaurant discovery & recommendations** – filter and rank restaurants by dietary requirements, cuisine preferences, and meal budget (`INR`).

## Structure
```text
modules/member_1_destination_intelligence/
├── .env.example
├── README.md
├── requirements.txt
├── sample_data/
│   ├── destinations.json
│   └── sample_trip_request.json
├── src/
│   ├── __init__.py
│   ├── analyzers.py
│   ├── cli.py
│   ├── models.py
│   ├── providers.py
│   └── service.py
└── tests/
    ├── __init__.py
    └── test_destination_intelligence.py
```

## Contract Compliance & Interface Details
- **Output contract:** Every destination record produced by `DestinationIntelligenceService` conforms to `contracts/destination_schema.json` and is validated by `validate_destination_record`.
- **Trip input contract:** `analyze_from_trip()` accepts trip payloads conforming to `contracts/trip_schema.json`.
- **Dates & timestamps:** All dates use ISO 8601 (`YYYY-MM-DD`); timestamps use UTC ISO 8601 date-time (`...Z`).
- **Currency:** Explicit `INR` across daily budgets, attraction entry fees, and restaurant meal estimates.
- **Data provenance & freshness (`information_type`):**
  - `cached`: curated local catalog profiles, attractions, and restaurants (`source: travelwise_curated_local_catalog`).
  - `historical`: monthly temperature, rainfall, and humidity normals.
  - `estimated`: seasonal suitability scores and crowd predictions.
  - `live`: optional Open-Meteo forecast enrichment (`source: open-meteo.com forecast API`) when `--live` / `use_live_weather=True` is requested.
- **Confidence indicators:** Each record sets `confidence` (`high` when enriched with live forecast or complete high-confidence catalog data; `medium` otherwise) and surfaces `warnings` whenever live lookup falls back to historical data.
- **Booking safety:** Restaurant recommendations are informational only and explicitly note that reservations require traveller approval.

## Setup
Requires **Python 3.10+** (uses only the Python standard library; no third-party dependencies are required to run or test).

## Standalone Run Commands

Run from the repository root:
```bash
# Discover top destinations for November heritage + food travel
python -m modules.member_1_destination_intelligence.src.cli --discover --start-date 2026-11-10 --end-date 2026-11-16 --interests heritage food --limit 3

# Analyze a specific destination
python -m modules.member_1_destination_intelligence.src.cli --destination "Jaipur" --start-date 2026-11-10 --end-date 2026-11-15 --interests heritage --dietary vegetarian

# Analyze from a trip_schema.json-compatible fixture
python -m modules.member_1_destination_intelligence.src.cli --trip-file modules/member_1_destination_intelligence/sample_data/sample_trip_request.json

# Optional live Open-Meteo weather enrichment (falls back cleanly to historical data if offline)
python -m modules.member_1_destination_intelligence.src.cli --destination "Goa" --live
```

Or run directly from inside `modules/member_1_destination_intelligence/`:
```bash
python -m src.cli --discover --start-date 2026-12-10 --end-date 2026-12-15
```

## Running Tests
From the repository root:
```bash
python -m unittest discover -s modules/member_1_destination_intelligence/tests -v
```
Or from inside `modules/member_1_destination_intelligence/`:
```bash
python -m unittest discover -s tests -v
```

## Limitations & Assumptions
- Offline catalog currently covers 8 sample destinations (`Jaipur`, `Goa`, `Munnar`, `Manali`, `Leh-Ladakh`, `Varanasi`, `Kyoto`, `Bali`); unknown destinations raise `DestinationNotFoundError` (exit code `1` in CLI).
- Historical weather and crowd baselines represent monthly averages rather than hyper-local hourly forecasts unless `--live` is enabled.
- Live mode enriches the near-term 7-day window via Open-Meteo; future dates beyond 7 days still rely on historical monthly profiles for seasonal scoring.
- Attraction entry fees and restaurant costs are indicative `INR` estimates and may vary by nationality, season, or menu selection.
