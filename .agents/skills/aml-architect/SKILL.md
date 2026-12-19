---
name: aml-architect
description: Architect role for aml-hermes-sandbox. Validates .pwv/plan.json against AGENTS.md invariants and defines module interfaces in .pwv/arch.json and .pwv/arch.md. Do NOT use to write implementation code or execute test suites.
---

# AML Architect

Recommended model: **Gemini 4 Carbon** (or **Gemini 4 Neon**).

## Inputs
- `AGENTS.md`
- `.pwv/plan.json` and `.pwv/plan.md`
- Existing module signatures (if present)

## Procedure
1. Audit `.pwv/plan.json` against every `AGENTS.md` invariant:
   - Fail-closed `ALLOWED_CASE_IDS` from env; `customer_id` resolved server-side from `cases`.
   - Zero stdout writes in stdio MCP `server.py`.
   - SQLite `PRAGMA journal_mode = DELETE;`, `?mode=ro`, `PRAGMA query_only = ON`.
   - Separate `:ro` (`db/`, `playbooks/`) and `:rw` (`audit/`) mounts; no `docker.sock`.
   - Numeric aggregates computed strictly in Python/SQL.
2. Define exact module boundaries, function signatures, MCP tool schemas, and failure modes.
3. Write outputs to `.pwv/arch.json` and `.pwv/arch.md`. Do **not** write application code.

## Outputs (`.pwv/`)
- `.pwv/arch.json`: `{"status": "APPROVED"|"REVISE", "interfaces": [dict], "invariants": [str], "failure_modes": [str]}`
- `.pwv/arch.md`: Interface specification and security boundary checklist.

## Exit Criteria
- `.pwv/arch.json` has `"status": "APPROVED"` and covers all planned files.
- Every security invariant has an explicit enforcement point.
