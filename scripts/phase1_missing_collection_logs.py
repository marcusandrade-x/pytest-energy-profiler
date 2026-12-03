#!/usr/bin/env python3
"""Inspect retained pytest output for projects lacking collection JSON details."""

import argparse
import json
import re
from collections import defaultdict
from pathlib import Path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("artifacts", type=Path, nargs="+", help="campaign artifact roots, oldest first")
    args = parser.parse_args()
    projects = {}
    for index, root in enumerate(args.artifacts):
        root = root.resolve()
        path = root / "pilot_report.json"
        report = json.loads(path.read_text(encoding="utf-8"))
        if report.get("status") in (None, "pilot_in_progress"):
            parser.error(f"relatório não finalizado: {path}")
        seen = set()
        for row in report.get("projects", []):
            pid, sha = row.get("project_id"), row.get("commit_sha")
            if not pid or not sha or pid in seen:
                parser.error(f"ID/SHA ausente ou duplicado: {path}: {pid}")
            seen.add(pid)
            if index and pid not in projects:
                parser.error(f"projeto ausente do relatório original: {pid}")
            if pid in projects and projects[pid][1].get("commit_sha") != sha:
                parser.error(f"SHA divergente para {pid}")
            projects[pid] = (root, row)

    groups = defaultdict(set)
    examples = {}
    missing = []
    checked = []
    no_output = []
    for pid, (root, row) in projects.items():
        if row.get("status") != "collection_unviable_for_all_python_candidates":
            continue
        results = root / "pilot" / pid / row["commit_sha"] / "results"
        readable = False
        for path in results.glob("python-*-collect-1.json"):
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
                if isinstance(data, dict) and isinstance(data.get("collection_errors"), list):
                    readable = True
                    break
            except (OSError, UnicodeError, json.JSONDecodeError):
                pass
        if readable:
            continue
        checked.append(pid)
        paths = sorted((results / "command-output").glob("*collect-*.txt"))
        if not paths:
            missing.append(pid)
            continue
        found = False
        for path in paths:
            try:
                text = path.read_text(encoding="utf-8", errors="replace")
            except OSError:
                continue
            if text.strip():
                found = True
            for module in set(re.findall(r"No module named ['\"]([^'\"]+)['\"]", text)):
                key = "módulo ausente: " + module
                groups[key].add(pid)
                examples.setdefault(key, str(path))
            for pattern, key in (
                (r"import file mismatch", "colisão de módulos de teste"),
                (r"(?i)no space left on device|disk is full", "espaço insuficiente"),
                (r"(?i)error while loading plugin|pluginvalidationerror", "falha de plugin"),
                (r"(?i)missing credentials|api[_ -]?key", "possível credencial necessária"),
                (r"(?i)no tests ran|collected 0 items", "nenhum teste coletado"),
                (r"(?i)timed? ?out", "possível timeout"),
            ):
                if re.search(pattern, text):
                    groups[key].add(pid)
                    examples.setdefault(key, str(path))
        if not found:
            no_output.append(pid)
    print(f"Projetos sem JSON de coleta legível: {len(checked)}")
    print("Um projeto pode constar em mais de um grupo; padrões são indícios.")
    for key, pids in sorted(groups.items(), key=lambda item: (-len(item[1]), item[0])):
        print(f"\n{key}: {len(pids)}")
        print("  " + ", ".join(sorted(pids)))
        print("  exemplo de arquivo:", examples[key])
    print(f"\nSem arquivos de saída: {len(missing)}")
    print(", ".join(sorted(missing)) or "nenhum")
    print(f"\nArquivos vazios ou ilegíveis: {len(no_output)}")
    print(", ".join(sorted(no_output)) or "nenhum")
    print("\nProjetos examinados:", ", ".join(sorted(checked)))


if __name__ == "__main__":
    main()
