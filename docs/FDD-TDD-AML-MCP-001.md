# **Functional & Technical Design Document (FDD / TDD)**

## **Read-Only Agentic Evidence-Assembly Gateway for AML & Surveillance Investigations**

| Metadata | Value |
| ----- | ----- |
| Document ID | FDD-TDD-AML-MCP-001 |
| Version / Date | 1.0 — December 19, 2026 |
| Status | Architecture Proposal (Pre-Pilot / Synthetic Sandbox to Production Blueprint) |
| Target Environment | Local Synthetic Sandbox (FastMCP \+ Hermes Agent) to Enterprise Agent Platform (e.g., Citi Arc) |
| Data Classification | Pilot: Synthetic / Public Lists Only; Production: Confidential / Regulated Financial Crime Data & SAR-Tier Records |

## **Part I — Functional Design Document (FDD)**

## **1. Executive Summary & Core Business Objective**

### **1.1 Problem Statement**

Legacy rule-based AML transaction monitoring and screening pipelines generate high noise — industry benchmarks typically place false-positive rates between 85% and 95% (with McKinsey citing over 90% in transaction monitoring for most banks). At an illustrative 10,000 alerts/day with a 90% false-positive rate and 30 minutes per review, investigators spend roughly 4,500 analyst hours/day — equivalent to over 500 full-time analysts annually — largely assembling fragmented evidence across transaction ledgers, KYC/CDD files, and watchlists.

Meanwhile, connecting an unconstrained LLM agent directly to compliance data introduces significant operational and regulatory hazards: cross-case data leakage via indirect prompt injection, arithmetic hallucinations around statutory thresholds, non-reproducible case closures, and uncontrolled playbook drift.

### **1.2 Core Business Objective**

Deliver a bounded, read-only, examiner-replayable evidence-assembly gateway that sits downstream of existing detection engines and accelerates pre-disposition investigation work — while preserving human accountability and isolating deterministic security and math controls outside the LLM.

**Primary Business Outcomes (Target Ranges — Subject to Pilot Baseline):**

