# Developer & Environment Setup Guide (`aml-hermes-sandbox`)

Step-by-step instructions to take `aml-hermes-sandbox` from a fresh GitHub clone to a running, hardened **Hermes Agent + FastMCP** compliance sandbox.

---

## 1. Prerequisites

- **Git** and **Python 3.11+**
- **Docker Engine** + **Docker Compose v2** (`docker compose version`)
- **Google AI Studio API Key** (`GEMINI_API_KEY`) — *only required for live Hermes/LLM runs; local mock evals and `pytest` run at `$0.00` with no API key.*

---

## 2. Clone & Verify Baseline Locally (Zero-Cost)

```bash
git clone https://github.com/manishdevraj/aml-hermes-sandbox.git
cd aml-hermes-sandbox

python3 -m venv .venv
source .venv/bin/activate
pip install -e .

# 1. Run unit & integration tests
pytest -q

# 2. Build the 40-case synthetic SQLite database (PRAGMA journal_mode = DELETE)
python3 evals/build_slice.py --synthetic-only

# 3. Run zero-cost mock evaluation across deterministic, injected, and bad_math targets
python3 evals/run_eval.py --targets mock:deterministic mock:injected mock:bad_math

# 4. Verify the SHA-256 hash-chained audit log
python3 audit.py verify audit/audit.jsonl
```

---

## 3. Configure `.env` & Host Mount Permissions (`UID/GID 10000`)

1. Copy the environment template:
   ```bash
   cp .env.example .env
   ```
2. Edit `.env` (never commit it) and set:
   ```dotenv
   GEMINI_API_KEY=<your-paid-ai-studio-key>
   HERMES_UID=10000
   HERMES_GID=10000
   HERMES_HOME_DIR=./hermes-data
   ALLOWED_CASE_IDS=AML-2026-00001
   AUDIT_SESSION_ID=sandbox-run-001
   ```
3. Create host directories and set `10000:10000` ownership on writable mounts (`hermes-data/` and `audit/`). Keep `db/` and `playbooks/` read-only inside the container:
   ```bash
   mkdir -p hermes-data db audit playbooks
   sudo chown -R 10000:10000 hermes-data audit
   ```
   > **Why**: `docker-compose.yml` mounts `./hermes-data:/opt/data:rw` and `./audit:/app/audit:rw` without file-level bind mounts inside `/opt/data`, avoiding `UID 10000` `chown` errors during `s6-overlay` `/init`.

---

## 4. Install & Verify Hermes Configuration (`config.yaml`)

1. Copy the hardened Hermes config template into `hermes-data/config.yaml` (mapped to `/opt/data/config.yaml` inside the container):
   ```bash
   cp config/hermes.config.yaml.example hermes-data/config.yaml
   sudo chown 10000:10000 hermes-data/config.yaml
   ```
2. **Pin the container image**: In `docker-compose.yml`, replace `nousresearch/hermes-agent:v2026.x.x` with an explicit verified release tag or `@sha256:...` digest (never `:latest`).
3. **Verify version-dependent Hermes keys**: Comments marked `# verify key in installed Hermes version` in `config/hermes.config.yaml.example` (`skills.auto_create`, `skills.auto_mutate`, `security.*`, `tools.disable`) should be checked against your pinned Hermes image before first live run:
   ```bash
   docker compose run --rm hermes-aml-sandbox hermes --help
   ```
4. **Validate Compose hardening**:
   ```bash
   bash scripts/verify_compose.sh
   ```

---

## 5. Start Hermes & Verify Plumbing

1. Start a **single** gateway instance against `/opt/data` (never run two containers sharing the same `/opt/data` volume):
   ```bash
   docker compose up -d
   docker compose logs -f
   ```
   > **s6-overlay capability note**: If `/init` logs permission errors when stepping down to `10000:10000` under `cap_drop: [ALL]`, uncomment `CHOWN`, `SETUID`, `SETGID`, and `DAC_OVERRIDE` under `cap_add` in `docker-compose.yml`.

2. **Smoke-test the read-only mounts and fail-closed MCP gate inside the container**:
   ```bash
   # Should return ALLOW for AML-2026-00001 and DENIED for AML-2026-00002
   docker compose exec hermes-aml-sandbox python3 -c \
     "import gate; g=gate.PolicyGate(); print(g.get_transactions('AML-2026-00001')['status'], g.get_transactions('AML-2026-00002')['status'])"

   # Confirm :ro enforcement (must fail with Read-only file system)
   docker compose exec hermes-aml-sandbox sh -c "touch /app/db/test_ro 2>&1 || true"
   ```

3. **Access the Hermes Dashboard**:
   - Port `9119` is bound strictly to `127.0.0.1:9119:9119`.
   - For remote hosts, use Tailscale or SSH port forwarding:
     ```bash
     ssh -L 9119:localhost:9119 <user>@<host>
     ```
   - Open `http://127.0.0.1:9119` locally. Do **not** set `HERMES_DASHBOARD_INSECURE`.

---

## 6. Run Triage & Verify Audit Integrity

1. Inside Hermes, triage an authorized case (e.g., `AML-2026-00001`) using the read-only SOPs mounted at `/app/playbooks`:
   - `playbooks/structuring-escalation/SKILL.md` (UC-01)
   - `playbooks/pep-disambiguation/SKILL.md` (UC-02)
2. After the run, verify the tamper-evident audit chain from the host:
   ```bash
   python3 audit.py verify audit/audit.jsonl
   ```
3. To run live multi-model benchmarks (controlling spend with `--limit`):
   ```bash
   python3 evals/run_eval.py --mode live --limit 2 --targets gemini:gemini-4-hydrogen
   ```

---

## 7. Troubleshooting

| Symptom | Cause | Fix |
| :--- | :--- | :--- |
| `attempt to write a readonly database` / WAL error | SQLite left in `WAL` mode on `:ro` mount | Re-run `python3 evals/build_slice.py --synthetic-only` (forces `PRAGMA journal_mode = DELETE;`) |
| `DENIED` with `no_case_scope_configured` | `ALLOWED_CASE_IDS` unset or empty | Set `ALLOWED_CASE_IDS=AML-2026-00001` in `.env` and restart container |
| `s6-overlay` `/init` fails on startup | `cap_drop: [ALL]` blocks UID/GID switch or `entrypoint:` overridden | Keep default `/init` entrypoint; uncomment minimal `cap_add` in `docker-compose.yml` |
| Stdio MCP JSON parse error | `stdout` polluted by a `print()` | Never write to `stdout` in `server.py`; route logs to `sys.stderr` |
