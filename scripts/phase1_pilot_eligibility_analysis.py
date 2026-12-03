#!/usr/bin/env python3
"""Build a pilot N/U table and a preregistered eligibility sensitivity grid.

Reads only the pilot JSON artifacts. It does not launch pytest or alter the
campaign. Outputs are an itemized CSV, a K/p sensitivity CSV, and a JSON
manifest under ``<artifacts>/analysis/eligibility`` by default.
"""

from __future__ import annotations

import argparse
import csv
import json
import math
import re
from pathlib import Path
from typing import Any


COMPLETED_STATUSES = {
    "pilot_project_complete",
    "pilot_project_complete_with_collection_errors",
    "pilot_project_complete_with_test_failures",
}
SCOPES = ("function", "class", "module", "package", "session", "dynamic/unknown")
DEFAULT_K = (1, 3, 5, 10)
DEFAULT_P = (0.50, 0.75, 0.90, 1.00)


def load_json(path: Path) -> dict[str, Any]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError):
        return {}
    return data if isinstance(data, dict) else {}


def load_manifest(artifacts: Path) -> dict[str, Any]:
    """Prefer a finalized report; otherwise use the live progress index."""
    report = load_json(artifacts / "pilot_report.json")
    if report.get("projects") and report.get("status") != "pilot_in_progress":
        return report
    return load_json(artifacts / "pilot_progress.json") or report


def load_sample_metadata(manifest: dict[str, Any]) -> dict[str, dict[str, str]]:
    candidates = [Path(str(manifest.get("sample", "")))]
    candidates.append(Path(__file__).resolve().parents[1] / "phase1" / "data" / "pilot" / "pilot_sample.csv")
    for path in candidates:
        if not path.is_file():
            continue
        try:
            with path.open(encoding="utf-8", newline="") as stream:
                return {
                    str(row.get("project_id", "")): {
                        "pilot_stratum": str(row.get("pilot_stratum", "")),
                        "pilot_num_tests": str(row.get("num_tests", "")),
                    }
                    for row in csv.DictReader(stream) if row.get("project_id")
                }
        except (OSError, UnicodeError, csv.Error):
            continue
    return {}


def scope_column(scope: str) -> str:
    normalized = re.sub(r"[^a-z0-9]+", "_", scope.lower()).strip("_")
    return normalized or "unknown"


def project_fixture_data(
    artifacts: Path, project: dict[str, Any]
) -> tuple[dict[str, Any], str]:
    project_id = str(project.get("project_id") or "")
    sha = str(project.get("commit_sha") or "")
    result_path = artifacts / "pilot" / project_id / sha / "results" / "project_result.json"
    detailed = load_json(result_path)
    # Progress rows can be more recent than a result file in older campaign
    # versions, so prefer the data from the file but fall back to the manifest.
    summary = detailed.get("fixture_repetition_summary")
    if not isinstance(summary, dict):
        summary = project.get("fixture_repetition_summary")
    if not isinstance(summary, dict):
        return {}, "no_fixture_repetition_summary"

    runs = detailed.get("execution_runs") or project.get("execution_runs") or []
    complete_twice = len(runs) == 2 and all(
        isinstance(run, dict) and run.get("completion") == "completed" for run in runs
    )
    if not complete_twice:
        return {}, "fewer_than_two_complete_normal_runs"

    inventory = load_json(result_path.parent / "static_inventory.json")
    definitions = inventory.get("fixtures", [])
    scope_by_id = {
        str(definition.get("fixture_id")): str(definition.get("scope") or "dynamic/unknown")
        for definition in definitions if isinstance(definition, dict) and definition.get("fixture_id")
    }

    observed: dict[str, dict[str, Any]] = {}
    for raw_id, raw_status in summary.items():
        fixture_id = str(raw_id)
        # External pytest/plugin fixtures are not definitions from the project.
        if fixture_id.startswith("external::"):
            continue
        if not isinstance(raw_status, dict):
            continue
        observed[fixture_id] = {
            "scope": scope_by_id.get(fixture_id, "dynamic/unknown"),
            "usable": raw_status.get("usable") is True,
            "failed": raw_status.get("failed") is True,
            "intermittent": raw_status.get("intermittent") is True,
            "runs_observed": int(raw_status.get("runs_observed", 0) or 0),
            "instances_ok": int(raw_status.get("instances_ok", 0) or 0),
            "instances_failed": int(raw_status.get("instances_failed", 0) or 0),
        }
    return observed, "complete"


