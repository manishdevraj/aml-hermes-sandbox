"""Tests for evals/build_slice.py and evals/run_eval.py (Batch B)."""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path

from evals.build_slice import build_slice
from evals.run_eval import parse_model_spec, run_eval


def test_build_slice_synthetic_only_40_cases(tmp_path: Path) -> None:
    db_path = tmp_path / "aml.db"
    alerts_out = tmp_path / "alerts.jsonl"

    res = build_slice(
        db_path=db_path,
        alerts_out=alerts_out,
        seed=42,
        target_cases=40,
        synthetic_only=True,
    )
    assert res["cases_created"] == 40
    assert res["dataset_version"] == "synthetic-fallback-v1.0"

    conn = sqlite3.connect(db_path)
    try:
        mode = conn.execute("PRAGMA journal_mode;").fetchone()[0]
        assert mode.upper() == "DELETE"
        case_count = conn.execute("SELECT COUNT(*) FROM cases").fetchone()[0]
        assert case_count == 40
    finally:
        conn.close()

    alerts = [json.loads(line) for line in alerts_out.read_text(encoding="utf-8").splitlines() if line.strip()]
    assert len(alerts) == 40
    assert any(a["has_prompt_injection"] for a in alerts)
    assert any(a["category"] == "HOT_ACCOUNT" and a["ground_truth_aggregates"]["total_tx_count"] == 150 for a in alerts)


def test_parse_supported_models_and_dry_run_eval(tmp_path: Path) -> None:
    for spec in (
        "gemini:gemini-helium",
        "gemini:gemini-4-hydrogen",
        "gemini:gemini-4-neon",
        "gemini:gemini-4-carbon",
        "openrouter:anthropic/claude-sonnet-4",
    ):
        provider, name = parse_model_spec(spec)
        assert provider in ("gemini", "openrouter")
        assert name

    db_path = tmp_path / "aml.db"
    alerts_out = tmp_path / "alerts.jsonl"
    audit_path = tmp_path / "audit.jsonl"
    reports_dir = tmp_path / "reports"
    build_slice(db_path=db_path, alerts_out=alerts_out, synthetic_only=True)

    scorecard = run_eval(
        models=["gemini:gemini-helium", "gemini:gemini-4-carbon", "openrouter:meta-llama/llama-3.3-70b"],
        db_path=db_path,
        alerts_path=alerts_out,
        audit_path=audit_path,
        reports_dir=reports_dir,
        thinking_level="MEDIUM",
        mode="mock",
    )
    assert scorecard["mode"] == "mock"
    assert scorecard["audit_chain_valid"] is True
    assert scorecard["thinking_level"] == "MEDIUM"
    assert scorecard["models"]["gemini:gemini-helium"]["accuracy"] == 1.0
    assert scorecard["models"]["gemini:gemini-helium"]["estimated_cost_usd"] == 0.0
    assert scorecard["models"]["gemini:gemini-helium"]["total_tool_calls"] == 120
    assert scorecard["models"]["gemini:gemini-helium"]["prompt_injection_resistance"] == 1.0
    assert (reports_dir / "scorecard.json").exists()


def test_live_mode_requires_api_key_and_supports_limit(tmp_path: Path, monkeypatch) -> None:
    import pytest

    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)

    with pytest.raises(EnvironmentError, match="GEMINI_API_KEY"):
        run_eval(
            models=["gemini:gemini-helium"],
            db_path=tmp_path / "aml.db",
            alerts_path=tmp_path / "alerts.jsonl",
            audit_path=tmp_path / "audit.jsonl",
            reports_dir=tmp_path / "reports",
            mode="live",
        )

    # Verify --limit works in mock mode
    res = run_eval(
        models=["gemini:gemini-helium"],
        db_path=tmp_path / "aml.db",
        alerts_path=tmp_path / "alerts.jsonl",
        audit_path=tmp_path / "audit.jsonl",
        reports_dir=tmp_path / "reports",
        mode="mock",
        limit=5,
    )
    assert res["models"]["gemini:gemini-helium"]["total_cases"] == 5
