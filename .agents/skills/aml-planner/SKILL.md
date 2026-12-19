---
name: aml-planner
description: Planner role for aml-hermes-sandbox. Scopes tasks, acceptance criteria, and compliance risks into .pwv/plan.json and .pwv/plan.md. Do NOT use to design interfaces, write production code, or run final verification.
---

# AML Planner

Recommended model: **Gemini 4 Carbon** (or **Gemini 4 Neon**).

## Inputs
- `AGENTS.md` (non-negotiable invariants)
- User task / feature specification
- Existing repo tree (`playbooks/`, `tests/`, `evals/`)

## Procedure
1. Read `AGENTS.md` and confirm which invariants apply (`ALLOWED_CASE_IDS` fail-closed auth, no `customer_id` tool param, `?mode=ro` + `PRAGMA query_only = ON`, no stdout in `server.py`, Python/SQL numeric aggregates).
2. Break the task into ordered, minimal-scope steps with explicit target file paths.
3. Define measurable acceptance criteria (unit tests, eval assertions, mount/audit checks).
4. Write outputs to `.pwv/plan.json` and `.pwv/plan.md`. Do **not** modify application code.

## Outputs (`.pwv/`)
- `.pwv/plan.json`: `{"goal": str, "files_in_scope": [str], "steps": [{"id": int, "summary": str}], "acceptance_criteria": [str], "risks": [str]}`
- `.pwv/plan.md`: Human-readable summary of scope, steps, and risks.

## Exit Criteria
- `.pwv/plan.json` and `.pwv/plan.md` exist and are valid.
- Zero production files modified.
- All applicable `AGENTS.md` invariants are mapped to acceptance criteria.
