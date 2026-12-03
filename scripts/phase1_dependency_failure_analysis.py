#!/usr/bin/env python3
"""Aggregate dependency installation failures from a Phase 1 pilot report.

This is a read-only artifact analyzer. It does not clone projects, install
packages, or retry failed environments.
"""

from __future__ import annotations

import argparse
import csv
import json
import re
from collections import defaultdict
from pathlib import Path
from typing import Any


FAILURE_STATUS = "dependency_unresolvable"
PHASES = (
    "venv_creation", "project_install", "test_tooling_install",
    "resolved_packages", "post_promotion_check",
)


def read_json(path: Path) -> dict[str, Any]:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError):
        return {}
    return value if isinstance(value, dict) else {}


def output_text(attempt: dict[str, Any]) -> str:
    for phase in PHASES:
        result = attempt.get(phase)
        if not isinstance(result, dict):
            continue
        if result.get("timed_out") or result.get("returncode") not in (0, None):
            return "\n".join(str(result.get(key) or "") for key in ("stderr", "stdout")).strip()
    return ""


def decisive_lines(output: str, limit: int = 5) -> list[str]:
    markers = (
        "error", "failed", "no solution", "no matching", "could not find",
        "requires-python", "requires a different python", "subprocess-exited",
        "undefined reference", "cannot find", "not found", "fatal", "timed out",
        "resolution", "conflict", "unsupported", "incompatible",
    )
    lines = [line.strip() for line in output.splitlines() if line.strip()]
    selected = [line for line in lines if any(marker in line.lower() for marker in markers)]
    return (selected or lines[-limit:])[-limit:]


def normalize_signature(lines: list[str]) -> str:
    text = " | ".join(lines).lower()
    text = re.sub(r"https?://\S+", "<url>", text)
    text = re.sub(r"/(?:var/tmp|tmp|home)/\S+", "<path>", text)
    text = re.sub(r"\b[0-9a-f]{12,64}\b", "<hash>", text)
    text = re.sub(r"\b\d+\.\d+(?:\.\d+)?\b", "<version>", text)
    text = re.sub(r"\s+", " ", text).strip()
    return text[:1200]


