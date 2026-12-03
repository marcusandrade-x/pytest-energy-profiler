#!/usr/bin/env python3
"""Group isolation preflight failures in a Phase 1 pilot artifacts directory."""

from __future__ import annotations

import argparse
import csv
import json
import re
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any


def read_json(path: Path) -> dict[str, Any]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, json.JSONDecodeError):
        return {}


def first_line(value: Any) -> str:
    lines = [line.strip() for line in str(value or "").splitlines() if line.strip()]
    if not lines:
        return "no stderr"
    line = lines[0]
    line = re.sub(r"/tmp/phase1-[^/\s]+", "<temp>", line)
    line = re.sub(r"/var/tmp/phase1-[^/\s]+", "<phase1-temp>", line)
    return line[:500]


def diagnostics_for(project_dir: Path, project: dict[str, Any]) -> list[dict[str, Any]]:
    result_path = project_dir / "results" / "project_result.json"
    result = read_json(result_path)
    diagnostics: list[dict[str, Any]] = []

    # New runs keep detailed validation reports beside their project result.
    for path in sorted((project_dir / "results").glob("*.isolation_preflight.json")):
        evidence = read_json(path)
        report = evidence.get("report") or {}
        controls = report.get("controls") or {}
        failed = {}
        for name, control in controls.items():
            if not isinstance(control, dict) or control.get("passed") is not False:
                continue
            control_run = control.get("run") if isinstance(control.get("run"), dict) else control
            failed[name] = {
                "returncode": control_run.get("returncode"),
                "stderr": control_run.get("stderr", ""),
                "stdout": control_run.get("stdout", ""),
            }
        diagnostics.append({
            "project_id": project.get("project_id"),
            "source": str(path),
            "runner_returncode": (evidence.get("run") or {}).get("returncode"),
            "runner_stderr": (evidence.get("run") or {}).get("stderr", ""),
            "failed_controls": failed,
        })

    # Also understand compacted checkpoints produced by the diagnostic-aware runner.
    if not diagnostics:
        for index, phase in enumerate(result.get("collection_runs", []), start=1):
            summary = phase.get("isolation_preflight") or {}
            if not summary:
                continue
            diagnostics.append({
                "project_id": project.get("project_id"),
                "source": f"{result_path}:collection-{index}",
                "runner_returncode": summary.get("runner_returncode"),
                "runner_stderr": summary.get("runner_stderr", ""),
                "failed_controls": summary.get("failed_controls", {}),
            })

    # Older un-compacted records might still contain the full nested preflight.
    if not diagnostics:
        for index, phase in enumerate(result.get("collection_runs", []), start=1):
            run = phase.get("run") or phase
            preflight = run.get("isolation_preflight") or {}
            report = preflight.get("report") or {}
            controls = report.get("controls") or {}
            failed = {}
            for name, control in controls.items():
                if not isinstance(control, dict) or control.get("passed") is not False:
                    continue
                control_run = control.get("run") if isinstance(control.get("run"), dict) else control
                failed[name] = {
                    "returncode": control_run.get("returncode"),
                    "stderr": control_run.get("stderr", ""),
                    "stdout": control_run.get("stdout", ""),
                }
            if preflight:
                diagnostics.append({
                    "project_id": project.get("project_id"),
                    "source": f"{result_path}:collection-{index}",
                    "runner_returncode": (preflight.get("run") or {}).get("returncode"),
                    "runner_stderr": (preflight.get("run") or {}).get("stderr", ""),
                    "failed_controls": failed,
                })
    return diagnostics


def analyze(artifacts: Path) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    report = read_json(artifacts / "pilot_report.json")
    projects = [
        item for item in report.get("projects", [])
        if item.get("status") == "blocked_isolation_controls_failed"
    ]
    rows: list[dict[str, Any]] = []
    missing: list[dict[str, Any]] = []
    for project in projects:
        project_dir = artifacts / "pilot" / str(project.get("project_id")) / str(project.get("commit_sha", ""))
        diagnostics = diagnostics_for(project_dir, project)
        if not diagnostics:
            missing.append(project)
            rows.append({
                "project_id": project.get("project_id"),
                "status": project.get("status"),
                "signature": "details_not_persisted_in_checkpoint",
                "source": str(project_dir / "results" / "project_result.json"),
                "stderr": "",
            })
            continue
        for detail in diagnostics:
            failed = detail.get("failed_controls") or {}
            if failed:
                for control, info in failed.items():
                    signature = " | ".join((
                        str(control),
                        f"rc={info.get('returncode')}",
                        first_line(info.get("stderr") or info.get("stdout")),
                    ))
                    rows.append({
                        "project_id": detail.get("project_id"),
                        "status": project.get("status"),
                        "signature": signature,
                        "source": detail.get("source"),
                        "stderr": str(info.get("stderr") or info.get("stdout") or "")[-4000:],
                    })
            else:
                signature = " | ".join((
                    "preflight_runner", f"rc={detail.get('runner_returncode')}",
                    first_line(detail.get("runner_stderr")),
                ))
                rows.append({
                    "project_id": detail.get("project_id"),
                    "status": project.get("status"),
                    "signature": signature,
                    "source": detail.get("source"),
                    "stderr": str(detail.get("runner_stderr") or "")[-4000:],
                })
    return rows, missing


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("artifacts", type=Path, help="diretório artifacts da campanha")
    args = parser.parse_args()
    if not (args.artifacts / "pilot_report.json").is_file():
        parser.error(f"pilot_report.json não encontrado em {args.artifacts}")

    rows, missing = analyze(args.artifacts)
    counts = Counter(row["signature"] for row in rows)
    projects_per_signature: dict[str, set[str]] = defaultdict(set)
    for row in rows:
        projects_per_signature[row["signature"]].add(str(row["project_id"]))

    output = args.artifacts / "analysis" / "isolation_failures"
    output.mkdir(parents=True, exist_ok=True)
    csv_path = output / "blocked_isolation_diagnostics.csv"
    with csv_path.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=("project_id", "status", "signature", "source", "stderr"))
        writer.writeheader()
        writer.writerows(rows)

    print("Campanha:", read_json(args.artifacts / "pilot_report.json").get("status"))
    print("Projetos bloqueados:", len({str(row["project_id"]) for row in rows}))
    print("Diagnósticos detalhados ausentes:", len(missing))
    print("Assinaturas:")
    for signature, occurrences in counts.most_common():
        ids = sorted(projects_per_signature[signature])
        print(f"{len(ids)} projeto(s), {occurrences} ocorrência(s) | {signature}")
        print("  exemplos:", ", ".join(ids[:8]))
    if missing:
        print("\nOs checkpoints antigos não preservaram as mensagens do preflight para estes projetos.")
    print("CSV:", csv_path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
