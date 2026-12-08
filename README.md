# TravelWise AI

An AI-powered intelligent travel planning and booking platform.

TravelWise AI analyses destinations, best travel seasons, weather, crowd levels, tourist attractions, restaurants, transportation options, routes and estimated fares. It generates personalized itineraries and budget estimates and coordinates travel booking workflows while keeping the traveller in control.

## Team structure

| Member | Workstream | Folder |
|---|---|---|
| Member 1 | Destination Intelligence | `modules/member_1_destination_intelligence/` |
| Member 2 | Transportation Intelligence | `modules/member_2_transportation_intelligence/` |
| Member 3 | Personalized Trip Planning | `modules/member_3_personalized_trip_planning/` |
| Member 4 | Travel Simulation and Resilience | `modules/member_4_travel_simulation_resilience/` |
| Member 5 | Autonomous Travel Agent | `modules/member_5_autonomous_travel_agent/` |

## Independence-first development

Each member works only inside their assigned module folder. Modules must be independently runnable and tested using local sample data or mocks. Members must not import unfinished modules from other members.

Shared interfaces are documented in `contracts/` and `docs/module_interfaces.md`. These contracts are agreed by the team before implementation and should not be changed unilaterally.

## Repository structure

- `modules/` – five independently developed workstreams.
- `contracts/` – shared JSON data schemas.
- `integration/` – frontend, backend, database and application integration, reserved for the designated integration phase/owner.
- `docs/` – architecture and development rules.
- `tests/` – cross-module integration tests, added during integration.

## Getting started

1. Read `docs/architecture.md`.
2. Read `docs/module_interfaces.md`.
3. Read `docs/development_guidelines.md`.
4. Open your assigned member README.
5. Develop and test independently using sample data.
6. Submit changes through a Pull Request.

## Safety and booking integrity

Travel information must identify whether it is live, historical, cached, estimated or simulated. The agent must not represent an unconfirmed reservation as booked. Explicit human approval is required before making or modifying bookings or initiating payments.

## Current status

This repository is a project scaffold. Feature implementations, provider integrations, frontend, backend and deployment are to be developed by the team.
