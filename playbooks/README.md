# Compliance Playbooks (`playbooks/`)

Version-controlled, read-only (`:ro`) Hermes Agent compliance SOPs for `aml-hermes-sandbox`.

## 1. Playbook Inventory & `playbook_version` Mapping

| Playbook | Use Case | `version` | Path |
| :--- | :--- | :--- | :--- |
| `structuring-escalation` | UC-01: AML Structuring / Smurfing & Layering Triage | `1.0.0` | `playbooks/structuring-escalation/SKILL.md` |
| `pep-disambiguation` | UC-02: Sanctions & PEP Fuzzy-Match Disambiguation | `1.0.0` | `playbooks/pep-disambiguation/SKILL.md` |

Each `evals/run_eval.py` scorecard and audit session pins the Git commit SHA and `version` frontmatter field as `playbook_version` so triage results remain reproducible across policy updates.

## 2. Git Maker-Checker Governance & PR Review Rules

1. **Dual-Control Approval**: Every change to `playbooks/*/SKILL.md` requires a pull request reviewed and approved by both a **Compliance SME** (maker-checker) and an **Engineering Reviewer** before merging to `main`.
2. **Bump `version` on Policy Change**: Any modification to thresholds, disposition rubrics, or output contracts must increment the `version` field in YAML frontmatter (SemVer).
3. **Why Runtime Auto-Mutation Stays Disabled**: `config/hermes.config.yaml.example` sets `skills.auto_create: false` and `skills.auto_mutate: false`, and `docker-compose.yml` mounts `./playbooks:/app/playbooks:ro`. Allowing an LLM agent to rewrite its own compliance SOPs at runtime would create an unreviewed policy-drift and prompt-injection persistence vector.

## 3. Delta-Linting Checklist (Pre-Merge)

- [ ] `pytest -q tests/test_playbooks.py` passes.
- [ ] YAML frontmatter includes `name` (`<= 64` chars), `description` (`<= 1,024` chars with explicit negative triggers), `version`, `owner`, `read_only: true`, and `allowed_tools`.
- [ ] Body is `< 250` lines and contains zero real PII, internal hostnames, or API secrets.
- [ ] All 4 standardized section headers and the trailing single fenced `json` block are preserved.
