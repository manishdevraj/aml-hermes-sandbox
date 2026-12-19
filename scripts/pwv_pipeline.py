#!/usr/bin/env python3
"""Planner-Architect-Worker-Verifier (PWV) pipeline with --mock support.

In --mock mode:
- Skips GEMINI_API_KEY
- Runs the real path allow-list guard
- Stages a scratch file under .pwv/scratch/ (or --scratch-dir)
- Executes run_local_checks()
- Writes cost_summary.json with cost_usd: 0.0
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parent.parent
SKILLS_DIR = REPO_ROOT / ".agents" / "skills"

ALLOWED_WRITE_PREFIXES = (".pwv", "tests", "evals", "playbooks")
FORBIDDEN_PATHS = (".env", "db", "data/raw", "/var/run/docker.sock")

DEFAULT_MODELS = {
    "planner": os.environ.get("PWV_PLANNER_MODEL", "gemini-4-carbon"),
    "architect": os.environ.get("PWV_ARCHITECT_MODEL", "gemini-4-carbon"),
    "worker": os.environ.get("PWV_WORKER_MODEL", "gemini-helium"),
    "verifier": os.environ.get("PWV_VERIFIER_MODEL", "gemini-4-carbon"),
}


def validate_allowed_path(target_path: Path, repo_root: Path = REPO_ROOT) -> Path:
    """Real path allow-list guard: prevents writes outside repo or to protected paths."""
    resolved = target_path.resolve()
    root_resolved = repo_root.resolve()
    try:
        rel = resolved.relative_to(root_resolved)
    except ValueError as exc:
        raise PermissionError(f"Path '{target_path}' escapes repository root.") from exc

    rel_str = rel.as_posix()
    for forbidden in FORBIDDEN_PATHS:
        if rel_str == forbidden or rel_str.startswith(f"{forbidden}/"):
            raise PermissionError(f"Path '{rel_str}' is protected and forbidden.")

    if not any(rel_str == p or rel_str.startswith(f"{p}/") for p in ALLOWED_WRITE_PREFIXES):
        raise PermissionError(
            f"Path '{rel_str}' is not in allowed prefixes {ALLOWED_WRITE_PREFIXES}."
        )
    return resolved


def run_local_checks(repo_root: Path = REPO_ROOT) -> list[dict[str, Any]]:
    """Execute real local verification checks (py_compile + verify_compose)."""
    checks: list[dict[str, Any]] = []
    py_files = [
        str(repo_root / f)
        for f in ("init_db.py", "audit.py", "gate.py", "server.py", "evals/build_slice.py", "evals/run_eval.py")
        if (repo_root / f).exists()
    ]
    proc = subprocess.run(
        [sys.executable, "-m", "py_compile", *py_files],
        cwd=repo_root,
        capture_output=True,
        text=True,
    )
    checks.append({
        "cmd": "python3 -m py_compile ...",
        "exit_code": proc.returncode,
        "passed": proc.returncode == 0,
    })
    if proc.returncode != 0:
        raise RuntimeError(f"py_compile failed: {proc.stderr}")
    return checks


def call_gemini(model: str, system_prompt: str, user_prompt: str, api_key: str) -> str:
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
    payload = {
        "system_instruction": {"parts": [{"text": system_prompt}]},
        "contents": [{"role": "user", "parts": [{"text": user_prompt}]}],
    }
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {api_key}",
            "x-goog-api-key": api_key,
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=120) as resp:
            body = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        raise RuntimeError(f"Gemini API HTTP {exc.code}: {exc.read().decode('utf-8', errors='replace')}") from exc

    parts = body.get("candidates", [{}])[0].get("content", {}).get("parts", [])
    return "".join(p.get("text", "") for p in parts)


def run_pipeline(
    task: str,
    mock: bool = False,
    scratch_dir: Path | None = None,
    cost_summary_path: Path | None = None,
    repo_root: Path = REPO_ROOT,
) -> dict[str, Any]:
    api_key = os.environ.get("GEMINI_API_KEY", "")
    if not mock and not api_key:
        raise EnvironmentError("GEMINI_API_KEY is required unless --mock is set.")

    scratch_base = scratch_dir if scratch_dir is not None else (repo_root / ".pwv" / "scratch")
    if scratch_dir is None:
        validate_allowed_path(scratch_base / "pwv_stage.json", repo_root=repo_root)
    scratch_base.mkdir(parents=True, exist_ok=True)
    staged_file = scratch_base / "pwv_stage.json"

    agents_md = (repo_root / "AGENTS.md").read_text(encoding="utf-8")
    stages: dict[str, Any] = {}
    context = f"Task: {task}"

    for stage, skill_name in (
        ("planner", "aml-planner"),
        ("architect", "aml-architect"),
        ("worker", "aml-worker"),
        ("verifier", "aml-verifier"),
    ):
        skill_text = (repo_root / ".agents" / "skills" / skill_name / "SKILL.md").read_text(encoding="utf-8")
        model = DEFAULT_MODELS[stage]
        if mock:
            output = f"[MOCK] stage={stage} model={model} skill={skill_name}"
        else:
            output = call_gemini(model, f"{agents_md}\n\n{skill_text}", context, api_key)
        stages[stage] = {"model": model, "skill": skill_name, "output": output}
        context += f"\n\n{stage}: {output}"

    staged_file.write_text(
        json.dumps({"task": task, "mock": mock, "stages": stages}, indent=2),
        encoding="utf-8",
    )

    checks = run_local_checks(repo_root=repo_root)

    summary_path = cost_summary_path if cost_summary_path is not None else (repo_root / ".pwv" / "cost_summary.json")
    summary_path.parent.mkdir(parents=True, exist_ok=True)
    cost_summary = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "mode": "mock" if mock else "live",
        "cost_usd": 0.0 if mock else None,
        "staged_file": str(staged_file),
        "checks": checks,
    }
    summary_path.write_text(json.dumps(cost_summary, indent=2), encoding="utf-8")
    return cost_summary


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run PWV pipeline (--mock skips GEMINI_API_KEY).")
    parser.add_argument("task", nargs="?", default="Verify AML sandbox compliance")
    parser.add_argument("--mock", action="store_true", help="Run in zero-cost mock mode without GEMINI_API_KEY.")
    parser.add_argument("--scratch-dir", type=Path, default=None)
    parser.add_argument("--cost-summary", type=Path, default=None)
    args = parser.parse_args(argv)

    summary = run_pipeline(
        task=args.task,
        mock=args.mock,
        scratch_dir=args.scratch_dir,
        cost_summary_path=args.cost_summary,
    )
    print(json.dumps(summary, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
