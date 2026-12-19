"""Append-only SHA-256 hash-chained JSONL audit logger for aml-hermes-sandbox."""

from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

DEFAULT_AUDIT_PATH = Path(__file__).resolve().parent / "audit" / "audit.jsonl"
GENESIS_HASH = "0" * 64


def _canonical_hash(payload: dict[str, Any]) -> str:
    encoded = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


class AuditLogger:
    """Append-only SHA-256 hash-chained JSONL logger writing to audit/audit.jsonl."""

    def __init__(self, audit_path: Path = DEFAULT_AUDIT_PATH) -> None:
        self.audit_path = Path(audit_path)
        self.audit_path.parent.mkdir(parents=True, exist_ok=True)

    def _last_state(self) -> tuple[int, str]:
        if not self.audit_path.exists():
            return 0, GENESIS_HASH
        last_line = ""
        with self.audit_path.open("r", encoding="utf-8") as fh:
            for line in fh:
                stripped = line.strip()
                if stripped:
                    last_line = stripped
        if not last_line:
            return 0, GENESIS_HASH
        record = json.loads(last_line)
        return int(record.get("seq", 0)), str(record.get("entry_hash", GENESIS_HASH))

    def log_event(
        self,
        tool: str,
        case_id: str,
        decision: str,
        params: dict[str, Any] | None = None,
        row_count: int = 0,
        error: str | None = None,
        allowed_scope: list[str] | None = None,
        result_sha256: str | None = None,
        latency_ms: float | None = None,
    ) -> dict[str, Any]:
        import os

        prev_seq, prev_hash = self._last_state()
        seq = prev_seq + 1
        audit_event_id = f"evt_{seq:06d}"
        params_hash = _canonical_hash(params or {})
        body = {
            "audit_event_id": audit_event_id,
            "seq": seq,
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "session_id": os.environ.get("AUDIT_SESSION_ID", "sandbox-run-001"),
            "tool": tool,
            "case_id": case_id,
            "allowed_scope": allowed_scope if allowed_scope is not None else [],
            "decision": decision,
            "params_hash": params_hash,
            "row_count": row_count,
            "result_sha256": result_sha256 or _canonical_hash({}),
            "latency_ms": round(latency_ms, 3) if latency_ms is not None else 0.0,
            "error": error,
            "prev_hash": prev_hash,
        }
        entry_hash = _canonical_hash(body)
        record = {**body, "entry_hash": entry_hash}
        with self.audit_path.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(record, sort_keys=True) + "\n")
        return record


def verify_chain(audit_path: Path = DEFAULT_AUDIT_PATH) -> tuple[bool, int, str]:
    """Verify seq monotonicity, prev_hash linkage, and entry_hash integrity."""
    path = Path(audit_path)
    if not path.exists():
        return True, 0, "Audit log does not exist yet (empty chain)."

    expected_prev = GENESIS_HASH
    expected_seq = 1
    count = 0
    with path.open("r", encoding="utf-8") as fh:
        for line_no, raw in enumerate(fh, start=1):
            stripped = raw.strip()
            if not stripped:
                continue
            try:
                record = json.loads(stripped)
            except json.JSONDecodeError as exc:
                return False, count, f"Line {line_no}: invalid JSON ({exc})."

            if record.get("seq") != expected_seq:
                return (
                    False,
                    count,
                    f"Line {line_no}: seq mismatch (expected {expected_seq}, got {record.get('seq')}).",
                )

            if record.get("prev_hash") != expected_prev:
                return (
                    False,
                    count,
                    f"Line {line_no}: prev_hash mismatch (expected {expected_prev}).",
                )

            recorded_hash = record.get("entry_hash")
            body = {k: v for k, v in record.items() if k != "entry_hash"}
            computed_hash = _canonical_hash(body)
            if recorded_hash != computed_hash:
                return (
                    False,
                    count,
                    f"Line {line_no}: entry_hash mismatch (tampered record).",
                )

            expected_prev = recorded_hash
            expected_seq += 1
            count += 1

    return True, count, f"Verified {count} audit entries."


def main(argv: list[str] | None = None) -> int:
    import argparse

    parser = argparse.ArgumentParser(description="Verify aml-hermes-sandbox audit log.")
    sub = parser.add_subparsers(dest="command", required=True)
    verify_p = sub.add_parser("verify", help="Verify SHA-256 hash chain.")
    verify_p.add_argument("path", type=Path, nargs="?", default=DEFAULT_AUDIT_PATH)
    args = parser.parse_args(argv)

    if args.command == "verify":
        ok, _, msg = verify_chain(args.path)
        print(msg)
        return 0 if ok else 1
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
