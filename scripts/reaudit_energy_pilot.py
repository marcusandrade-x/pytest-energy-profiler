#!/usr/bin/env python3
"""Reaudit recorded energy repetitions in a new output directory."""

import argparse
import json
from pathlib import Path

from phase1_measurement_audit import main as audit_measurement
from validate_phase1_energy_inputs import read_csv, url_key


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workspace", type=Path, required=True)
    parser.add_argument("--corrected-audit", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    workspace = args.workspace
    archive = workspace / "archive"
    rows = {url_key(row["url"]): row for row in read_csv(args.corrected_audit)
            if row.get("eligible") == "True"}
    jobs = []
    for project in read_csv(workspace / "manifest.csv"):
        row = rows[url_key(project["url"])]
        folder = workspace / "projects" / project["project_id"]
        status = folder / "status.json"
        state = json.loads(status.read_text(encoding="utf-8"))
        phase1 = archive / row["phase1_artifacts"] / "pilot" / row["project_id"] / row["commit_sha"] / "results"
        normals = list(phase1.glob("python-*-normal-1.json"))
        if len(normals) != 1:
            parser.error(f"{row['project_id']}: esperado um arquivo normal-1, encontrados {len(normals)}")
        for rep, info in sorted(state["reps"].items(), key=lambda item: int(item[0])):
            if info["status"] not in {"ok", "ok_with_warnings"}:
                continue
            run = folder / "runs" / f"rep{rep}"
            files = {
                "phase1-result": phase1 / "project_result.json",
                "phase1-normal": normals[0],
                "energy-raw": run / "fixture_energy.csv.gz",
                "energy-outcomes": run / "fixture_energy_test_outcomes.csv",
                "measurement-status": status,
            }
            for path in files.values():
                if not path.is_file():
                    parser.error(f"Arquivo ausente: {path}")
            jobs.append((row, rep, files))
    if not jobs:
        parser.error("Nenhuma repetição concluída para reauditar.")
    args.output.mkdir(parents=True, exist_ok=False)
    aligned = 0
    for row, rep, files in jobs:
        output = args.output / f"{row['project_id']}-rep{rep}.json"
        options = [value for name, path in files.items() for value in (f"--{name}", str(path))]
        audit_measurement([*options, "--output", str(output)])
        data = json.loads(output.read_text(encoding="utf-8"))
        fixtures, tests = data["fixtures"], data["tests"]
        expected = int(row["U"])
        matched_ok = sum(item.get("measurement_statuses") == ["ok"] for item in fixtures["matched"])
        missing_tests = len(tests["missing_in_measurement"])
        extra_tests = len(tests["additional_in_measurement"])
        external = len(fixtures["excluded_external_phase1_ids"])
        full = (matched_ok == expected == fixtures["usable_in_phase1"]
                and not (missing_tests or extra_tests))
        aligned += full
        print(f"{row['project_id']} rep {rep} | fixtures próprias relacionadas com ok={matched_ok}/{expected}"
              f" | externas removidas de U={external} | testes ausentes={missing_tests} adicionais={extra_tests}")
    print(f"Correspondência completa: {aligned}/{len(jobs)}. Relatórios: {args.output}")
    return 0 if aligned == len(jobs) else 1


if __name__ == "__main__":
    raise SystemExit(main())
