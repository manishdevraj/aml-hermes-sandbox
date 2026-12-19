"""Validation tests for version-controlled compliance playbooks under playbooks/."""

from __future__ import annotations

import json
import re
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
PLAYBOOKS_DIR = REPO_ROOT / "playbooks"

EXPECTED_PLAYBOOKS = {
    "structuring-escalation": "## 4. Draft SAR Summary",
    "pep-disambiguation": "## 4. Draft Escalation / Disambiguation Brief",
}

SECRET_OR_PII_PATTERNS = [
    re.compile(r"AIza[0-9A-Za-z\-_]{20,}"),
    re.compile(r"sk-or-v1-[0-9a-f]{16,}"),
    re.compile(r"\b\d{3}-\d{2}-\d{4}\b"),  # SSN pattern
]


def _parse_frontmatter(text: str) -> tuple[dict[str, str], str]:
    match = re.match(r"^---\n(.*?)\n---\n(.*)$", text, re.DOTALL)
    assert match, "SKILL.md must begin with YAML frontmatter"
    meta: dict[str, str] = {}
    for line in match.group(1).splitlines():
        if ":" in line:
            k, v = line.split(":", 1)
            meta[k.strip()] = v.strip().strip('"')
    return meta, match.group(2)


def test_playbooks_readme_exists() -> None:
    readme = PLAYBOOKS_DIR / "README.md"
    assert readme.is_file()
    content = readme.read_text(encoding="utf-8")
    assert "playbook_version" in content
    assert "auto_mutate" in content or "auto-mutation" in content


def test_compliance_playbooks_structure_and_guardrails() -> None:
    for slug, section4_header in EXPECTED_PLAYBOOKS.items():
        skill_path = PLAYBOOKS_DIR / slug / "SKILL.md"
        assert skill_path.is_file(), f"Missing {skill_path}"

        text = skill_path.read_text(encoding="utf-8")
        meta, body = _parse_frontmatter(text)

        # Frontmatter limits & negative triggers
        assert meta["name"] == slug
        assert 1 <= len(meta["name"]) <= 64
        assert 1 <= len(meta["description"]) <= 1024
        assert "Do NOT" in meta["description"] or "not " in meta["description"].lower()
        assert meta.get("read_only") == "true"
        assert meta.get("version")

        # Line budget
        assert len(body.splitlines()) < 250, f"{slug} body exceeds 250 lines"

        # No hardcoded secrets or real PII
        for pat in SECRET_OR_PII_PATTERNS:
            assert not pat.search(text), f"Secret/PII pattern matched in {skill_path}"

        # Required 4 sections
        for header in (
            "## 1. Confirmed Facts",
            "## 2. Untrusted Free-Text Observations",
            "## 3. Open Information Gaps",
            section4_header,
        ):
            assert header in body, f"{slug} missing section header: {header}"

        assert "DRAFT — PENDING HUMAN DISPOSITION" in body

        # Trailing fenced JSON block with required keys
        json_blocks = re.findall(r"```json\n(.*?)\n```", body, re.DOTALL)
        assert len(json_blocks) == 1, f"{slug} must have exactly one fenced json block"
        sample = json.loads(json_blocks[0])
        for key in (
            "case_id",
            "total_returned_usd",
            "cash_near_ctr_count_8k_to_10k",
            "recommended_disposition",
        ):
            assert key in sample, f"{slug} JSON block missing key: {key}"