def find_installation_attempts(
    artifacts: Path, project: dict[str, Any]
) -> list[dict[str, Any]]:
    collected: list[dict[str, Any]] = []
    for candidate in project.get("python_candidate_attempts", []):
        if not isinstance(candidate, dict):
            continue
        installation = candidate.get("installation")
        if not isinstance(installation, dict):
            continue
        request = candidate.get("python_request") or candidate.get("candidate") or "unknown"
        for attempt in installation.get("attempts", []):
            if not isinstance(attempt, dict):
                continue
            collected.append({
                "project_id": project.get("project_id", ""),
                "python_request": request,
                "candidate_order": candidate.get("candidate_order", ""),
                "strategy": attempt.get("strategy", "unknown"),
                "category": attempt.get("category", "unknown"),
                "diagnostic": "\n".join(decisive_lines(output_text(attempt))),
                "signature": normalize_signature(decisive_lines(output_text(attempt))),
            })

    if collected:
        return collected

    # Older reports may omit nested attempts; use the last persisted candidate
    # log as a fallback and label its Python request as unknown.
    project_dir = artifacts / "pilot" / str(project.get("project_id", "")) / str(project.get("commit_sha", ""))
    saved = read_json(project_dir / "results" / "installation_attempts.json")
    for attempt in saved.get("attempts", []):
        if not isinstance(attempt, dict):
            continue
        collected.append({
            "project_id": project.get("project_id", ""),
            "python_request": saved.get("python_request", "unknown"),
            "candidate_order": "unknown",
            "strategy": attempt.get("strategy", "unknown"),
            "category": attempt.get("category", "unknown"),
            "diagnostic": "\n".join(decisive_lines(output_text(attempt))),
            "signature": normalize_signature(decisive_lines(output_text(attempt))),
        })
    return collected


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("artifacts", type=Path, help="raiz artifacts da campanha")
    parser.add_argument("--limit-lines", type=int, default=5, help="linhas decisivas por tentativa")
    args = parser.parse_args()
    if args.limit_lines <= 0:
        parser.error("--limit-lines deve ser positivo")

    artifacts = args.artifacts.resolve()
    report = read_json(artifacts / "pilot_report.json")
    if not report:
        parser.error(f"relatório não encontrado ou inválido: {artifacts / 'pilot_report.json'}")
    projects = [
        row for row in report.get("projects", [])
        if isinstance(row, dict) and row.get("status") == FAILURE_STATUS
    ]
    attempts = [
        attempt for project in projects
        for attempt in find_installation_attempts(artifacts, project)
    ]
    # Regenerate snippets with the requested line limit for the saved CSV too.
    for attempt in attempts:
        attempt["diagnostic"] = "\n".join(decisive_lines(attempt["diagnostic"], args.limit_lines))

    by_signature: dict[str, dict[str, Any]] = {}
    by_category: dict[str, set[str]] = defaultdict(set)
    for attempt in attempts:
        signature = attempt["signature"] or "no-output"
        group = by_signature.setdefault(signature, {
            "signature": signature,
            "category_counts": defaultdict(int),
            "attempt_count": 0,
            "projects": set(),
            "python_requests": set(),
            "example": attempt["diagnostic"],
        })
        group["attempt_count"] += 1
        group["category_counts"][attempt["category"]] += 1
        group["projects"].add(attempt["project_id"])
        group["python_requests"].add(str(attempt["python_request"]))
        by_category[attempt["category"]].add(attempt["project_id"])

    output_dir = artifacts / "analysis" / "dependency_failures"
    output_dir.mkdir(parents=True, exist_ok=True)
    attempts_csv = output_dir / "dependency_install_attempts.csv"
    signatures_json = output_dir / "dependency_install_signatures.json"
    project_rows = []
    for project in projects:
        candidate_attempts = project.get("python_candidate_attempts", [])
        project_rows.append({
            "project_id": project.get("project_id", ""),
            "commit_sha": project.get("commit_sha", ""),
            "python_requests": ";".join(
                str(item.get("python_request") or item.get("candidate") or "")
                for item in candidate_attempts if isinstance(item, dict)
            ),
            "install_attempts": sum(
                len((item.get("installation") or {}).get("attempts", []))
                for item in candidate_attempts if isinstance(item, dict)
            ),
        })

    with attempts_csv.open("w", encoding="utf-8", newline="") as stream:
        fields = (
            "project_id", "python_request", "candidate_order", "strategy",
            "category", "signature", "diagnostic",
        )
        writer = csv.DictWriter(stream, fieldnames=fields)
        writer.writeheader()
        writer.writerows(attempts)

    signature_rows = []
    for group in sorted(by_signature.values(), key=lambda item: (-item["attempt_count"], item["signature"])):
        signature_rows.append({
            "signature": group["signature"],
            "attempt_count": group["attempt_count"],
            "projects": sorted(group["projects"]),
            "python_requests": sorted(group["python_requests"]),
            "category_counts": dict(group["category_counts"]),
            "example": group["example"],
        })
    summary = {
        "schema_version": 1,
        "source_report": str(artifacts / "pilot_report.json"),
        "pilot_status": report.get("status"),
        "dependency_unresolvable_projects": len(projects),
        "installation_attempt_records": len(attempts),
        "category_project_counts": {
            category: sorted(ids) for category, ids in sorted(by_category.items())
        },
        "project_rows": project_rows,
        "signatures": signature_rows,
        "outputs": {"attempts_csv": str(attempts_csv)},
    }
    signatures_json.write_text(json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8")

    print(f"Relatório: {report.get('status')} | projetos dependency_unresolvable: {len(projects)}")
    print(f"Tentativas de instalação registradas: {len(attempts)}")
    print("\nPor categoria (projetos afetados):")
    for category, ids in sorted(by_category.items(), key=lambda item: (-len(item[1]), item[0])):
        print(f"  {category}: {len(ids)} — {', '.join(sorted(ids))}")
    print("\nAssinaturas agrupadas:")
    for group in signature_rows:
        print(f"\n  {group['attempt_count']} tentativas | {len(group['projects'])} projeto(s) | "
              f"{group['signature'][:220]}")
        if group["example"]:
            print(f"    exemplo: {group['example'][:700]}")
        print(f"    projetos: {', '.join(group['projects'])}")
    print(f"\nTentativas CSV: {attempts_csv}")
    print(f"Resumo JSON: {signatures_json}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
