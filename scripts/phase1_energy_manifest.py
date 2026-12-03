#!/usr/bin/env python3
"""Create an auditable energy-campaign input from completed Phase 1 reports."""

from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path

from phase1_pilot_eligibility_analysis import COMPLETED_STATUSES, project_fixture_data
from phase1_measurement_audit import fixture_ownership, read_normal_metadata


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--phase1", type=Path, required=True, help="diretório de artefatos da campanha original")
    parser.add_argument("--retry", type=Path, action="append", default=[], help="artefatos de uma nova tentativa; pode ser repetido")
    parser.add_argument("--inventory", type=Path, required=True, help="CSV de metadados dos projetos")
    parser.add_argument("--output", type=Path, required=True, help="CSV de entrada para o orquestrador")
    parser.add_argument("--audit", type=Path, required=True, help="CSV com decisões para todos os projetos")
    parser.add_argument("--archive-root", type=Path, help="Raiz do arquivo para caminhos relativos e portáteis")
    args = parser.parse_args()
    selected = {}
    for index, directory in enumerate([args.phase1, *args.retry]):
        directory = directory.resolve()
        report_path = directory / "pilot_report.json"
        report = json.loads(report_path.read_text(encoding="utf-8"))
        if report.get("status") in (None, "pilot_in_progress"):
            parser.error(f"relatório não finalizado: {report_path}")
        seen = set()
        for project in report.get("projects", []):
            pid = project.get("project_id")
            sha = project.get("commit_sha")
            if not pid or not sha or pid in seen:
                parser.error(f"projeto sem ID/SHA ou duplicado: {report_path}: {pid}")
            seen.add(pid)
            if index and pid not in selected:
                parser.error(f"tentativa contém projeto ausente da campanha original: {pid}")
            if pid in selected and selected[pid][1].get("commit_sha") != sha:
                parser.error(f"SHA da tentativa difere da campanha original: {pid}")
            selected[pid] = (directory, project)
    if not selected:
        parser.error("relatório original não contém projetos")

    with args.inventory.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream)
        fields = list(reader.fieldnames or [])
        inventory = list(reader)
    if "url" not in fields:
        parser.error("inventário sem coluna url")

    def url_key(url: str) -> str:
        return url.strip().rstrip("/").removesuffix(".git").casefold()

    by_url = {}
    for row in inventory:
        key = url_key(row.get("url", ""))
        if key and key in by_url:
            parser.error(f"URL duplicada no inventário: {key}")
        if key:
            by_url[key] = row
    output_rows = []
    audit_rows = []
    for pid, (directory, project) in selected.items():
        sha = project["commit_sha"]
        status = project.get("status", "unknown")
        observed, data_status = project_fixture_data(directory, project)
        original_n = len(observed)
        original_u = sum(item["usable"] for item in observed.values())
        external_count = 0
        unknown_count = 0
        if data_status == "complete" and observed:
            definitions = {}
            results = directory / "pilot" / pid / sha / "results"
            for normal in sorted(results.glob("python-*-normal-[12].json")):
                definitions.update(read_normal_metadata(normal)["fixture_defs"])
                if observed.keys() <= definitions.keys():
                    break
            ownership = {fid: fixture_ownership(definitions.get(fid, {})) for fid in observed}
            external_count = sum(kind == "external" for kind in ownership.values())
            unknown_count = sum(kind == "unknown" for kind in ownership.values())
            observed = {fid: item for fid, item in observed.items() if ownership[fid] == "project"}
        n = len(observed)
        u = sum(item["usable"] for item in observed.values())
        fraction = project.get("collection_fraction")
        viable = project.get("collection_viable")
        try:
            fraction_ok = float(fraction) >= 0.50
        except (TypeError, ValueError):
            fraction_ok = viable is True
        reason = ""
        if status not in COMPLETED_STATUSES:
            reason = f"phase1_status:{status}"
        elif data_status != "complete":
            reason = f"fixture_data:{data_status}"
        elif not fraction_ok:
            reason = "collection_not_viable_or_missing"
        elif unknown_count:
            reason = "fixture_source_unverified"
        elif n == 0 or u < min(n, max(3, (9 * n + 9) // 10)):
            reason = "fixture_rule_not_met"
        url = str(project.get("url") or "")
        source = by_url.get(url_key(url))
        if source is None:
            reason = reason or "inventory_url_not_found"
        if not reason:
            row = dict(source)
            row["commit_sha"] = sha
            row["motivo_exclusao"] = ""
            output_rows.append(row)
        audit_rows.append({
            "project_id": pid, "url": url, "commit_sha": sha,
            "phase1_artifacts": str(directory.relative_to(args.archive_root.resolve()) if args.archive_root else directory),
            "phase1_status": status,
            "fixture_data_status": data_status, "N": n if data_status == "complete" else "",
            "U": u if data_status == "complete" else "", "collection_fraction": fraction,
            "eligible": not bool(reason), "reason": reason,
            "N_original": original_n if data_status == "complete" else "",
            "U_original": original_u if data_status == "complete" else "",
            "external_fixture_count": external_count if data_status == "complete" else "",
            "unknown_fixture_count": unknown_count if data_status == "complete" else "",
        })
    for path in (args.output, args.audit):
        path.parent.mkdir(parents=True, exist_ok=True)
    output_fields = list(dict.fromkeys([*fields, "commit_sha", "motivo_exclusao"]))
    with args.output.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=output_fields, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(output_rows)
    with args.audit.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(audit_rows[0]))
        writer.writeheader()
        writer.writerows(audit_rows)
    print(f"Projetos: {len(audit_rows)}; elegíveis: {len(output_rows)}")
    print(f"Manifesto: {args.output}\nAuditoria: {args.audit}")


if __name__ == "__main__":
    main()
