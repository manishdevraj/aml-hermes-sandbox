# AGENTS.md — `aml-hermes-sandbox`

Repository-wide non-negotiable invariants loaded by Antigravity (`agy` / Antigravity App / IDE).

## 1. Non-Negotiable Security & Compliance Invariants

1. **100% Synthetic / Public Data Only**: Zero real PII anywhere in code, fixtures, playbooks, evals, or logs.
2. **Fail-Closed Authorization**: `ALLOWED_CASE_IDS` is read exclusively from process environment variables; if unset or empty, deny all case access. `customer_id` is **never** accepted as a tool parameter—it must be resolved server-side from `cases`.
3. **Zero Stdout in Stdio MCP Servers**: Never `print()` or write to `stdout` inside stdio MCP servers (`server.py`). Route all diagnostics to `stderr` or the audit log.
4. **Read-Only SQLite Discipline**: SQLite must remain in `PRAGMA journal_mode = DELETE;` (no WAL/SHM sidecar files on `:ro` mounts) and open read-only at runtime (`?mode=ro` URI + `PRAGMA query_only = ON`).
5. **Strict Mount Separation**:
   - `db/` mounted `:ro` (read-only)
   - `playbooks/` mounted `:ro` (read-only)
   - `audit/` mounted `:rw` (writable)
   - **Never** mount `/var/run/docker.sock`.
6. **Deterministic Numeric Aggregates**: All numeric aggregates (sums, counts, averages, thresholds, ratios) must be computed in Python or SQL, never left to the LLM.
7. **Secrets & Generated Artifacts Hygiene**: Never commit `.env`, API keys (`GEMINI_API_KEY`), raw CSVs (`data/raw/`), or generated databases (`db/*.db`).

## 2. PWV Skills & Model Routing

Reusable role skills live under `.agents/skills/`:
- `aml-planner`: Scope task, inputs, and acceptance criteria -> `.pwv/plan.json` & `.pwv/plan.md`
- `aml-architect`: Validate invariants and define interfaces -> `.pwv/arch.json` & `.pwv/arch.md`
- `aml-worker`: Implement scoped changes and tests -> `.pwv/work.json` & `.pwv/work.md`
- `aml-verifier`: Independently verify tests, evals, and invariants -> `.pwv/verify.json` & `.pwv/verify.md`

Recommended Antigravity model routing:
- **Planner / Architect / Verifier**: **Gemini 4 Carbon** (or **Gemini 4 Neon**).
- **Worker**: **Gemini Helium** (or **Orchestrator** / `/swarm` for independent parallelizable subtasks; note `/swarm` burns quota faster than single-agent chats).
