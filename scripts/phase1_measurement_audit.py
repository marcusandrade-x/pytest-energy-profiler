#!/usr/bin/env python3
"""Compare preserved Phase 1 evidence with one energy-profiler run.

This audit reports evidence and unresolved matches. It does not declare a
measurement scientifically valid or change the energy campaign's selection.
"""
from __future__ import annotations

import argparse
import csv
import gzip
import json
import mmap
import re
from collections import defaultdict
from pathlib import Path, PurePosixPath


def read_json(path: Path) -> dict:
    result = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(result, dict):
        raise ValueError(f"JSON inválido: {path}")
    return result


def read_normal_metadata(path: Path) -> dict:
    """Read only required top-level fields from the indented Phase 1 probe JSON.

    Fixture event arrays can be hundreds of megabytes and are unnecessary for
    this comparison. Probe files use json.dumps(..., indent=2).
    """
    wanted = ("project_id", "test_ids", "fixture_defs")
    result = {}
    with path.open("rb") as stream:
        if path.stat().st_size == 0:
            raise ValueError(f"JSON vazio: {path}")
        with mmap.mmap(stream.fileno(), 0, access=mmap.ACCESS_READ) as content:
            boundary = re.compile(rb'(?m)^  "[^"\\]+":')
            for key in wanted:
                match = re.search(rb'(?m)^  "' + key.encode("ascii") + rb'":\s*', content)
                if not match:
                    if len(content) <= 50 * 1024 * 1024:
                        compact = json.loads(content[:])
                        if isinstance(compact, dict) and all(k in compact for k in wanted):
                            return {k: compact[k] for k in wanted}
                    raise ValueError(f"campo {key} não encontrado no JSON indentado: {path}")
                following = boundary.search(content, match.end())
                end = following.start() if following else content.rfind(b"}")
                raw = bytes(content[match.end():end]).rstrip()
                if raw.endswith(b","):
                    raw = raw[:-1]
                result[key] = json.loads(raw)
    return result


