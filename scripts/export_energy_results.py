"""Export the consolidated tables and selection evidence for public review."""
import argparse
import csv
import hashlib
import shutil
from pathlib import Path


TABLES = {
    "projects_status.csv": {"failure_message"},
    "runs.csv": {"message"},
    "rq1_all.csv": set(),
    "rq1_review.csv": set(),
    "rq2_fixtures_all.csv": set(),
    "rq2_scopes_all.csv": set(),
    "rq2_scopes_review.csv": set(),
    "exclusion_funnel.csv": set(),
    "selection_comparison.csv": set(),
}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("results", "eligibility", "output"):
        parser.add_argument(name, type=Path)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=False)
    hashes = {}
    for name, omitted in TABLES.items():
        source = args.results / name
        dest = args.output / name
        if omitted:
            with source.open(encoding="utf-8", newline="") as src, dest.open(
                "w", encoding="utf-8", newline=""
            ) as dst:
                reader = csv.DictReader(src)
                fields = [f for f in reader.fieldnames if f not in omitted]
                writer = csv.DictWriter(dst, fields, extrasaction="ignore", lineterminator="\n")
                writer.writeheader()
                writer.writerows(reader)
        else:
            shutil.copyfile(source, dest)
    for name in ("energy_candidates.csv", "eligibility_audit_portable.csv", "provenance.json"):
        shutil.copyfile(args.eligibility / name, args.output / name)
    for path in sorted(args.output.iterdir()):
        hashes[path.name] = hashlib.sha256(path.read_bytes()).hexdigest()
    (args.output / "SHA256SUMS").write_text(
        "".join(f"{digest}  {name}\n" for name, digest in hashes.items()), encoding="utf-8"
    )


if __name__ == "__main__":
    main()
