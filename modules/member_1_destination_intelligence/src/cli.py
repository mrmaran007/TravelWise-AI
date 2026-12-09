"""Standalone CLI for Member 1: Destination Intelligence."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

from .models import DestinationNotFoundError, ValidationError
from .providers import LocalMockDestinationProvider
from .service import DestinationIntelligenceService


def build_parser() -> argparse.ArgumentParser:
    """Create CLI argument parser."""
    parser = argparse.ArgumentParser(
        prog="destination-intelligence",
        description="TravelWise AI – Member 1 Destination Intelligence standalone runner",
    )
    mode_group = parser.add_mutually_exclusive_group()
    mode_group.add_argument(
        "--destination",
        type=str,
        help="Analyze a specific destination by name (e.g. Jaipur, Goa, Kyoto).",
    )
    mode_group.add_argument(
        "--discover",
        action="store_true",
        help="Discover and rank destinations matching dates and preferences.",
    )
    mode_group.add_argument(
        "--trip-file",
        type=str,
        help="Path to a trip JSON file conforming to contracts/trip_schema.json.",
    )

    parser.add_argument("--start-date", type=str, help="Trip start date (YYYY-MM-DD).")
    parser.add_argument("--end-date", type=str, help="Trip end date (YYYY-MM-DD).")
    parser.add_argument("--country", type=str, help="Filter discovery by country.")
    parser.add_argument(
        "--interests",
        nargs="+",
        default=None,
        help="Traveler interests (e.g. heritage food beaches mountains).",
    )
    parser.add_argument(
        "--dietary",
        nargs="+",
        default=None,
        help="Dietary requirements for restaurants (e.g. vegetarian vegan).",
    )
    parser.add_argument(
        "--daily-budget-inr",
        type=float,
        default=None,
        help="Target daily budget per person in INR.",
    )
    parser.add_argument(
        "--limit",
        type=int,
        default=5,
        help="Max destinations returned in --discover mode (default: 5).",
    )
    parser.add_argument(
        "--live",
        action="store_true",
        help="Enrich weather with live Open-Meteo forecast (falls back to historical on failure).",
    )
    parser.add_argument(
        "--data-file",
        type=str,
        default=None,
        help="Optional path to custom destinations JSON catalog.",
    )
    parser.add_argument(
        "--compact",
        action="store_true",
        help="Print compact single-line JSON instead of indented JSON.",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    """Run Destination Intelligence CLI and return process exit code."""
    parser = build_parser()
    args = parser.parse_args(argv)

    provider = LocalMockDestinationProvider(data_path=args.data_file)
    service = DestinationIntelligenceService(provider=provider)

    preferences: dict[str, Any] = {}
    if args.interests:
        preferences["interests"] = args.interests
    if args.dietary:
        preferences["dietary"] = args.dietary
    if args.daily_budget_inr is not None:
        preferences["daily_budget_inr"] = args.daily_budget_inr

    try:
        if args.trip_file:
            trip_path = Path(args.trip_file)
            with trip_path.open("r", encoding="utf-8") as handle:
                trip_payload = json.load(handle)
            output: Any = service.analyze_from_trip(trip_payload, use_live_weather=args.live)
        elif args.destination:
            output = service.analyze_destination(
                destination_name=args.destination,
                start_date=args.start_date,
                end_date=args.end_date,
                preferences=preferences or None,
                use_live_weather=args.live,
            )
        else:
            output = service.discover_destinations(
                start_date=args.start_date,
                end_date=args.end_date,
                preferences=preferences or None,
                country=args.country,
                use_live_weather=args.live,
                limit=args.limit,
            )
    except (DestinationNotFoundError, ValidationError, FileNotFoundError, json.JSONDecodeError) as exc:
        print(json.dumps({"status": "error", "error": str(exc)}, indent=2), file=sys.stderr)
        return 1

    indent = None if args.compact else 2
    print(json.dumps(output, indent=indent, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
