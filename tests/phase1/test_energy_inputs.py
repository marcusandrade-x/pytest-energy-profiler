import csv
from pathlib import Path

from scripts.validate_phase1_energy_inputs import validate


def write_csv(path: Path, rows: list[dict[str, str]]) -> None:
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def test_energy_inputs_detect_mismatched_commit_and_allow_valid(tmp_path):
    sha = "a" * 40
    archive = tmp_path / "archive"
    results = archive / "campaign" / "pilot" / "demo" / sha / "results"
    results.mkdir(parents=True)
    (results / "project_result.json").write_text("{}")
    (results / "python-3.11-normal-1.json").write_text("{}")
    audit = tmp_path / "audit.csv"
    candidates = tmp_path / "candidates.csv"
    write_csv(audit, [{"project_id": "demo", "url": "https://example.org/demo", "eligible": "True", "commit_sha": sha, "phase1_artifacts": "campaign"}])
    candidate = {"project_name": "demo", "url": "https://example.org/demo", "commit_sha": sha, "motivo_exclusao": ""}
    write_csv(candidates, [candidate])
    assert validate(archive, audit, candidates)["status"] == "passed"
    candidate["commit_sha"] = "b" * 40
    write_csv(candidates, [candidate])
    report = validate(archive, audit, candidates)
    assert report["status"] == "failed"
    assert any(item["error"] == "missing_or_mismatched_commit" for item in report["errors"])


def test_energy_inputs_reject_archive_escape(tmp_path):
    archive = tmp_path / "archive"
    archive.mkdir()
    sha = "a" * 40
    audit = tmp_path / "audit.csv"
    candidates = tmp_path / "candidates.csv"
    write_csv(audit, [{"project_id": "demo", "url": "https://example.org/demo", "eligible": "True", "commit_sha": sha, "phase1_artifacts": "../outside"}])
    write_csv(candidates, [{"project_name": "demo", "url": "https://example.org/demo", "commit_sha": sha}])
    report = validate(archive, audit, candidates)
    assert any(item["error"] == "invalid_archive_relative_path" for item in report["errors"])
