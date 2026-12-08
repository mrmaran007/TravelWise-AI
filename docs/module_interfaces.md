# Module Interfaces and Contracts

## General rules
- Use the JSON schemas in `contracts/` as the initial shared data contract.
- Dates use ISO 8601 (`YYYY-MM-DD`); timestamps use ISO 8601 date-time.
- Currency must always be explicit; default project currency is INR.
- Distinguish live, cached, historical, simulated and estimated information.
- Include source and retrieval time whenever external data is used.
- Never claim a booking is confirmed unless the booking provider confirms it.
- Any booking, cancellation, payment or modification requires explicit human approval.

## Independent development
Every member creates their own sample input fixtures conforming to these schemas. Do not import another member's code or wait for another workstream to finish.

## Workstream output expectations
- Member 1: destination records conforming to `destination_schema.json`.
- Member 2: transport options conforming to `transport_schema.json`.
- Member 3: itineraries conforming to `itinerary_schema.json` and budgets conforming to `budget_schema.json`.
- Member 4: simulation results conforming to `simulation_schema.json`.
- Member 5: agent responses conforming to `agent_response_schema.json`.

## Change process
Propose contract changes in the team chat or an issue. All five members review the change. Only the designated integration owner updates shared contract files after agreement. Members should not independently edit files in `contracts/`.
