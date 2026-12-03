#!/usr/bin/env python3
"""Validate a candidate CSV against a portable Phase 1 audit and archive.

This read-only check does not launch projects or certify energy measurements.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import re
from pathlib import Path


def read_csv(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8-sig", newline="") as stream:
        return list(csv.DictReader(stream))


def url_key(value: str) -> str:
    return value.strip().rstrip("/").removesuffix(".git").casefold()


def sha256(path: Path) -> str:
    value = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            value.update(chunk)
    return value.hexdigest()


def validate(archive: Path, audit_path: Path, candidates_path: Path) -> dict:
    archive = archive.resolve(strict=True)
    audit = read_csv(audit_path)
    candidates = read_csv(candidates_path)
    errors: list[dict[str, str]] = []
    by_url: dict[str, dict[str, str]] = {}
    seen_ids: set[str] = set()
    for row in audit:
        pid, key = row.get("project_id", ""), url_key(row.get("url", ""))
        if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,119}", pid) or not key or pid in seen_ids or key in by_url:
            errors.append({"project": pid, "error": "audit_missing_or_duplicate_identity"})
            continue
        seen_ids.add(pid)
        by_url[key] = row
    eligible = {key: row for key, row in by_url.items() if row.get("eligible") == "True"}
    candidate_keys: set[str] = set()
    for candidate in candidates:
        key = url_key(candidate.get("url", ""))
        row = eligible.get(key)
        pid = row.get("project_id", "") if row else candidate.get("project_name", "")
        if not key or key in candidate_keys:
            errors.append({"project": pid, "error": "candidate_missing_or_duplicate_url"})
            continue
        candidate_keys.add(key)
        if row is None:
            errors.append({"project": pid, "error": "candidate_not_eligible_in_audit"})
            continue
        sha = row.get("commit_sha", "")
        if not re.fullmatch(r"[0-9a-fA-F]{40}|[0-9a-fA-F]{64}", sha) or candidate.get("commit_sha") != sha:
            errors.append({"project": pid, "error": "missing_or_mismatched_commit"})
            continue
        if candidate.get("motivo_exclusao", "").strip():
            errors.append({"project": pid, "error": "candidate_has_exclusion_reason"})
        relative = Path(row.get("phase1_artifacts", ""))
        campaign = (archive / relative).resolve()
        if relative.is_absolute() or not campaign.is_relative_to(archive) or not relative.parts:
            errors.append({"project": pid, "error": "invalid_archive_relative_path"})
            continue
        results = campaign / "pilot" / pid / sha / "results"
        if not (results / "project_result.json").is_file():
            errors.append({"project": pid, "error": "missing_phase1_project_result"})
        normals = list(results.glob("python-*-normal-1.json"))
        if len(normals) != 1:
            errors.append({"project": pid, "error": f"normal_1_file_count:{len(normals)}"})
    for key in sorted(eligible.keys() - candidate_keys):
        errors.append({"project": eligible[key]["project_id"], "error": "eligible_missing_from_candidates"})
    return {
        "schema_version": 1, "status": "passed" if not errors else "failed",
        "archive_root": str(archive), "audit_sha256": sha256(audit_path),
        "candidates_sha256": sha256(candidates_path), "audited_projects": len(audit),
        "eligible_projects": len(eligible), "candidate_projects": len(candidates),
        "errors": errors,
        "scope": "input identity and artifact availability; no energy measurement or calibration",
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archive", required=True, type=Path)
    parser.add_argument("--audit", required=True, type=Path)
    parser.add_argument("--candidates", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    report = validate(args.archive, args.audit, args.candidates)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("x", encoding="utf-8") as stream:
        json.dump(report, stream, indent=2, ensure_ascii=False)
        stream.write("\n")
    print(f"Estado: {report['status']}; auditados: {report['audited_projects']}; candidatos: {report['candidate_projects']}; problemas: {len(report['errors'])}")
    print(f"Relatório: {args.output}")
    return 0 if report["status"] == "passed" else 1


if __name__ == "__main__":
    raise SystemExit(main())
