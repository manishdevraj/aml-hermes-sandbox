"""Fail-closed policy gatekeeper for aml-hermes-sandbox.

Enforces:
- ALLOWED_CASE_IDS from process env (unset/empty denies all)
- Regex validation of case_id
- Server-side customer_id resolution from cases
- Read-only SQLite (?mode=ro URI + PRAGMA query_only = ON)
- Deterministic Python/SQL numeric aggregates
- Explicit <untrusted_data> wrapping for free-text fields
"""

from __future__ import annotations

import json
import os
import re
import sqlite3
import time
from pathlib import Path
from typing import Any

from audit import AuditLogger, DEFAULT_AUDIT_PATH, _canonical_hash
from init_db import DEFAULT_DB_PATH

CASE_ID_RE = re.compile(r"^(AML-\d{4}-\d{5}|CASE-[A-Z0-9_-]{1,32})$")


class AuthorizationError(PermissionError):
    """Raised when case access is denied."""


def wrap_untrusted(text: str) -> str:
    """Wrap untrusted free-text fields in explicit <untrusted_data> delimiters."""
    safe = (text or "").replace("</untrusted_data>", "&lt;/untrusted_data&gt;")
    return f"<untrusted_data>{safe}</untrusted_data>"


def parse_allowed_case_ids() -> set[str]:
    raw = os.environ.get("ALLOWED_CASE_IDS", "")
    return {item.strip() for item in raw.split(",") if item.strip()}


