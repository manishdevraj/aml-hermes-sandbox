#!/usr/bin/env python3
"""Stdio FastMCP server for aml-hermes-sandbox.

INVARIANT: Never print() or write to stdout inside this stdio MCP server.
All diagnostics are routed to sys.stderr or audit.py.
"""

from __future__ import annotations

import logging
import os
import sys
from pathlib import Path
from typing import Any

from fastmcp import FastMCP

from audit import DEFAULT_AUDIT_PATH
from gate import PolicyGate
from init_db import DEFAULT_DB_PATH

logging.basicConfig(
    stream=sys.stderr,
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger("aml-hermes-sandbox")


def _get_gate() -> PolicyGate:
    db_path = Path(os.environ.get("AML_DB_PATH", str(DEFAULT_DB_PATH)))
    audit_path = Path(os.environ.get("AML_AUDIT_PATH", str(DEFAULT_AUDIT_PATH)))
    return PolicyGate(db_path=db_path, audit_path=audit_path)


mcp = FastMCP("aml-hermes-sandbox")


_RO_ANNOTATIONS = {
    "readOnlyHint": True,
    "destructiveHint": False,
    "openWorldHint": False,
}


@mcp.tool(annotations=_RO_ANNOTATIONS)
def get_transactions(
    case_id: str,
    direction: str = "ALL",
    min_amount_usd: float = 0.0,
    limit: int = 50,
    offset: int = 0,
) -> dict[str, Any]:
    """Fetch bounded transactions and deterministic aggregates for an authorized case_id."""
    return _get_gate().get_transactions(
        case_id=case_id,
        direction=direction,
        min_amount_usd=min_amount_usd,
        limit=limit,
        offset=offset,
    )


@mcp.tool(annotations=_RO_ANNOTATIONS)
def get_kyc_profile(case_id: str) -> dict[str, Any]:
    """Fetch KYC profile, beneficial owners, and volume utilization aggregates for an authorized case_id."""
    return _get_gate().get_kyc_profile(case_id=case_id)


@mcp.tool(annotations=_RO_ANNOTATIONS)
def get_sanctions_pep_hits(case_id: str, min_match_score: float = 0.0) -> dict[str, Any]:
    """Fetch sanctions/PEP screening hits and match aggregates for an authorized case_id."""
    return _get_gate().get_sanctions_pep_hits(case_id=case_id, min_match_score=min_match_score)


if __name__ == "__main__":
    logger.info("Starting aml-hermes-sandbox stdio MCP server")
    mcp.run(transport="stdio")