def fixture_ownership(definition: dict) -> str:
    """Classify a recorded fixture source relative to the checked-out project."""
    source = definition.get("file")
    if not source:
        return "unknown"
    path = PurePosixPath(source.replace("\\", "/"))
    if path.is_absolute() or ".." in path.parts or any(
        part in {"site-packages", "dist-packages", "venv", ".tox"} or part.startswith(".venv")
        for part in path.parts
    ):
        return "external"
    return "project"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--phase1-result", type=Path, required=True, help="project_result.json da Fase 1")
    parser.add_argument("--phase1-normal", type=Path, required=True, help="JSON de uma execução normal da Fase 1")
    parser.add_argument("--energy-raw", type=Path, required=True, help="fixture_energy.csv ou .csv.gz")
    parser.add_argument("--energy-outcomes", type=Path, required=True, help="fixture_energy_test_outcomes.csv")
    parser.add_argument("--measurement-status", type=Path, required=True, help="status.json do projeto no orquestrador")
    parser.add_argument("--output", type=Path, required=True, help="novo arquivo JSON de auditoria")
    args = parser.parse_args(argv)
    if args.output.exists():
        parser.error(f"saída já existe: {args.output}")
    result = read_json(args.phase1_result)
    normal = read_normal_metadata(args.phase1_normal)
    status = read_json(args.measurement_status)
    expected_sha = result.get("commit_sha")
    measured_sha = status.get("commit")
    if not expected_sha or not measured_sha or expected_sha != measured_sha:
        parser.error("commit ausente ou diferente entre Fase 1 e medição")
    if normal.get("project_id") != result.get("project_id"):
        parser.error("project_id da execução normal difere do resultado da Fase 1")
    if not isinstance(normal.get("test_ids"), list) or not isinstance(normal.get("fixture_defs"), dict):
        parser.error("execução normal não contém test_ids e fixture_defs")
    summary = result.get("fixture_repetition_summary")
    if not isinstance(summary, dict):
        parser.error("resumo de fixtures da Fase 1 ausente")

    with args.energy_outcomes.open(encoding="utf-8", newline="") as stream:
        reader = csv.DictReader(stream)
        if not {"nodeid", "outcome"}.issubset(reader.fieldnames or []):
            parser.error("CSV de outcomes sem nodeid/outcome")
        outcomes = list(reader)
    measured_tests = {row["nodeid"] for row in outcomes if row.get("nodeid")}
    phase_tests = set(normal["test_ids"])
    if not phase_tests or not measured_tests:
        parser.error("conjunto de testes ausente ou vazio")

    opener = gzip.open if args.energy_raw.suffix == ".gz" else open
    measured = defaultdict(set)
    with opener(args.energy_raw, "rt", encoding="utf-8", newline="") as stream:
        reader = csv.DictReader(stream)
        required = {"record_type", "fixture_name", "fixture_source", "fixture_definition_id", "is_project_fixture", "measurement_status"}
        if not required.issubset(reader.fieldnames or []):
            parser.error("CSV energético não contém campos necessários")
        for row in reader:
            if row.get("record_type") != "fixture" or row.get("is_project_fixture", "").lower() not in {"true", "1"}:
                continue
            key = (row.get("fixture_source", "").replace("\\", "/"), row.get("fixture_name", ""))
            if not all(key) or not row.get("fixture_definition_id"):
                continue
            measured[key].add((row["fixture_definition_id"], row.get("measurement_status", "")))

    definitions = normal["fixture_defs"]
    by_key = defaultdict(list)
    unmatched_definition = []
    excluded_external = []
    usable_count = 0
    for fixture_id, value in summary.items():
        if not isinstance(value, dict) or value.get("usable") is not True or str(fixture_id).startswith("external::"):
            continue
        definition = definitions.get(fixture_id)
        if isinstance(definition, dict) and fixture_ownership(definition) == "external":
            excluded_external.append(fixture_id)
            continue
        usable_count += 1
        if not isinstance(definition, dict) or not definition.get("file") or not definition.get("name"):
            unmatched_definition.append(fixture_id)
            continue
        key = (str(definition["file"]).replace("\\", "/"), str(definition["name"]))
        by_key[key].append(fixture_id)
    mapped, absent, ambiguous = [], [], []
    for key, phase_ids in sorted(by_key.items()):
        energy_ids = {pair[0] for pair in measured.get(key, set())}
        entry = {"file": key[0], "name": key[1], "phase1_fixture_ids": phase_ids, "energy_fixture_ids": sorted(energy_ids)}
        if len(phase_ids) != 1 or len(energy_ids) > 1:
            ambiguous.append(entry)
        elif not energy_ids:
            absent.append(entry)
        else:
            entry["has_ok_row"] = any(s == "ok" for _, s in measured[key])
            entry["measurement_statuses"] = sorted({s or "missing" for _, s in measured[key]})
            mapped.append(entry)
    report = {
        "schema_version": 2, "project_id": result.get("project_id"), "commit_sha": expected_sha,
        "inputs": {name: str(getattr(args, name)) for name in ("phase1_result", "phase1_normal", "energy_raw", "energy_outcomes", "measurement_status")},
        "tests": {"phase1_count": len(phase_tests), "measurement_outcome_count": len(measured_tests),
                  "missing_in_measurement": sorted(phase_tests - measured_tests), "additional_in_measurement": sorted(measured_tests - phase_tests)},
        "fixtures": {"mapping_basis": "project-relative source path and fixture name; unique matches only",
                     "usable_in_phase1": usable_count,
                     "excluded_external_phase1_ids": sorted(excluded_external),
                     "matched": mapped, "missing_energy_rows": absent, "ambiguous": ambiguous,
                     "additional_energy_definitions": [
                         {"file": key[0], "name": key[1], "energy_fixture_ids": sorted({x[0] for x in values})}
                         for key, values in sorted(measured.items()) if key not in by_key
                     ],
                     "missing_phase1_definition": unmatched_definition},
        "limitations": ["Matching is not proof of identical fixture semantics.", "An ok energy row does not establish measurement accuracy or calibration.", "Outcome IDs reflect reported outcomes; collection and execution sets can differ."],
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("x", encoding="utf-8") as stream:
        json.dump(report, stream, ensure_ascii=False, indent=2)
        stream.write("\n")
    print(f"Auditoria: {args.output}; fixtures relacionadas: {len(mapped)}; ausentes: {len(absent)}; ambíguas: {len(ambiguous)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