def read_ints(value: str) -> list[int]:
    try:
        parsed = [int(part.strip()) for part in value.split(",") if part.strip()]
    except ValueError as exc:
        raise argparse.ArgumentTypeError("use valores inteiros separados por vírgula") from exc
    if not parsed or any(number <= 0 for number in parsed):
        raise argparse.ArgumentTypeError("todos os valores de K devem ser positivos")
    return sorted(set(parsed))


def read_floats(value: str) -> list[float]:
    try:
        parsed = [float(part.strip()) for part in value.split(",") if part.strip()]
    except ValueError as exc:
        raise argparse.ArgumentTypeError("use valores separados por vírgula") from exc
    if not parsed or any(not 0 < number <= 1 for number in parsed):
        raise argparse.ArgumentTypeError("todos os valores de p devem estar em (0, 1]")
    return sorted(set(parsed))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("artifacts", type=Path, help="raiz de artifacts da campanha")
    parser.add_argument(
        "--k-values", type=read_ints, default=list(DEFAULT_K),
        help="pisos K separados por vírgula (padrão exploratório: 1,3,5,10)",
    )
    parser.add_argument(
        "--p-values", type=read_floats, default=list(DEFAULT_P),
        help="frações p separadas por vírgula (padrão exploratório: 0.50,0.75,0.90,1.00)",
    )
    parser.add_argument("--output-dir", type=Path, help="destino dos CSVs/JSONs")
    args = parser.parse_args(argv)

    artifacts = args.artifacts.resolve()
    manifest = load_manifest(artifacts)
    projects = manifest.get("projects", [])
    if not projects:
        parser.error(f"nenhum projeto encontrado em {artifacts}/pilot_progress.json ou pilot_report.json")

    sample_metadata = load_sample_metadata(manifest)
    detailed_rows: list[dict[str, Any]] = []
    analyzable: list[dict[str, Any]] = []
    for project in projects:
        if not isinstance(project, dict):
            continue
        project_id = str(project.get("project_id") or "")
        status = str(project.get("status") or "unknown")
        observed, data_status = project_fixture_data(artifacts, project)
        fixture_complete = status in COMPLETED_STATUSES and data_status == "complete"
        row: dict[str, Any] = {
            "project_id": project_id,
            "commit_sha": project.get("commit_sha", ""),
            "project_status": status,
            "pilot_stratum": sample_metadata.get(project_id, {}).get("pilot_stratum", ""),
            "pilot_num_tests_baseline": sample_metadata.get(project_id, {}).get("pilot_num_tests", ""),
            "ast_test_item_estimate": project.get("ast_test_item_estimate", ""),
            "fixture_data_status": data_status if status in COMPLETED_STATUSES else "not_completed_twice",
            "collection_viable": project.get("collection_viable"),
            "collection_error_count": project.get("collection_error_count", ""),
            "N_observed_project_fixtures": len(observed) if fixture_complete else "",
            "U_usable_project_fixtures": sum(item["usable"] for item in observed.values()) if fixture_complete else "",
            "U_over_N": (
                round(sum(item["usable"] for item in observed.values()) / len(observed), 4)
                if fixture_complete and observed else ""
            ),
            "failed_fixture_definitions": sum(item["failed"] for item in observed.values()) if fixture_complete else "",
            "intermittent_fixture_definitions": sum(item["intermittent"] for item in observed.values()) if fixture_complete else "",
            "observed_in_only_one_run": sum(item["runs_observed"] < 2 for item in observed.values()) if fixture_complete else "",
        }
        for scope in SCOPES:
            rows_in_scope = [item for item in observed.values() if item["scope"] == scope]
            col = scope_column(scope)
            row[f"N_{col}"] = len(rows_in_scope) if fixture_complete else ""
            row[f"U_{col}"] = sum(item["usable"] for item in rows_in_scope) if fixture_complete else ""
            row[f"one_run_{col}"] = sum(item["runs_observed"] < 2 for item in rows_in_scope) if fixture_complete else ""

        if fixture_complete:
            N = len(observed)
            U = sum(item["usable"] for item in observed.values())
            for K in args.k_values:
                for p in args.p_values:
                    required = min(N, max(K, math.ceil(p * N))) if N else 1
                    fixture_pass = N > 0 and U >= required
                    row[f"pass_K{K}_p{p:g}"] = fixture_pass
                    row[f"required_K{K}_p{p:g}"] = required
            analyzable.append(row)
        else:
            for K in args.k_values:
                for p in args.p_values:
                    row[f"pass_K{K}_p{p:g}"] = ""
                    row[f"required_K{K}_p{p:g}"] = ""
        detailed_rows.append(row)

    sensitivity_rows: list[dict[str, Any]] = []
    sample_size = max(len(projects), len(sample_metadata))
    strata = ["all"] + sorted({
        str(row.get("pilot_stratum")) for row in sample_metadata.values() if row.get("pilot_stratum")
    })
    for K in args.k_values:
        for p in args.p_values:
            pass_col = f"pass_K{K}_p{p:g}"
            for stratum in strata:
                group = analyzable if stratum == "all" else [
                    row for row in analyzable if row.get("pilot_stratum") == stratum
                ]
                expected_ids = set(sample_metadata) if sample_metadata else {
                    str(row.get("project_id")) for row in projects
                }
                if stratum != "all" and sample_metadata:
                    expected_ids = {
                        project_id for project_id, metadata in sample_metadata.items()
                        if metadata.get("pilot_stratum") == stratum
                    }
                group_recorded = [
                    row for row in projects
                    if str(row.get("project_id")) in expected_ids
                ]
                expected_group_size = len(expected_ids)
                passed = sum(row.get(pass_col) is True for row in group)
                combined = sum(
                    row.get(pass_col) is True and row.get("collection_viable") is True
                    for row in group
                )
                sensitivity_rows.append({
                    "stratum": stratum,
                    "K": K,
                    "p": p,
                    "rule": "U >= min(N, max(K, ceil(p*N)))",
                    "pilot_projects_expected": expected_group_size,
                    "pilot_projects_recorded": len(group_recorded),
                    "projects_not_yet_recorded": expected_group_size - len(group_recorded),
                    "projects_with_two_complete_runs": len(group),
                    "projects_without_two_complete_runs": expected_group_size - len(group),
                    "passes_fixture_rule": passed,
                    "share_of_analyzable_projects": round(passed / len(group), 4) if group else "",
                    "passes_fixture_and_collection_viability": combined,
                    "share_of_full_stratum": round(passed / expected_group_size, 4) if expected_group_size else "",
                })

    output_dir = (args.output_dir or artifacts / "analysis" / "eligibility").resolve()
    output_dir.mkdir(parents=True, exist_ok=True)
    project_csv = output_dir / "pilot_eligibility_by_project.csv"
    sensitivity_csv = output_dir / "pilot_eligibility_sensitivity.csv"
    manifest_path = output_dir / "pilot_eligibility_analysis.json"

    def write_csv(path: Path, rows: list[dict[str, Any]]) -> None:
        if not rows:
            path.write_text("", encoding="utf-8")
            return
        columns = list(dict.fromkeys(key for row in rows for key in row))
        with path.open("w", encoding="utf-8", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=columns)
            writer.writeheader()
            writer.writerows(rows)

    write_csv(project_csv, detailed_rows)
    write_csv(sensitivity_csv, sensitivity_rows)
    manifest_out = {
        "schema_version": 1,
        "source_artifacts": str(artifacts),
        "source_status": manifest.get("status"),
        "sample_projects_expected": sample_size,
        "sample_projects_recorded": len(projects),
        "projects_with_two_complete_runs": len(analyzable),
        "strata_source": str(manifest.get("sample") or "local committed pilot_sample.csv"),
        "K_values": args.k_values,
        "p_values": args.p_values,
        "rule": "U >= min(N, max(K, ceil(p*N)))",
        "definitions": {
            "N": "union of distinct project-owned runtime fixture definitions observed in either complete normal run",
            "U": "definitions with at least one completed setup/teardown instance and no failed instances in both runs",
            "one_run_only": "observed in only one of the two runs; included in N and excluded from U",
            "external_fixtures": "excluded by external:: fixture_id prefix",
            "collection_viability": "reported separately; not conflated with fixture-rule pass",
        },
        "outputs": {
            "by_project_csv": str(project_csv),
            "sensitivity_csv": str(sensitivity_csv),
        },
    }
    manifest_path.write_text(json.dumps(manifest_out, indent=2, ensure_ascii=False), encoding="utf-8")

    print(f"Status da fonte: {manifest.get('status', 'unknown')}")
    print(f"Projetos registrados: {sample_size}; com duas execuções completas: {len(analyzable)}")
    print(f"Tabela por projeto: {project_csv}")
    print(f"Sensibilidade K/p: {sensitivity_csv}")
    print(f"Manifesto: {manifest_path}")
    if len(analyzable) < sample_size:
        print("AVISO: a fonte ainda não contém dados completos de fixtures para todos os projetos.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