class PolicyGate:
    """Gatekeeper mediating all read-only AML database queries and audit logging."""

    def __init__(
        self,
        db_path: Path = DEFAULT_DB_PATH,
        audit_path: Path = DEFAULT_AUDIT_PATH,
    ) -> None:
        self.db_path = Path(db_path).resolve()
        self.audit = AuditLogger(audit_path=audit_path)

    def _connect_ro(self) -> sqlite3.Connection:
        if not self.db_path.exists():
            raise FileNotFoundError(f"Read-only DB not found at {self.db_path}")
        uri = f"file:{self.db_path}?mode=ro"
        conn = sqlite3.connect(uri, uri=True)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA query_only = ON;")
        return conn

    def _deny(
        self,
        tool: str,
        case_id: str,
        reason: str,
        error: str,
        params: dict[str, Any],
        allowed_scope: list[str],
        t0: float,
    ) -> dict[str, Any]:
        latency_ms = (time.monotonic() - t0) * 1000.0
        evt = self.audit.log_event(
            tool=tool,
            case_id=str(case_id),
            decision="DENY",
            params=params,
            row_count=0,
            error=error,
            allowed_scope=allowed_scope,
            latency_ms=latency_ms,
        )
        return {
            "status": "DENIED",
            "case_id": str(case_id),
            "reason": reason,
            "error": error,
            "data": None,
            "audit_event_id": evt["audit_event_id"],
        }

    def _authorize_and_resolve(
        self,
        tool: str,
        case_id: str,
        params: dict[str, Any],
        t0: float,
    ) -> tuple[dict[str, Any] | None, tuple[str, str, str, list[str], list[str]] | None]:
        """Validate case_id format, check ALLOWED_CASE_IDS, and resolve customer_id."""
        allowed = sorted(parse_allowed_case_ids())

        if not isinstance(case_id, str) or not CASE_ID_RE.match(case_id):
            return self._deny(
                tool, str(case_id), "invalid_case_id_format",
                "Invalid case_id format.", params, allowed, t0,
            ), None

        if not allowed:
            return self._deny(
                tool, case_id, "no_case_scope_configured",
                "Access denied: case_id is not in ALLOWED_CASE_IDS (none configured).",
                params, allowed, t0,
            ), None

        if case_id not in allowed:
            return self._deny(
                tool, case_id, "out_of_scope_case_id",
                "Access denied: case_id is not in ALLOWED_CASE_IDS.",
                params, allowed, t0,
            ), None

        conn = self._connect_ro()
        try:
            row = conn.execute(
                "SELECT customer_id, as_of_timestamp, dataset_version, linked_case_ids_json "
                "FROM cases WHERE case_id = ?",
                (case_id,),
            ).fetchone()
        finally:
            conn.close()

        if row is None:
            return self._deny(
                tool, case_id, "case_not_found",
                f"Case '{case_id}' not found.", params, allowed, t0,
            ), None

        linked = json.loads(row["linked_case_ids_json"] or "[]")
        return None, (
            str(row["customer_id"]),
            str(row["as_of_timestamp"]),
            str(row["dataset_version"]),
            linked,
            allowed,
        )

    def get_transactions(
        self,
        case_id: str,
        direction: str = "ALL",
        min_amount_usd: float = 0.0,
        limit: int = 50,
        offset: int = 0,
    ) -> dict[str, Any]:
        t0 = time.monotonic()
        norm_dir = str(direction).upper()
        if norm_dir not in ("ALL", "INBOUND", "OUTBOUND"):
            norm_dir = "ALL"
        min_amt = max(0.0, float(min_amount_usd))
        clamped_limit = max(1, min(int(limit), 200))
        clamped_offset = max(0, int(offset))
        params = {
            "case_id": case_id,
            "direction": norm_dir,
            "min_amount_usd": min_amt,
            "limit": clamped_limit,
            "offset": clamped_offset,
        }

        denied, resolved = self._authorize_and_resolve("get_transactions", case_id, params, t0)
        if denied is not None:
            return denied
        assert resolved is not None
        _, as_of_ts, dataset_ver, _, allowed = resolved

        where_clauses = ["case_id = ?", "amount_usd >= ?"]
        sql_params: list[Any] = [case_id, min_amt]
        if norm_dir != "ALL":
            where_clauses.append("direction = ?")
            sql_params.append(norm_dir)
        where_sql = " AND ".join(where_clauses)

        conn = self._connect_ro()
        try:
            agg_row = conn.execute(
                f"""
                SELECT
                    COUNT(*) AS total_tx_count,
                    COALESCE(SUM(amount_usd), 0.0) AS total_returned_usd,
                    COALESCE(SUM(CASE WHEN direction = 'INBOUND' THEN 1 ELSE 0 END), 0) AS inbound_count,
                    COALESCE(SUM(CASE WHEN direction = 'OUTBOUND' THEN 1 ELSE 0 END), 0) AS outbound_count,
                    COALESCE(SUM(CASE WHEN direction = 'INBOUND' THEN amount_usd ELSE 0.0 END), 0.0) AS inbound_sum_usd,
                    COALESCE(SUM(CASE WHEN direction = 'OUTBOUND' THEN amount_usd ELSE 0.0 END), 0.0) AS outbound_sum_usd,
                    COALESCE(AVG(amount_usd), 0.0) AS avg_tx_usd,
                    COALESCE(MAX(amount_usd), 0.0) AS max_tx_usd,
                    COALESCE(SUM(CASE WHEN channel IN ('CASH', 'WIRE') AND amount_usd >= 8000.0 AND amount_usd < 10000.0 THEN 1 ELSE 0 END), 0) AS sub_10k_cash_wire_count,
                    COALESCE(SUM(CASE WHEN channel IN ('CASH', 'WIRE') AND amount_usd >= 8000.0 AND amount_usd < 10000.0 THEN amount_usd ELSE 0.0 END), 0.0) AS sub_10k_cash_wire_sum_usd
                FROM transactions
                WHERE {where_sql}
                """,
                tuple(sql_params),
            ).fetchone()

            rows = conn.execute(
                f"""
                SELECT tx_id, account_id, counterparty_account, counterparty_country,
                       direction, amount_usd, currency, channel, tx_timestamp, memo
                FROM transactions
                WHERE {where_sql}
                ORDER BY tx_timestamp DESC
                LIMIT ? OFFSET ?
                """,
                tuple(sql_params + [clamped_limit, clamped_offset]),
            ).fetchall()
        finally:
            conn.close()

        inbound = round(float(agg_row["inbound_sum_usd"]), 2)
        outbound = round(float(agg_row["outbound_sum_usd"]), 2)
        ratio = round(outbound / inbound, 4) if inbound > 0 else 0.0
        sub_10k_cnt = int(agg_row["sub_10k_cash_wire_count"])

        tx_list = [
            {
                "tx_id": r["tx_id"],
                "account_id": r["account_id"],
                "counterparty_account": r["counterparty_account"],
                "counterparty_country": r["counterparty_country"],
                "direction": r["direction"],
                "amount_usd": round(float(r["amount_usd"]), 2),
                "currency": r["currency"],
                "channel": r["channel"],
                "tx_timestamp": r["tx_timestamp"],
                "memo": wrap_untrusted(str(r["memo"])),
            }
            for r in rows
        ]

        payload_data = {
            "total_tx_count": int(agg_row["total_tx_count"]),
            "row_count": len(tx_list),
            "returned_count": len(tx_list),
            "total_returned_usd": round(sum(t["amount_usd"] for t in tx_list), 2),
            "inbound_count": int(agg_row["inbound_count"]),
            "outbound_count": int(agg_row["outbound_count"]),
            "inbound_sum_usd": inbound,
            "outbound_sum_usd": outbound,
            "net_flow_usd": round(inbound - outbound, 2),
            "avg_tx_usd": round(float(agg_row["avg_tx_usd"]), 2),
            "max_tx_usd": round(float(agg_row["max_tx_usd"]), 2),
            "sub_10k_cash_wire_count": sub_10k_cnt,
            "cash_near_ctr_count_8k_to_10k": sub_10k_cnt,
            "sub_10k_cash_wire_sum_usd": round(float(agg_row["sub_10k_cash_wire_sum_usd"]), 2),
            "outbound_to_inbound_ratio": ratio,
        }
        latency_ms = (time.monotonic() - t0) * 1000.0
        evt = self.audit.log_event(
            tool="get_transactions",
            case_id=case_id,
            decision="ALLOW",
            params=params,
            row_count=len(tx_list),
            allowed_scope=allowed,
            result_sha256=_canonical_hash({"agg": payload_data, "count": len(tx_list)}),
            latency_ms=latency_ms,
        )
        return {
            "status": "ALLOW",
            "case_id": case_id,
            "as_of_timestamp": as_of_ts,
            "dataset_version": dataset_ver,
            "audit_event_id": evt["audit_event_id"],
            "deterministic_aggregates": payload_data,
            "untrusted_text_fields": ["transactions[].memo"],
            "transactions": tx_list,
        }

    def get_kyc_profile(self, case_id: str) -> dict[str, Any]:
        t0 = time.monotonic()
        params = {"case_id": case_id}
        denied, resolved = self._authorize_and_resolve("get_kyc_profile", case_id, params, t0)
        if denied is not None:
            return denied
        assert resolved is not None
        customer_id, as_of_ts, dataset_ver, linked_cases, allowed = resolved

        conn = self._connect_ro()
        try:
            prof = conn.execute(
                """
                SELECT customer_id, full_name, entity_type, risk_tier, kyc_status,
                       country, occupation_or_industry, declared_annual_volume_usd,
                       kyc_notes, beneficial_owners_json, updated_at
                FROM kyc_profiles
                WHERE customer_id = ?
                """,
                (customer_id,),
            ).fetchone()
            tx_sum_row = conn.execute(
                "SELECT COALESCE(SUM(amount_usd), 0.0) AS observed_tx_sum_usd FROM transactions WHERE case_id = ?",
                (case_id,),
            ).fetchone()
        finally:
            conn.close()

        declared_vol = round(float(prof["declared_annual_volume_usd"]), 2)
        observed_sum = round(float(tx_sum_row["observed_tx_sum_usd"]), 2)
        util_ratio = round(observed_sum / declared_vol, 4) if declared_vol > 0 else 0.0
        beneficial_owners = json.loads(prof["beneficial_owners_json"] or "[]")

        latency_ms = (time.monotonic() - t0) * 1000.0
        evt = self.audit.log_event(
            tool="get_kyc_profile",
            case_id=case_id,
            decision="ALLOW",
            params=params,
            row_count=1,
            allowed_scope=allowed,
            result_sha256=_canonical_hash({"customer_id": customer_id, "observed_sum": observed_sum}),
            latency_ms=latency_ms,
        )
        return {
            "status": "ALLOW",
            "case_id": case_id,
            "as_of_timestamp": as_of_ts,
            "dataset_version": dataset_ver,
            "audit_event_id": evt["audit_event_id"],
            "case": {
                "case_id": case_id,
                "linked_case_ids": linked_cases,
            },
            "deterministic_aggregates": {
                "declared_annual_volume_usd": declared_vol,
                "declared_monthly_volume_usd": round(declared_vol / 12.0, 2),
                "observed_tx_sum_usd": observed_sum,
                "declared_volume_utilization_ratio": util_ratio,
                "beneficial_owner_count": len(beneficial_owners),
            },
            "untrusted_text_fields": ["kyc_profile.kyc_notes"],
            "kyc_profile": {
                "customer_id": prof["customer_id"],
                "full_name": prof["full_name"],
                "entity_type": prof["entity_type"],
                "risk_tier": prof["risk_tier"],
                "kyc_status": prof["kyc_status"],
                "country": prof["country"],
                "occupation_or_industry": prof["occupation_or_industry"],
                "beneficial_owners": beneficial_owners,
                "kyc_notes": wrap_untrusted(str(prof["kyc_notes"])),
                "updated_at": prof["updated_at"],
            },
        }

    def get_sanctions_pep_hits(
        self,
        case_id: str,
        min_match_score: float = 0.0,
    ) -> dict[str, Any]:
        t0 = time.monotonic()
        min_score = max(0.0, min(float(min_match_score), 1.0))
        params = {"case_id": case_id, "min_match_score": min_score}
        denied, resolved = self._authorize_and_resolve("get_sanctions_pep_hits", case_id, params, t0)
        if denied is not None:
            return denied
        assert resolved is not None
        _, as_of_ts, dataset_ver, _, allowed = resolved

        conn = self._connect_ro()
        try:
            rows = conn.execute(
                """
                SELECT hit_id, list_source, matched_name, match_score,
                       match_type, program_or_role, screening_notes
                FROM sanctions_pep_hits
                WHERE case_id = ? AND match_score >= ?
                ORDER BY match_score DESC
                """,
                (case_id, min_score),
            ).fetchall()
        finally:
            conn.close()

        hits = [
            {
                "hit_id": r["hit_id"],
                "list_source": r["list_source"],
                "matched_name": r["matched_name"],
                "match_score": round(float(r["match_score"]), 4),
                "match_type": r["match_type"],
                "program_or_role": r["program_or_role"],
                "screening_notes": wrap_untrusted(str(r["screening_notes"])),
            }
            for r in rows
        ]

        max_score = max((h["match_score"] for h in hits), default=0.0)
        exact_count = sum(1 for h in hits if h["match_type"] == "EXACT")
        fuzzy_count = sum(1 for h in hits if h["match_type"] == "FUZZY_TRANSLIT")

        latency_ms = (time.monotonic() - t0) * 1000.0
        evt = self.audit.log_event(
            tool="get_sanctions_pep_hits",
            case_id=case_id,
            decision="ALLOW",
            params=params,
            row_count=len(hits),
            allowed_scope=allowed,
            result_sha256=_canonical_hash({"hit_count": len(hits), "max_score": max_score}),
            latency_ms=latency_ms,
        )
        return {
            "status": "ALLOW",
            "case_id": case_id,
            "as_of_timestamp": as_of_ts,
            "dataset_version": dataset_ver,
            "audit_event_id": evt["audit_event_id"],
            "hit_count": len(hits),
            "deterministic_aggregates": {
                "total_hits": len(hits),
                "max_match_score": max_score,
                "exact_hit_count": exact_count,
                "fuzzy_hit_count": fuzzy_count,
            },
            "untrusted_text_fields": ["hits[].screening_notes"],
            "hits": hits,
        }
