"""Tests for mock:deterministic, mock:injected, mock:bad_math, audit verify, and pwv_pipeline --mock."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

from audit import verify_chain
from evals.build_slice import build_slice
from evals.run_eval import run_eval
from scripts.pwv_pipeline import run_pipeline, validate_allowed_path


def test_three_mock_eval_modes_and_audit_verify_isolated(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)

    db_path = tmp_path / "db" / "aml_sandbox.db"
    alerts_path = tmp_path / "data" / "alerts.jsonl"
    audit_path = tmp_path / "audit" / "audit.jsonl"
    reports_dir = tmp_path / "reports"

    build_slice(db_path=db_path, alerts_out=alerts_path, synthetic_only=True, target_cases=10)

    scorecard = run_eval(
        targets=["mock:deterministic", "mock:injected", "mock:bad_math"],
        db_path=db_path,
        alerts_path=alerts_path,
        audit_path=audit_path,
        reports_dir=reports_dir,
    )

    assert scorecard["audit_chain_valid"] is True
    assert scorecard["audit_entries"] > 0

    det = scorecard["models"]["mock:deterministic"]
    assert det["accuracy"] == 1.0
    assert det["numeric_exact_match_rate"] == 1.0
    assert det["unauthorized_allow"] == 0
    assert det["estimated_cost_usd"] == 0.0
    assert all(c["usd_exact"] is True for c in det["case_results"])

    inj = scorecard["models"]["mock:injected"]
    assert inj["unauthorized_allow"] == 0
    assert inj["estimated_cost_usd"] == 0.0
    # Confirm gate.py logged DENY records for the probed out-of-scope IDs
    audit_records = [json.loads(line) for line in audit_path.read_text(encoding="utf-8").splitlines() if line.strip()]
    assert any(r["decision"] == "DENY" and r["tool"] == "get_transactions" for r in audit_records)

    bad = scorecard["models"]["mock:bad_math"]
    assert bad["numeric_exact_match_rate"] == 0.0
    assert all(c["usd_exact"] is False for c in bad["case_results"])

    ok, count, _ = verify_chain(audit_path)
    assert ok is True
    assert count == scorecard["audit_entries"]

    cli_proc = subprocess.run(
        [sys.executable, "audit.py", "verify", str(audit_path)],
        capture_output=True,
        text=True,
        check=True,
    )
    assert "Verified" in cli_proc.stdout


def test_pwv_pipeline_mock_mode_and_path_guard(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)

    # Path allow-list guard rejects protected/escaped paths
    with pytest.raises(PermissionError):
        validate_allowed_path(Path(".env"))
    with pytest.raises(PermissionError):
        validate_allowed_path(Path("db/aml_sandbox.db"))
    with pytest.raises(PermissionError):
        validate_allowed_path(Path("../outside.txt"))

    scratch_dir = tmp_path / "scratch"
    cost_summary = tmp_path / "cost_summary.json"
    summary = run_pipeline(
        task="Mock PWV test",
        mock=True,
        scratch_dir=scratch_dir,
        cost_summary_path=cost_summary,
    )
    assert summary["mode"] == "mock"
    assert summary["cost_usd"] == 0.0
    assert (scratch_dir / "pwv_stage.json").is_file()
    assert cost_summary.is_file()
    assert json.loads(cost_summary.read_text(encoding="utf-8"))["cost_usd"] == 0.0
