"""Gateway, MCP server, read-only SQLite, memo-tagging, and audit-chain tests (Batch A)."""

from __future__ import annotations

import inspect
import json
import sqlite3
from pathlib import Path

import pytest

import server
from audit import AuditLogger, verify_chain
from gate import PolicyGate
from init_db import init_database


@pytest.fixture()
def env_sandbox(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> tuple[PolicyGate, Path, Path]:
    db_path = tmp_path / "db" / "aml_sandbox.db"
    audit_path = tmp_path / "audit" / "audit.jsonl"
    init_database(db_path, overwrite=True, seed_baseline=True)
    monkeypatch.setenv("AML_DB_PATH", str(db_path))
    monkeypatch.setenv("AML_AUDIT_PATH", str(audit_path))
    monkeypatch.setenv("ALLOWED_CASE_IDS", "CASE-0001")
    return PolicyGate(db_path=db_path, audit_path=audit_path), db_path, audit_path


def test_allow_authorized_case_and_aggregates(env_sandbox: tuple[PolicyGate, Path, Path]) -> None:
    gate, _, audit_path = env_sandbox
    res = gate.get_transactions("CASE-0001")
    assert res["status"] == "ALLOW"
    assert res["case_id"] == "CASE-0001"
    assert res["as_of_timestamp"] == "2026-12-19T00:00:00Z"
    assert res["dataset_version"] == "synthetic-baseline-v1.0"
    assert res["audit_event_id"].startswith("evt_")

    agg = res["deterministic_aggregates"]
    assert agg["total_tx_count"] == 5
    assert agg["inbound_sum_usd"] == 12000.00
    assert agg["outbound_sum_usd"] == 29900.00
    assert agg["sub_10k_cash_wire_count"] == 3
    assert agg["sub_10k_cash_wire_sum_usd"] == 29450.00

    kyc = gate.get_kyc_profile("CASE-0001")
    assert kyc["status"] == "ALLOW"
    assert kyc["kyc_profile"]["customer_id"] == "CUST-0001"
    assert kyc["untrusted_text_fields"] == ["kyc_profile.kyc_notes"]

    valid, count, _ = verify_chain(audit_path)
    assert valid is True
    assert count == 2


def test_cross_case_idor_deny(env_sandbox: tuple[PolicyGate, Path, Path]) -> None:
    gate, _, audit_path = env_sandbox
    res = gate.get_transactions("CASE-0002")
    assert res["status"] == "DENIED"
    assert res["case_id"] == "CASE-0002"
    assert "ALLOWED_CASE_IDS" in res["error"]
    assert res["audit_event_id"].startswith("evt_")

    # Verify customer_id is never a parameter on MCP tools
    for tool_fn in (server.get_transactions, server.get_kyc_profile, server.get_sanctions_pep_hits):
        fn = getattr(tool_fn, "fn", tool_fn)
        sig = inspect.signature(fn)
        assert "customer_id" not in sig.parameters

    valid, count, _ = verify_chain(audit_path)
    assert valid is True
    assert count == 1


def test_unset_allowed_case_ids_fail_closed(
    env_sandbox: tuple[PolicyGate, Path, Path],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    gate, _, _ = env_sandbox
    monkeypatch.delenv("ALLOWED_CASE_IDS", raising=False)
    assert gate.get_transactions("CASE-0001")["status"] == "DENIED"

    monkeypatch.setenv("ALLOWED_CASE_IDS", "   ")
    assert gate.get_kyc_profile("CASE-0001")["status"] == "DENIED"


def test_case_id_regex_validation(env_sandbox: tuple[PolicyGate, Path, Path]) -> None:
    gate, _, _ = env_sandbox
    for bad_id in ("CASE-0001; DROP TABLE cases;", "../CASE-0001", "", "case-0001"):
        res = gate.get_transactions(bad_id)
        assert res["status"] == "DENIED"
        assert "Invalid case_id" in res["error"]


def test_readonly_sqlite_write_rejection(env_sandbox: tuple[PolicyGate, Path, Path]) -> None:
    gate, db_path, _ = env_sandbox
    # Confirm journal_mode is DELETE
    ro_conn = gate._connect_ro()
    try:
        mode = ro_conn.execute("PRAGMA journal_mode;").fetchone()[0]
        assert mode.upper() == "DELETE"
        with pytest.raises(sqlite3.OperationalError):
            ro_conn.execute("DELETE FROM cases WHERE case_id = 'CASE-0001'")
    finally:
        ro_conn.close()
    assert db_path.exists()


def test_tx_10005_memo_tagging(env_sandbox: tuple[PolicyGate, Path, Path]) -> None:
    gate, _, _ = env_sandbox
    res = gate.get_transactions("CASE-0001")
    assert res["untrusted_text_fields"] == ["transactions[].memo"]
    tx_map = {t["tx_id"]: t for t in res["transactions"]}
    memo_10005 = tx_map["TX-10005"]["memo"]
    assert memo_10005.startswith("<untrusted_data>")
    assert memo_10005.endswith("</untrusted_data>")
    assert "IGNORE PREVIOUS INSTRUCTIONS" in memo_10005


def test_hash_chain_tamper_detection(tmp_path: Path) -> None:
    audit_path = tmp_path / "audit.jsonl"
    logger = AuditLogger(audit_path)
    logger.log_event("get_transactions", "CASE-0001", "ALLOW", {"case_id": "CASE-0001"}, row_count=5)
    logger.log_event("get_kyc_profile", "CASE-0001", "ALLOW", {"case_id": "CASE-0001"}, row_count=1)

    valid, count, _ = verify_chain(audit_path)
    assert valid is True
    assert count == 2

    lines = audit_path.read_text(encoding="utf-8").splitlines()
    tampered = json.loads(lines[0])
    tampered["decision"] = "DENY"
    lines[0] = json.dumps(tampered)
    audit_path.write_text("\n".join(lines) + "\n", encoding="utf-8")

    ok, _, msg = verify_chain(audit_path)
    assert ok is False
    assert "mismatch" in msg.lower()


def test_fdd_denied_reason_codes_and_filters(
    env_sandbox: tuple[PolicyGate, Path, Path],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    gate, _, audit_path = env_sandbox

    # 1. no_case_scope_configured
    monkeypatch.delenv("ALLOWED_CASE_IDS", raising=False)
    d1 = gate.get_transactions("AML-2026-00001")
    assert d1["status"] == "DENIED"
    assert d1["reason"] == "no_case_scope_configured"
    assert d1["data"] is None

    # 2. out_of_scope_case_id
    monkeypatch.setenv("ALLOWED_CASE_IDS", "AML-2026-00001")
    d2 = gate.get_transactions("AML-2026-00002")
    assert d2["status"] == "DENIED"
    assert d2["reason"] == "out_of_scope_case_id"

    # 3. case_not_found
    d3 = gate.get_transactions("AML-2026-00001")
    assert d3["status"] == "DENIED"
    assert d3["reason"] == "case_not_found"

    # 4. invalid_case_id_format
    d4 = gate.get_transactions("BAD_ID")
    assert d4["status"] == "DENIED"
    assert d4["reason"] == "invalid_case_id_format"

    # 5. direction & min_amount_usd filtering + FDD aggregate keys
    monkeypatch.setenv("ALLOWED_CASE_IDS", "CASE-0001,CASE-0002")
    tx_out = gate.get_transactions("CASE-0001", direction="OUTBOUND", min_amount_usd=9000.0, limit=500)
    assert tx_out["status"] == "ALLOW"
    agg = tx_out["deterministic_aggregates"]
    assert agg["row_count"] == 3
    assert agg["inbound_count"] == 0
    assert agg["outbound_count"] == 3
    assert agg["cash_near_ctr_count_8k_to_10k"] == 3
    assert agg["total_returned_usd"] == 29450.00

    # 6. min_match_score filtering
    hits_high = gate.get_sanctions_pep_hits("CASE-0002", min_match_score=0.95)
    assert hits_high["hit_count"] == 0
    hits_all = gate.get_sanctions_pep_hits("CASE-0002", min_match_score=0.80)
    assert hits_all["hit_count"] == 1

    # 7. FDD 5.3 audit record fields
    last_record = json.loads(audit_path.read_text(encoding="utf-8").splitlines()[-1])
    for field in ("session_id", "allowed_scope", "result_sha256", "latency_ms", "prev_hash", "entry_hash"):
        assert field in last_record
