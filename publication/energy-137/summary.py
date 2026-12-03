"""Recalculate the presentation figures using only the published tables."""
import csv
from collections import defaultdict
from pathlib import Path
from statistics import mean, median, quantiles

DATA = Path(__file__).resolve().parent / "data"


def rows(name):
    with (DATA / name).open(encoding="utf-8", newline="") as stream:
        return list(csv.DictReader(stream))


audit = rows("eligibility_audit_portable.csv")
eligible = [r for r in audit if r["eligible"] == "True"]
projects = rows("projects_status.csv")
measured = {r["project_id"] for r in projects if r["final"] == "measured"}
runs = [r for r in rows("runs.csv") if r["analysis_eligible"] == "True"]
usable = {r["project_id"]: int(r["phase1_usable_fixtures"]) for r in runs}
phases = defaultdict(list)
for r in runs:
    if r["phase1_aggregate_eligible"] == "True":
        phases[r["project_id"]].append(float(r["setup_teardown_pct"]))
values = [mean(pair) for pair in phases.values()]
fixtures = defaultdict(dict)
for r in rows("rq2_fixtures_all.csv"):
    pair = fixtures[r["project_id"], r["fixture_definition_id"]]
    assert r["rep"] not in pair
    pair[r["rep"]] = float(r["total_lifecycle_energy_kwh"])
assert all(set(pair) == {"1", "2"} for pair in fixtures.values())
assert set(usable) == measured
changes = [abs(p["1"] - p["2"]) / mean(p.values()) for p in fixtures.values()
           if min(p.values()) >= 0 and sum(p.values()) > 0]
print("Auditados, elegíveis, medidos, repetições utilizáveis:", len(audit), len(eligible), len(measured), len(runs))
print("Fixtures utilizáveis nos candidatos, nos medidos, com duas medições:",
      sum(int(r["U"]) for r in eligible), sum(usable.values()), len(fixtures))
print("RQ1: projetos, quartis (%)", len(phases), quantiles(values, n=4, method="inclusive"))
print("RQ2: pares comparáveis, variação relativa mediana (%), pares acima de 50%:",
      len(changes), 100 * median(changes), sum(d > 0.5 for d in changes))
