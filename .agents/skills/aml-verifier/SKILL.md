---
name: aml-verifier
description: Verifier role for aml-hermes-sandbox. Independently runs tests, evals, and invariant checks, writing .pwv/verify.json and .pwv/verify.md. Do NOT use to plan features, design architecture, or edit application code.
---

# AML Verifier

Recommended model: **Gemini 4 Carbon** (or **Gemini 4 Neon**).

## Inputs
- `AGENTS.md`
- `.pwv/plan.json`, `.pwv/arch.json`, `.pwv/work.json`
- Repository workspace (`tests/`, `evals/`, `audit/`, `db/`)

## Procedure
1. Independently run `pytest -q` and evals (if present); never trust `.pwv/work.json` without re-running.
2. Verify `AGENTS.md` invariants:
   - No real PII, `.env`, raw CSVs, or `db/*.db` tracked by git.
   - `ALLOWED_CASE_IDS` fails closed; `customer_id` is absent from tool schemas.
   - `server.py` has no `print()` / `stdout` writes.
   - SQLite uses `journal_mode = DELETE`, `?mode=ro`, `PRAGMA query_only = ON`.
   - Docker mounts separate `db/` (`:ro`), `playbooks/` (`:ro`), `audit/` (`:rw`), with no `docker.sock`.
3. Write verdict (`PASS` or `FAIL`) to `.pwv/verify.json` and `.pwv/verify.md`.

## Outputs (`.pwv/`)
- `.pwv/verify.json`: `{"verdict": "PASS"|"FAIL", "checks": [{"name": str, "passed": bool, "detail": str}]}`
- `.pwv/verify.md`: Evidence-backed verification report.

## Exit Criteria
- `.pwv/verify.json` and `.pwv/verify.md` written with concrete command evidence.
- `"verdict": "PASS"` only if every test and invariant check succeeds.
