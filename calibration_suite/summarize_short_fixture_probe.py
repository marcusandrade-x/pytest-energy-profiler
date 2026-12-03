#!/usr/bin/env python3
"""Summarize fresh-process cpu_load controls, paired by run and block size."""

import argparse
import csv
import json
import math
import re
import statistics
from pathlib import Path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("workspace", type=Path)
    args = parser.parse_args()
    runs = sorted(
        (path for path in args.workspace.glob("rep-*")
         if path.is_dir() and re.fullmatch(r"rep-[0-9]+", path.name)),
        key=lambda path: int(path.name.removeprefix("rep-")),
    )
    if len(runs) < 2:
        parser.error("São necessárias pelo menos duas execuções independentes.")
    expected = {(ms, n) for ms in (0, 5, 20, 100, 500) for n in (1, 16)}
    samples = {case: [] for case in expected if case[0]}
    for path in runs:
        meta = json.loads((path / "fixture_energy_run_metadata.json").read_text(encoding="utf-8"))
        if meta["tracker"]["cpu_mode"] != "cpu_load":
            parser.error(f"backend diferente de cpu_load em {path}")
        rows = {}
        with (path / "fixture_energy.csv").open(encoding="utf-8", newline="") as stream:
            for row in csv.DictReader(stream):
                if (row["record_type"], row["fixture_name"], row["phase"]) != ("fixture", "cpu_setup", "setup"):
                    continue
                case = tuple(map(int, re.search(r"\[(\d+)ms-x(\d+)\]$", row["test_name"]).groups()))
                value = float(row["energy_consumed_kwh"]) * 3_600_000
                if row["measurement_status"] != "ok" or not math.isfinite(value) or case in rows:
                    parser.error(f"linha inválida ou repetida em {path}: {case}")
                rows[case] = (value, float(row["duration_ms"]))
        if rows.keys() != expected:
            parser.error(f"casos ausentes ou inesperados em {path}")
        for ms, n in samples:
            energy, duration = rows[(ms, n)]
            baseline, _ = rows[(0, n)]
            samples[(ms, n)].append(((energy - baseline) / n, duration))
    print(f"Processos independentes: {len(runs)}")
    print("Alvo CPU | operações | setup mediano (ms) | delta mediano (J/op) | IQR (J/op) | deltas positivos")
    for (ms, n), points in sorted(samples.items()):
        delta, duration = zip(*points)
        q1, _, q3 = statistics.quantiles(delta, n=4, method="inclusive")
        print(f"{ms:>5} ms | {n:>9} | {statistics.median(duration):>18.2f}"
              f" | {statistics.median(delta):>19.6g} | {q3 - q1:>10.6g}"
              f" | {sum(d > 0 for d in delta)}/{len(delta)}")


if __name__ == "__main__":
    main()