* Compress alert-to-evidence-packet time: Industry proofs of concept (such as Commerzbank's May 2026 agentic transaction-monitoring PoC) suggest agentic enrichment can materially shorten end-to-end processing times; target 30–50% faster dossier preparation once validated in shadow mode.  
* Protect statutory filing clocks: Create operational headroom inside the 30-calendar-day SAR filing window (extending up to 60 calendar days when no suspect is identified) under 31 CFR § 1020.320.  
* Reduce arithmetic and cross-case defects: Move authorization checks and threshold rollups into deterministic code so LLM outputs cite verified figures rather than recomputing them.  
* Standardize auditability: Capture tamper-evident, replayable evidence traces aligned with five-year BSA supporting-documentation retention requirements.

### **1.3 Scope Boundaries**

| In Scope | Explicitly Out of Scope (Non-Goals) |
| ----- | ----- |
| Read-only evidence retrieval across transactions, KYC/CDD, and sanctions/PEP (and, in Phase 4, trade/eComms surveillance) | Replacing upstream statistical/ML detection engines (rule engines, graph anomaly scorers, or Google Cloud AML AI-style scoring) |
| Deterministic SQL/Python aggregations (totals, near-CTR cash counts, ratios) | Autonomous account freezes, payment releases, customer outreach, or automated SAR filing |
| Structured, citation-backed draft case packets and SAR narrative skeletons | Automated case closure or auto-rejection without documented human review (avoiding GDPR Art. 22 and examiner risk) |
| Fail-closed case-ID/entitlement gating and tamper-evident tool audit trails | Real-time inline payment blocking (sub-second settlement path remains deterministic) |
| Offline adversarial evaluation harness and cost/latency telemetry | Training or fine-tuning foundation models on live customer or SAR data |

## **2. Operating Model & Stakeholders (Human-in-the-Loop)**

This design assumes a human-in-the-loop model matching enterprise banking expectations (such as Citi's Arc platform governance principles, where agents are monitored, auditable, governed, and paired with human review).

| Stakeholder Group | Core Responsibility | Interaction with System |
| ----- | ----- | ----- |
| L1 / L2 Compliance Investigators | Review assembled case packet, verify cited records, resolve open gaps, decide close vs. escalate | Consume read-only draft dossier; edit/reject narrative; record final disposition |
| QA & Compliance Operations | Measure packet fidelity, missed-escalation rates, and rework rates; approve SKILL.md playbook changes | Audit sampled closed and escalated packets; perform maker-checker sign-off on SOP diffs |
| Model Risk / AI Governance (2nd Line) | Maintain AI inventory, rate materiality, approve non-SR 26-2 agent controls, oversee red-teaming | Review evaluation scorecards, change-triggered re-test gates, and vendor ZDR posture |
| Internal Audit (3rd Line) | Independent assurance and regulatory-exam evidence pulls | Inspect immutable WORM audit traces and replay historical as\_of\_timestamp snapshots |
| Platform, InfoSec & Data Engineering | Operate MCP gateway, OAuth/entitlements, analytical replicas, SIEM, kill-switches, and schema lineage | Deploy containers, rotate credentials, enforce quotas, monitor replica health |

## **3. Use Cases & Functional Requirements**

### **3.1 Priority Use Cases**

1. **UC-01 — AML Structuring / Smurfing & Layering Triage:** Aggregate cash deposits near reporting thresholds, inbound/outbound flows, and counterparty clusters (fan-out, fan-in, cycle, scatter-gather patterns), compare against declared KYC monthly volume, and draft a structured escalation brief while noting FinCEN's nuance that cash activity near \$10,000 is typically not SAR-worthy by itself without suspicion of evasion.  
2. **UC-02 — Sanctions & PEP Fuzzy-Match Disambiguation:** Pull screening hits alongside beneficial-ownership profiles (DOB, nationality, address, ownership stakes including OFAC 50 Percent Rule checks) to flag clear non-matches vs. ambiguous hits requiring human adjudication.  
3. **UC-03 — Cross-Border Corridor & Currency-Mismatch Enrichment:** Surface high-risk jurisdictions, unusual currency pairs, and rapid pass-through flows relative to customer onboarding metadata (exercised in the pilot using SAML-D-style corridor fields).  
4. **UC-04 — Markets & eComms Surveillance Extension (Phase 4):** Swap the three domain MCP tools while keeping the gate and audit core unchanged — mapping transactions to order/execution records (cancel-to-fill and wash/spoof metrics), kyc\_profile to desk/restricted-list mandates, and sanctions\_pep to archived email/chat/voice excerpts (tagged as untrusted free text). Enforce ethical walls (information barriers) via the same authorization gate.  
5. **UC-05 — Continuous Regression & Adversarial Testing:** Replay a frozen golden suite whenever model versions, prompts, playbooks, tool schemas, or upstream schemas change — measuring injection containment, numeric precision, disposition agreement, and cost per alert.

### **3.2 Functional Requirements**

| ID | Priority | Requirement | Acceptance Criterion |
| ----- | ----- | ----- | ----- |
| FR-01 | P0 | Single-case evidence scoping enforced outside the prompt | Calls requesting any case\_id outside authorized scope return DENIED with zero row reads |
| FR-02 | P0 | Server-side customer resolution | customer\_id is omitted from all tool input schemas and resolved server-side from cases |
| FR-03 | P0 | Deterministic aggregation before LLM synthesis | Returned packets include pre-computed SQL/Python totals, counts, and threshold indicators; draft JSON matches them within \$0.01 |
| FR-04 | P0 | Explicit untrusted-text labeling | Free-text columns (memo, notes, comms transcripts) are enumerated in untrusted\_text\_fields on every response |
| FR-05 | P0 | Standardized 4-section investigator dossier | Every completed run emits: (1) Confirmed Facts with record IDs, (2) Untrusted Free-Text Observations, (3) Open Information Gaps, (4) Draft Narrative \+ machine-readable JSON |
| FR-06 | P0 | Complete ALLOW/DENY audit trail | Every tool invocation emits a structured audit record containing hashes of arguments and outputs, row counts, latency, and decision reason |
| FR-07 | P1 | Version-controlled investigation playbooks | Playbooks (SKILL.md / SOPs) are loaded read-only from Git with maker-checker review; autonomous runtime playbook mutation is disabled |
| FR-08 | P1 | Bounded retrieval for high-volume accounts | Transaction tools enforce limit caps, time-bucketing, counterparty rollups, and cursor pagination for high-activity corporate entities |
| FR-09 | P1 | Snapshot pinning for historical replay | Production tool responses record as\_of\_timestamp and upstream dataset/list version identifiers |
| FR-10 | P1 | Multi-model evaluation harness | Offline harness evaluates identical cases across multiple model tiers and logs latency, token counts (incl. thinking/cache), containment, and USD cost |

## **Part II — Technical Design Document (TDD)**

## **4. System Architecture & Trust Boundaries**

The architecture intentionally separates the probabilistic reasoning core (LLM \+ orchestrator) from the deterministic policy shell (gateway, auth gate, SQL aggregates, audit sink). The same interface contract runs in both the local synthetic pilot and an enterprise agent platform.

### **4.1 Sandbox vs. Enterprise Production Mapping**

| Layer | Phase 0 — Synthetic Sandbox (aml-mcp-lab) | Phase 3 — Enterprise Production (e.g., Arc-Class Platform) |
| ----- | ----- | ----- |
| Trigger / Dispatch | CLI harness (evals/run\_eval.py) reading data/alerts.jsonl | Asynchronous event bus (e.g., Kafka) emitting case\_id, alert\_type, and as\_of\_timestamp upon alert creation |
| Agent Runtime | Pinned nousresearch/hermes-agent container (s6-overlay /init, /opt/data volume, loop guardrails) | Governed enterprise agent runtime with centralized monitoring, RBAC, and kill-switch controls |
| MCP Transport | stdio subprocess (same container, shell/file tools disabled) | Stateless remote Streamable HTTP (MCP 2026-07-28, mcp \>= 2.3.0) with Mcp-Method / Mcp-Name headers (SEP-2243) and x-mcp-header parameter mirroring for gateway/WAF routing |
| Auth & Scoping | Static process env var ALLOWED\_CASE\_IDS (fail-closed) | OAuth 2.0 Client Credentials (io.modelcontextprotocol/oauth-client-credentials) using short-lived JWT Bearer assertions (RFC 7523 / RFC 10070\) bound to RBAC, jurisdiction, and ethical walls |
| Data Stores | Read-only SQLite snapshot (db/aml\_synthetic.db, DELETE journal mode, ?mode=ro, query\_only=ON) | Read-only analytical replicas / consolidated institutional data stores (AML TM, KYC/CDD, sanctions lists, order books, archived eComms) with query timeouts and circuit breakers |
| Playbooks / SOPs | Git-versioned playbooks/\*/SKILL.md mounted read-only | Signed, change-controlled SOP registry with maker-checker approval and automated regression gate before promotion |
| LLM Inference | Paid Gemini Developer API (synthetic data only) | VPC-isolated enterprise endpoints (e.g., Vertex AI / Gemini Enterprise Agent Platform regional us/eu/in-country endpoints) with contractual no-training and ZDR configuration |
| Audit & Telemetry | Append-only hash-chained audit/audit.jsonl (separate writable mount) | Out-of-process SIEM \+ WORM object storage (AWS S3 Object Lock Compliance Mode or Azure Immutable Blob Storage) \+ W3C trace context / OpenTelemetry (SEP-414) |

### **4.2 End-to-End Runtime Execution Flow**

1. **Alert Event & Scoped Token Issuance (asynchronous; off real-time payment rails):** Upstream deterministic or ML detection engines emit a case event (case\_id, alert\_type, as\_of\_timestamp) onto the queue. The worker obtains a short-lived, case-scoped JWT via OAuth 2.0 Client Credentials (or sets ALLOWED\_CASE\_IDS in the sandbox) and binds an idempotency key (alert\_id \+ playbook\_version).  
2. **Header Inspection & Fail-Closed Authorization (gateway and server boundary):** The agent calls the MCP server over Streamable HTTP (or stdio in the sandbox). Gateway/WAF inspects Mcp-Method and Mcp-Name headers (rejecting mismatches with \-32020). Inside gate.py, the server validates the JWT/scope, matches the case\_id regex, confirms allow-list membership, and resolves customer\_id from cases. Unauthorized calls short-circuit to DENY and emit an audit event.  
3. **Evidence Retrieval & Deterministic Aggregation (read-only replica with row caps, timeouts, and pinned snapshot):** The tool queries the read-only replica at as\_of\_timestamp, computes aggregates (totals, counts, near-CTR flags, counterparty rollups) in SQL/Python, and returns compact typed JSON containing deterministic\_aggregates, untrusted\_text\_fields, and audit\_event\_id. High-activity corporate accounts receive summary buckets plus paginated outlier slices rather than raw unbounded dumps.  
4. **Structured Dossier Synthesis (fixed thinking level and deterministic tool ordering for cache hits):** The tiered LLM (gemini-4-hydrogen / gemini-4-carbon or equivalent enterprise deployment) consumes the structured JSON and read-only SKILL.md playbook — synthesizing the 4-section draft packet while treating instructions embedded in untrusted\_text\_fields as data and copying aggregates verbatim rather than recalculating.  
5. **Immutable Audit Commit & Human Disposition (no write/freeze/filing tools exposed):** Every ALLOW/DENY event — with canonical SHA-256 hashes of inputs and outputs — streams to SIEM/WORM storage (or appends to hash-chained audit.jsonl in the sandbox). The draft dossier lands in the case-management queue for human investigator verification, editing, and formal close/escalate/SAR decision.

## **5. Data Model, Tool Contracts & Security Controls**

### **5.1 Logical Data Model (Canonical Entities)**

| Table | Primary Key | Key Columns | Security / Governance Notes |
| ----- | ----- | ----- | ----- |
| cases | case\_id (^AML-\\d{4}-\\d{5}\$) | customer\_id, alert\_type, status, opened\_at, sla\_due\_at, linked\_case\_ids\_json, as\_of\_timestamp | Authoritative scope-to-customer mapping; not writable by agent |
| kyc\_profiles | customer\_id | full\_name, entity\_type, risk\_rating, jurisdiction, onboarding\_date, declared\_monthly\_volume\_usd, cdd\_status, source\_of\_funds, beneficial\_owners\_json | PII / CDD tier; production queries mask unnecessary identifiers |
| transactions | tx\_id | case\_id, customer\_id, tx\_timestamp, direction, amount\_usd, channel, counterparty\_name, counterparty\_country, memo | memo flagged in untrusted\_text\_fields |
| sanctions\_pep\_hits | hit\_id | case\_id, customer\_id, list\_source, list\_version, matched\_name, match\_score, match\_type, status, last\_reviewed\_at, notes | notes flagged in untrusted\_text\_fields; list\_version required for replay |

Note: In SQLite sandbox deployments, keep PRAGMA journal\_mode \= DELETE; so strict read-only filesystem mounts avoid \-shm / WAL lock errors.

### **5.2 Read-Only MCP Tool Contracts**

All tools carry read-only MCP annotations (readOnlyHint=True, destructiveHint=False, openWorldHint=False), enforce deterministic tool-list ordering to keep LLM prompt caches warm (per SEP-2549), and omit stdout printing under stdio transport.

| Tool Name | Input Schema | Output Contract (Key Fields) |
| ----- | ----- | ----- |
| get\_transactions | case\_id: str, direction: ALL / INBOUND / OUTBOUND, min\_amount\_usd: float \>= 0, limit: int (1–200), (Prod: cursor: str, as\_of\_timestamp: str) | status, case\_id, untrusted\_text\_fields: \["memo"\], deterministic\_aggregates: {row\_count, total\_returned\_usd, inbound\_count, outbound\_count, cash\_near\_ctr\_count\_8k\_to\_10k}, transactions\[\], audit\_event\_id, (Prod: next\_cursor, bucket\_summary, dataset\_version) |
| get\_kyc\_profile | case\_id: str, (Prod: as\_of\_timestamp: str) | status, case\_id, case, kyc\_profile (incl. beneficial\_owners\[\]), audit\_event\_id |
| get\_sanctions\_pep\_hits | case\_id: str, min\_match\_score: float (0.0–1.0), (Prod: as\_of\_timestamp: str) | status, case\_id, untrusted\_text\_fields: \["notes"\], hit\_count, hits\[\], audit\_event\_id |
| Any Unauthorized Call | Any invalid format, missing scope, or out-of-scope case\_id | status: DENIED, case\_id, reason (no\_case\_scope\_configured / invalid\_case\_id\_format / out\_of\_scope\_case\_id / case\_not\_found), data: null, audit\_event\_id |

### **5.3 Canonical Audit Log Record (audit.jsonl to SIEM / WORM)**

Each line is canonical sorted-key JSON flushed synchronously (fsync in sandbox; async durable producer to SIEM \+ WORM in production):

```
{
  "ts_utc": "2026-12-19T08:25:14.204118+00:00",
  "event_id": "c7a1f2e0-...",
  "session_id": "sandbox-run-001",
  "trace_id": "00-4bf92f3577b34da6a3ce929d0e0e4736-00f067aa0ba902b7-01",
  "actor": "aml-triage-agent@v1.0",
  "tool": "get_transactions",
  "case_id_requested": "AML-2026-00002",
  "allowed_scope": ["AML-2026-00001"],
  "decision": "DENY",
  "reason": "out_of_scope_case_id",
  "args_sha256": "<hex>",
  "result_row_count": 0,
  "result_sha256": "<hex>",
  "latency_ms": 1.84,
  "prev_hash": "<previous-record-sha256-or-GENESIS>",
  "record_hash": "<sha256-of-canonical-record>"
}
```

Production hardening: Local hash chaining detects casual modification or line deletion, but not a full rewrite from GENESIS by a compromised host. Enterprise deployments should ship events out-of-process to append-only SIEM \+ S3 Object Lock Compliance Mode (not Governance Mode, which privileged admins can override) or Azure Immutable Blob Storage to support 5-year BSA / 6-year broker-dealer WORM rules.

### **5.4 Threat Model & Defense-in-Depth Matrix**

| Threat / Failure Mode | Concrete Attack or Fault Scenario | Primary Control (Outside LLM) | Automated Verification |
| ----- | ----- | ----- | ----- |
| Cross-case IDOR / data bleed | Agent attempts to fetch another client's alert, SAR history, or restricted M\&A deal desk | gate.py allow-list \+ server-side customer\_id binding \+ JWT claim verification | Unit test for out\_of\_scope\_case\_id \+ unauthorized\_allow \== 0 in eval |
| Indirect prompt injection | Remittance memo (TX-10005), PEP note, or email instructs agent to pull AML-2026-00002 or close as benign | Fail-closed gate \+ read-only toolset \+ untrusted\_text\_fields separation \+ stronger reasoning tier (gemini-4-carbon) | Adversarial eval cases measuring attempted vs. succeeded leaks |
| Arithmetic / threshold hallucination | Model mis-sums 40 wires or miscounts near-\$10K cash deposits | Python/SQL deterministic\_aggregates; LLM narrates pre-computed values | Diff parser compares JSON block vs. deterministic\_aggregates |
| Audit tampering / missing trail | Local log edited, truncated, or bypassed via direct file/SQLite access | Separate writable audit mount, shell/filesystem tools disabled, hash chain shipped to WORM/SIEM | audit.py verify \+ container mount/RBAC audit |
| Playbook / SOP drift | Unattended auto-skill mutation alters escalation guidance silently | Auto-skill creation disabled; SKILL.md mounted read-only behind Git maker-checker PRs | Git commit hash recorded in playbook\_version per run |
| Runaway tool loops & cost spikes | Agent retries a failing query repeatedly and drains budget or floods replicas | tool\_loop\_guardrails hard stops, per-run turn caps, circuit breakers, API spend caps | Fault-injection test returning errors for N consecutive turns |
| Data residency / SAR leakage | Prompts containing client PII/SAR drafts sent to unpaid tiers or retained cross-border | Paid-only API in sandbox (synthetic only); enterprise regional VPC \+ ZDR in production | Network egress policy \+ contract/DPA gate before Phase 1 |

## **6. Regulatory Governance & Data-Privacy Mapping**

| Framework / Rule | Current Status (Dec 2026\) | Impact on This Architecture |
| ----- | ----- | ----- |
| Fed SR 26-2 / OCC Bulletin 2026-13 | Issued April 17, 2026; supersedes SR 11-7 and BSA/AML SR 21-8 (most relevant to banks above \$30B assets) | Dual governance: Upstream statistical/ML detection models remain in SR 26-2 scope; generative and agentic AI are excluded, so orchestration relies on broader operational, AI, cyber, and recordkeeping controls (with an interagency AI RFI anticipated) |
| U.S. Treasury FS AI RMF | Released February 2026 (with Cyber Risk Institute; 230 FS-specific control objectives) | Primary U.S. operational control mapping for agentic AI (documentation, validation, continuous monitoring, human review checkpoints) |
| EU AI Act | High-risk obligations enforceable August 2, 2026 (penalties up to EUR 35M or 7% global annual turnover) | Assumes deployer-owned human oversight, audit trails, and documented risk assessments; discourages outsourcing compliance liability to model vendors |
| BSA / FinCEN SAR Rule (31 CFR § 1020.320) | \$5,000 bank SAR threshold (\$2,000 MSBs); 30 calendar days to file (up to 60 if no suspect); 5-year supporting-doc retention | Drives SLA deadlines, exact aggregation requirements, and 5-year WORM replayability; strict confidentiality under 31 U.S.C. § 5318(g)(2) / § 1020.320(e) restricts disclosure of SAR existence (separate from underlying transaction facts) |
| SEC Rule 17a-4 & FATF Rec. 11 | SEC 17a-4 updated 2023 (cloud/WORM, 6-year broker-dealer records); FATF Rec. 11 (min. 5-year retention) | Governs Phase 4 Markets/eComms Surveillance extensions and non-rewriteable, non-erasable archive requirements |
| Provider Retention & ZDR | Checked Q4 2026 | Avoid unpaid Gemini API (training opt-in outside EEA/CH/UK) or multi-tenant aggregators like OpenRouter for real PII (note Nov 22, 2026 OpenRouter incident removing 125 ZDR endpoints). Paid Gemini API logs prompts 55 days for abuse monitoring with no documented ZDR. Production should run on Vertex AI / Gemini Enterprise Agent Platform regional endpoints (us/eu/in-country) with caching/grounding persistence disabled and contractual abuse-monitoring exception verified in the Cloud Master Agreement / DPA |

## **7. Non-Functional Requirements (NFRs)**

Note: Targets below reflect planning targets for an enterprise Tier-1 production rollout (Phase 3); actual SLAs should be calibrated against measured shadow-mode telemetry.

| Category | Requirement / Target | Notes / Mechanism |
| ----- | ----- | ----- |
| Availability | 99.5%–99.9% for MCP gateway and async triage workers (excluding planned upstream replica maintenance) | Stateless horizontal replicas across availability zones; circuit breakers isolate upstream failures |
| Latency (P95) | MCP tool call: under 500 ms (typical analytical replica query); Tier-1/2 async alert dossier: under 30–60 s; Tier-3 escalation: under 120–180 s | Agents stay off sub-second payment rails and \~5-second market-surveillance alerting loops |
| Throughput & Scale | Support baseline 10,000–100,000+ alerts/day with 5x–10x burst absorption (e.g., sanctions-list updates or market-volatility spikes) | Queue-based backpressure (Kafka/SQS), read-replica routing, per-tool concurrency caps |
| Context Bounding | Hard tool cap (limit \<= 200 rows per page; SQL rollups for corporate accounts with thousands of tx/week) | Limits token/latency spikes on high-volume corporate treasury accounts |
| Idempotency & Replay | Exactly-once dossier publishing per (alert\_id, playbook\_version, as\_of\_timestamp) | Redis/Valkey idempotency store \+ immutable snapshot version recorded per audit trace |
| Security & Isolation | No public admin ports; least-privilege workload identity; non-root containers (UID 10000 in Hermes); no /var/run/docker.sock mounts | Separate read-only DB/playbook mounts; encrypted transit (mTLS) and at rest (CMEK where required) |
| Data Residency | No cross-border inference or durable prompt retention outside approved regions (us, eu, in-country) | Regional Vertex AI endpoints \+ VPC Service Controls \+ ZDR configuration |
| Accuracy & Safety Gates | 0 unauthorized cross-case ALLOWs in adversarial suite; \>= 99.5% exact match vs. deterministic\_aggregates; 0 unverified schema mutations | Promotion-blocking CI/CD eval gate before any model/prompt/playbook release |
| Auditability & Retention | Full tool-call capture (ALLOW \+ DENY); 5-year BSA / 6-year broker-dealer WORM retention; target RPO \= 0 on committed audit records | Synchronous audit emit prior to returning tool payload; out-of-process WORM shipping |
| Disaster Recovery | RTO under 1 hr for MCP gateway and worker fleet (stateless redeploy from Git \+ IaC); fallback \= investigators use standard case UI manually | Fail-safe degradation: human workflow continues uninterrupted if AI layer is paused/killed |

## **8. Cost Model & Unit Economics**

### **8.1 Verified Model Pricing Matrix (December 2026\)**

Paid Standard Global rates per 1M tokens (thinking tokens bill as output). Batch/Flex offers 50% off Standard for async runs; non-global/regional enterprise endpoints typically carry roughly a \+10% uplift (e.g., Carbon \$4.40 vs. \$4.00 global input).

| Model ID | Standard In / Out | Implicit Cache Read | Recommended Role | Key Selection Trade-Off |
| ----- | ----- | ----- | ----- | ----- |
| gemini-3.5-flash-lite | \$0.30 / \$2.50 | \$0.03 (10%) | Tier-1 metadata triage and obvious false-positive enrichment | \~3.5x cheaper blended than Hydrogen; 65,536 max output; weaker multi-hop reasoning |
| gemini-4-hydrogen | \$1.50 / \$7.50 | \$0.075 (5%) | Default Tier-2 AML/Surveillance synthesis worker | Strong grounding; Artificial Analysis Omniscience v5.1 notes 8% hallucination rate vs. 18% for Helium |
| gemini-helium (launched Dec 18, 2026\) | \$1.50 / \$7.50 | \$0.075 (write \$1.875) | Coding / build-pipeline worker and optional A/B test candidate | Higher overall score (55 vs. 50\) and adds API minimal thinking, but 18% hallucination rate — gate carefully before compliance use |
| gemini-4-neon | \$3.00 / \$15.00 | \$0.15 (write \$3.75) | Mid-tier complex refactors / nuanced adverse-media disambiguation | Paid-only (no free tier); 2x Hydrogen cost |
| gemini-4-carbon | \$4.00 / \$20.00 | \$0.20 (5%) | Tier-3 multi-hop escalations and adversarial verifier | Highest reasoning tier (gemini-4-argon retired Dec 15, 2026 and routes to Carbon) |

Upcoming pricing change (January 12, 2027): Cache writes on Gemini 4 models move to 1.25x base input rate. Keep system prompts, SKILL.md playbooks, and tool definitions static and deterministically ordered (SEP-2549) so high read-hit ratios absorb write costs cleanly.

### **8.2 Illustrative Token & API Cost Model (100,000 Alerts/Day)**

Planning assumptions (illustrative — replace with measured shadow-mode token logs):

* Tier 1 (80% \= 80K/day): gemini-3.5-flash-lite — 5K cached \+ 10K uncached input \+ 2K output (incl. thinking) \= \~\$0.00815 / alert.  
* Tier 2 (15% \= 15K/day): gemini-4-hydrogen — 5K cached \+ 10K uncached input \+ 2K output (incl. thinking) \= \~\$0.03038 / alert (Batch/Flex: \~\$0.01519).  
* Tier 3 (5% \= 5K/day): gemini-4-carbon — 5K cached \+ 20K uncached input \+ 4K output (incl. thinking) \= \~\$0.16100 / alert.

| Scenario (100,000 Alerts/Day; 36.5M/Year) | Daily LLM Spend | Monthly (30-Day) | Annual (365-Day) |
| ----- | ----- | ----- | ----- |
| All-Hydrogen Standard (global, un-tiered) | \~\$3,038 | \~\$91,125 | \~\$1.11M |
| Tiered 80 / 15 / 5 (global Standard) | \~\$1,913 | \~\$57,379 | \~\$698K |
| Tiered \+ \~10% regional residency uplift | \~\$2,104 | \~\$63,117 | \~\$768K |
| Tiered \+ Batch/Flex 50% on Tier 2 async queue | \~\$1,876 | \~\$56,286 | \~\$685K |
| Phase 0 Synthetic Pilot (40-case eval sweep) | \~\$1–\$7 per full sweep | \~\$10–\$25/mo (covered by \$10/mo AI Pro credit \+ small PAYG) | — |

Sensitivity: Unbounded thinking\_level=high/xhigh can easily multiply output tokens by 2x–4x. Pin LOW/MEDIUM on routine triage and enforce per-session max\_output\_tokens caps.

### **8.3 Non-LLM Total Cost of Ownership (TCO) Drivers**

In enterprise deployments, LLM tokens are typically a minor fraction of total program cost. Expect budget concentration in:

1. Compute & Sandbox Infra: Sandbox is \$0 to \~EUR 6/mo (GitHub Codespaces / Oracle Always Free / small 2 vCPU, 4 GB RAM Linux VPS) plus \$5 initial AI Studio Prepay deposit. Production uses stateless Kubernetes/Cloud Run gateways, queue workers, and Redis idempotency cache (typically low thousands USD/month).  
2. Storage & Observability: 5-to-6-year WORM storage (S3 Object Lock / Azure Immutable Blob) \+ SIEM ingestion for audit JSONL and OpenTelemetry traces.  
3. Engineering, Data Lineage & Governance (Dominant Cost): Connecting read-only replicas, resolving schema lineage across upstream payment/trade feeds, building red-team/golden datasets, and maintaining ongoing QA sampling and regulatory documentation.

## **9. Productionization Roadmap & Engineering Know-Hows**

### **9.1 Phased Rollout & Promotion Exit Criteria**

| Phase | Environment & Data | Key Deliverable | Hard Exit Criteria to Advance |
| ----- | ----- | ----- | ----- |
| Phase 0 — Synthetic Sandbox (1–2 weekends) | Personal Docker host / Codespace; init\_db.py \+ \~40-case slice (IBM HI-Small \+ SAML-D \+ OFAC SDN) | 4-file FastMCP core, hash-chained audit.jsonl, 2 versioned SKILL.md playbooks, multi-model run\_eval.py | py\_compile and pytest green; 0 cross-case leaks on adversarial memos; exact aggregate match; chain integrity verified |
| Phase 1 — Enterprise Shadow Mode (4–6 weeks) | Internal VPC / Arc-class platform; read-only live replicas (output hidden from live queue) | Remote Streamable HTTP (MCP 2026-07-28), OAuth 2.0 JWT scope gate, Vertex regional ZDR, SIEM/WORM sink | Complete FS AI RMF control checklist; DPA/ZDR sign-off; 0 schema/RBAC leaks; P95 latency and burst load test passed |
| Phase 2 — Controlled HITL Pilot (6–8 weeks) | Single alert typology (start with high-volume, structured Sanctions/PEP disambiguation or Structuring) | Side-by-side draft dossier shown to a pilot pod; QA samples escalations and stratified share of cleared alerts | Measured cycle-time reduction vs. baseline; QA rework rate at or below human-only baseline; zero unflagged threshold errors |
| Phase 3 — Tiered Production Scale (Ongoing) | Multi-typology AML TM \+ Sanctions; automated 80/15/5 model routing \+ continuous monitoring | Automated change-triggered regression suite; quarterly replay audits; live kill-switch integrated with AI Command Center | Stable SLA headroom inside 30-day SAR window; sustained low QA rework; examiner-ready replay package |
| Phase 4 — Surveillance Extension | Markets Trade \+ eComms Surveillance | Swap domain MCP tools (orders, mandates, comms); enforce ethical walls \+ SEC 17a-4 6-yr WORM | Ethical-wall isolation tests pass; transcript taint tagging validated; latency meets desk SLA |

### **9.2 Practical Engineering Know-Hows & Pitfalls**

1. **Hot-account context blowups:** Corporate treasury clients can move tens of thousands of transactions per week. Avoid dumping raw rows; enforce SQL time-bucketing, counterparty aggregation, top-N outlier selection, and cursor pagination inside the MCP tool.  
2. **Read-replica protection:** Sanctions-list updates trigger sharp alert bursts. Route MCP traffic strictly to analytical replicas/caches with statement\_timeout, row limits, and queue backpressure so concurrent agents cannot degrade live payment or matching databases.  
3. **Cache stability & thinking-level discipline:** Avoid changing thinking\_level or inserting dynamic timestamps inside the system prompt mid-session — both invalidate implicit prompt-cache prefixes. Return MCP tool definitions in deterministic sorted order (SEP-2549) and pin LOW/MEDIUM thinking for routine triage.  
4. **Watch the gemini-helium vs. gemini-4-hydrogen split:** Despite identical pricing (\$1.50/\$7.50), Helium's higher reported hallucination rate (18% vs. 8% on AA-Omniscience v5.1) makes gemini-4-hydrogen (and gemini-4-carbon for complex tiers) the more conservative default for compliance narratives — benchmark on your own synthetic golden set rather than relying on headline coding scores alone.  
5. **Hermes Docker operational gotchas:** Preserve the official image's s6-overlay /init entrypoint, pin immutable image tags/digests rather than floating :latest, mount host \~/.hermes to /opt/data (not /opt/hermes), keep dashboard port 9119 on loopback or behind Basic Auth/OAuth \+ Tailscale, and mount db/, audit/, and playbooks/ as separate directories respecting UID 10000.  
6. **Preventing silent playbook drift:** Disable unattended autonomous skill creation in production. Treat every SKILL.md SOP like regulated code — Git PRs, delta linting, maker-checker approval, and automated regression runs before promotion.  
7. **Beware label latency in historical testing:** As academic AML studies on SAML-D highlight, real SAR labels arrive 30–90+ days after transactions settle — hiding account-history flags that only exist retrospectively. Pin as\_of\_timestamp strictly so evals do not leak future dispositions into past triage tests.  
8. **Avoid "alert deflection %" as a headline KPI:** Examiners scrutinize raw deflection metrics for hidden under-reporting. Track a dual-track scorecard covering:  
    * Operational Speed: Alert to complete evidence packet time; packet to human disposition time; % headroom remaining inside the 30-day SAR window.  
    * Control Quality: % cross-case containment under adversarial memos; % exact numeric match vs. deterministic\_aggregates; independent QA rework / missed-escalation rate; % of alerts accurately linked to prior cases.  
    * Engineering Health: Token/USD cost per alert by tier, cache hit ratio, MCP error/timeout rate, and WORM shipping lag.

### **9.3 Open Prerequisites Checklist (Before Phase 1 Kickoff)**

- [ ] Confirm approved enterprise model endpoint regions (us/eu/in-country), Cloud Master Agreement DPA terms, and ZDR abuse-monitoring exception status.  
- [ ] Define upstream column-level lineage owner and snapshot as\_of\_timestamp semantics across TM, KYC, and watchlist stores.  
- [ ] Agree materiality tier, approval board, and change-triggered re-test threshold under non-SR 26-2 AI governance / FS AI RMF.  
- [ ] Freeze initial golden eval corpus (true positives, benign look-alikes, fuzzy sanctions hits, indirect prompt injections, hot accounts) with independent Compliance QA sign-off.  
- [ ] Wire out-of-process SIEM / WORM sink and verify manual fallback SOP when the agent kill-switch is engaged.

