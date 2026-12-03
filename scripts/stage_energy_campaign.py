#!/usr/bin/env python3
"""Prepare a portable energy workspace from verified Phase 1 evidence."""

import argparse
import csv
import json
import re
import shutil
from pathlib import Path

from energy_orchestrator import project_id_from_url
from phase1_measurement_audit import read_normal_metadata
from validate_phase1_energy_inputs import read_csv, sha256, url_key, validate


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archive", required=True, type=Path)
    parser.add_argument("--audit", required=True, type=Path)
    parser.add_argument("--candidates", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--first", action="append", default=[], help="Phase 1 ID to schedule first, repeatable")
    args = parser.parse_args()
    validation = validate(args.archive, args.audit, args.candidates)
    if validation["errors"]:
        parser.error(str(validation["errors"][:5]))
    audit = {url_key(r["url"]): r for r in read_csv(args.audit) if r["eligible"] == "True"}
    candidates = read_csv(args.candidates)
    priority = {pid: index for index, pid in enumerate(args.first)}
    if priority.keys() - {r["project_id"] for r in audit.values()}:
        parser.error("--first inclui projeto fora da seleção")
    candidates.sort(key=lambda row: priority.get(audit[url_key(row["url"])]["project_id"], len(priority)))
    args.output.mkdir(parents=True, exist_ok=False)
    archive_out = args.output / "archive"
    shutil.copyfile(args.audit, args.output / "eligibility_audit_portable.csv")
    with (args.output / "energy_candidates.csv").open("x", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(candidates[0]))
        writer.writeheader()
        writer.writerows(candidates)
    archive_manifest = args.archive / "archive_manifest.json"
    original_files = {
        Path(record["campaign"], record["path"]): record["sha256"]
        for record in json.loads(archive_manifest.read_text(encoding="utf-8"))["files"]
    }
    files, python_versions = {}, {}
    for candidate in candidates:
        row = audit[url_key(candidate["url"])]
        relative = Path(row["phase1_artifacts"], "pilot", row["project_id"], row["commit_sha"], "results")
        source = args.archive / relative
        result = source / "project_result.json"
        normal, = source.glob("python-*-normal-1.json")
        version = re.fullmatch(r"python-(3\.(?:11|12|13))-normal-1\.json", normal.name)
        if version is None:
            parser.error(f"Versão Python inesperada: {normal}")
        python_versions[project_id_from_url(candidate["url"])] = version[1]
        dest = archive_out / relative
        dest.mkdir(parents=True)
        metadata = read_normal_metadata(normal)
        if metadata["project_id"] != row["project_id"]:
            parser.error(f"Identidade do JSON diverge: {normal}")
        (dest / normal.name).write_text(json.dumps(metadata, indent=2), encoding="utf-8")
        shutil.copyfile(result, dest / result.name)
        for name in (result.name, normal.name):
            key = relative / name
            files[str(key)] = {"source_sha256": original_files[key], "sha256": sha256(dest / name)}
    (archive_out / "archive_manifest.json").write_text(json.dumps({
        "schema_version": 1, "source_manifest_sha256": sha256(archive_manifest),
        "source_candidates_sha256": sha256(args.candidates), "source_audit_sha256": sha256(args.audit),
        "normal_projection": ["project_id", "test_ids", "fixture_defs"], "files": files,
    }, indent=2) + "\n", encoding="utf-8")
    (args.output / "python_minors.json").write_text(json.dumps(python_versions, indent=2) + "\n", encoding="utf-8")
    staged = validate(archive_out, args.output / "eligibility_audit_portable.csv", args.output / "energy_candidates.csv")
    if staged["errors"]:
        parser.error(str(staged["errors"][:5]))
    print(f"Pacote validado: {len(candidates)} projetos em {args.output}")


if __name__ == "__main__":
    main()
