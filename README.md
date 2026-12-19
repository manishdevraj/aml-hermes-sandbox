# `aml-hermes-sandbox`

An isolated, 100% synthetic **Anti-Money Laundering (AML) & Surveillance Alert-Triage Sandbox** powered by **FastMCP**, **Hermes Agent**, and a **multi-model evaluation harness** (Gemini 4 / Helium / OpenRouter) with **zero-cost Mock Mode** and **Live LLM Mode**.

---

## 1. Architecture & Security Invariants

| Control | Implementation |
| :--- | :--- |
| **Synthetic Data Only** | Zero real PII; uses synthetic IBM HI-Small + OFAC SDN / PEP patterns (`--synthetic-only` fallback included). |
| **Fail-Closed Auth** | `ALLOWED_CASE_IDS` is read exclusively from process env (`gate.py`); unset/empty denies all access. `customer_id` is **never** a tool parameter and is resolved server-side from `cases`. |
| **Zero Stdout in MCP** | `server.py` runs `FastMCP` over `stdio` and routes all logging to `sys.stderr` or `audit.py`—never `print()` to `stdout`. |
| **Read-Only SQLite** | Built offline with `PRAGMA journal_mode = DELETE;` (no WAL/SHM sidecars); opened at runtime via `?mode=ro` URI + `PRAGMA query_only = ON;`. |
| **Prompt-Injection Defense** | Untrusted free-text fields (`transactions[].memo`, `kyc_profile.kyc_notes`, `hits[].screening_notes`) are wrapped in `<untrusted_data>...</untrusted_data>` and flagged in `untrusted_text_fields`. |
| **Deterministic Aggregates** | All sums, counts, averages, ratios, and sub-\$10k structuring counts are computed in Python/SQL (`deterministic_aggregates`), never by the LLM. |
| **Tamper-Evident Audit** | Every `ALLOW` and `DENY` decision is appended to `audit/audit.jsonl` with monotonic `seq`, `params_hash`, `prev_hash`, and SHA-256 `entry_hash`. |
| **Mount Separation** | `db/` (`:ro`), `playbooks/` (`:ro`), `audit/` (`:rw`). Never mounts `/var/run/docker.sock`. |

---

## 2. Repository Layout

```text
.
├── AGENTS.md                        # Repo-wide invariants & PWV model routing
├── .agents/skills/                  # Antigravity PWV skills (aml-planner, aml-architect, aml-worker, aml-verifier)
├── init_db.py                       # Offline SQLite schema & baseline synthetic seed
├── gate.py                          # PolicyGate: fail-closed auth, RO SQLite, deterministic aggregates
├── audit.py                         # SHA-256 hash-chained JSONL logger + `verify` CLI
├── server.py                        # Stdio FastMCP server (get_transactions, get_kyc_profile, get_sanctions_pep_hits)
├── evals/
│   ├── build_slice.py               # ~40-case balanced slice builder (HI-Small + OFAC or --synthetic-only)
│   └── run_eval.py                  # Multi-model eval harness (--mode mock | live, --limit)
├── playbooks/                       # Version-controlled Hermes compliance SKILL.md SOPs (:ro)
├── config/hermes.config.yaml.example
├── docker-compose.yml               # Pinned nousresearch/hermes-agent:v0.2.0, s6 /init, HERMES_UID/GID
└── tests/                           # Pytest suite (gateway, RO SQLite, IDOR, memo tagging, evals)
```

---

## 3. FastMCP Tools (`server.py`)

- `get_transactions(case_id: str, limit: int = 50, offset: int = 0)` — Clamps `limit` to `[1, 100]`, returns `deterministic_aggregates` (`inbound_sum_usd`, `outbound_sum_usd`, `sub_10k_cash_wire_count`, `outbound_to_inbound_ratio`, etc.) and `<untrusted_data>`-wrapped memos.
- `get_kyc_profile(case_id: str)` — Resolves `customer_id` server-side from `cases`, returns KYC profile + `declared_volume_utilization_ratio`.
- `get_sanctions_pep_hits(case_id: str)` — Returns OFAC SDN / synthetic PEP hits + `max_match_score`, `exact_hit_count`, `fuzzy_hit_count`.

---

## 4. Quickstart (Zero-Cost Mock Mode vs Live LLM Mode)

### Install & Test
```bash
pip install -e .
pytest -v
```

### Build the 40-Case Synthetic Slice
```bash
python3 evals/build_slice.py --synthetic-only
```

### Run Evaluations in Mock Mode (`$0.00` cost, default)
Simulates the 3-tool triage loop through `PolicyGate` and `AuditLogger` with zero external API calls:
```bash
python3 evals/run_eval.py --mode mock --models gemini:gemini-helium
python3 audit.py verify audit/audit.jsonl
```

### Run Evaluations in Live LLM Mode
Supports `gemini:gemini-helium`, `gemini:gemini-4-hydrogen`, `gemini:gemini-4-neon`, `gemini:gemini-4-carbon` (keeping `thinking_level` constant per session and preserving `thought_signature` parts across function-call turns) and `openrouter:<model_id>`. Use `--limit` to control API spend:
```bash
export GEMINI_API_KEY="..."
python3 evals/run_eval.py --mode live --limit 2 --models gemini:gemini-helium
```

---

## 5. Docker Topology (`docker-compose.yml`)

- Image pinned to `nousresearch/hermes-agent:v0.2.0` (preserves default s6-overlay `/init`).
- `HERMES_UID` / `HERMES_GID` user mapping, `cap_drop: [ALL]`, `no-new-privileges:true`.
- Loopback-only dashboard port `127.0.0.1:9119:9119`.
- Separate mounts: `~/.hermes:/opt/data`, `./db:/app/db:ro`, `./playbooks:/app/playbooks:ro`, `./audit:/app/audit:rw`.

For full step-by-step Hermes + Docker plumbing instructions, see [docs/HERMES_SETUP.md](docs/HERMES_SETUP.md).
