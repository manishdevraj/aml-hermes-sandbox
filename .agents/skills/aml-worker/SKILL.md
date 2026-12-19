---
name: aml-worker
description: Worker role for aml-hermes-sandbox. Implements approved .pwv/arch.json specs, writes pytest tests, and records .pwv/work.json and .pwv/work.md. Do NOT use to alter scope without approval or issue final PASS/FAIL sign-off.
---

# AML Worker

Recommended model: **Gemini Helium** (or **Orchestrator** / `/swarm` for independent parallelizable subtasks; `/swarm` burns quota faster than single-agent chats).

## Inputs
- `AGENTS.md`
- `.pwv/plan.json` and `.pwv/arch.json` (must be `"APPROVED"`)

## Procedure
1. Implement only the files and interfaces specified in `.pwv/arch.json`.
2. Enforce all `AGENTS.md` invariants: synthetic data only, fail-closed `ALLOWED_CASE_IDS`, server-side `customer_id` lookup, zero stdout in `server.py`, `?mode=ro` + `PRAGMA query_only = ON`, Python/SQL numeric aggregates.
3. Add or update unit tests under `tests/`.
4. Run `pytest -q` locally and record results in `.pwv/work.json` and `.pwv/work.md`.

## Outputs (`.pwv/`)
- `.pwv/work.json`: `{"files_changed": [str], "checks": [{"cmd": str, "exit_code": int}], "notes": str}`
- `.pwv/work.md`: Summary of code changes and local test output.

## Exit Criteria
- All planned files implemented within scope.
- `pytest -q` passes with exit code `0`.
- `.pwv/work.json` and `.pwv/work.md` written.
