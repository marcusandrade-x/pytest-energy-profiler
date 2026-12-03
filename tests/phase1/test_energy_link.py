import argparse
import csv
import gzip
import json
from pathlib import Path

import pytest

from scripts.energy_orchestrator import Proj, apply_phase1_alignment_policy, audit_phase1_measurement, configure_phase1_link, consolidate


def write_csv(path: Path, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def make_case(tmp_path):
    sha = "a" * 40
    url = "https://example.org/owner/demo"
    archive = tmp_path / "archive"
    results = archive / "campaign" / "pilot" / "demo" / sha / "results"
    results.mkdir(parents=True)
    (archive / "archive_manifest.json").write_text("{}")
    (results / "project_result.json").write_text(json.dumps({"project_id": "demo", "commit_sha": sha,
        "fixture_repetition_summary": {"id1": {"usable": True}}}))
    (results / "python-3.11-normal-1.json").write_text(json.dumps({"project_id": "demo",
        "test_ids": ["test_demo.py::test_x"],
        "fixture_defs": {"id1": {"file": "conftest.py", "name": "fixture_x"}},
        "fixture_events": [{"ignored": "event"} for _ in range(20)]}, indent=2))
    audit = tmp_path / "audit.csv"
    candidates = tmp_path / "candidates.csv"
    write_csv(audit, [{"project_id": "demo", "url": url, "eligible": "True", "commit_sha": sha, "phase1_artifacts": "campaign"}])
    row = {"project_id": "owner__demo", "project_name": "demo", "url": url, "commit_sha": sha, "motivo_exclusao": ""}
    write_csv(candidates, [row])
    cfg = argparse.Namespace(phase1_audit=audit, phase1_archive=archive, resultados=candidates,
                             workspace=tmp_path / "workspace", coluna_commit="commit_sha")
    return cfg, Proj(cfg.workspace, row), sha


def test_phase1_link_freezes_inputs_and_audits_measurement(tmp_path):
    cfg, project, sha = make_case(tmp_path)
    saved = next(cfg.phase1_archive.glob("campaign/pilot/demo/*/results/project_result.json"))
    summary = json.loads(saved.read_text())
    summary["fixture_repetition_summary"]["plugin"] = {"usable": True}
    saved.write_text(json.dumps(summary))
    normal = saved.parent / "python-3.11-normal-1.json"
    metadata = json.loads(normal.read_text())
    metadata["fixture_defs"]["plugin"] = {
        "file": ".venv_ready/lib/python3.11/site-packages/_pytest/tmpdir.py", "name": "tmp_path",
    }
    normal.write_text(json.dumps(metadata, indent=2))
    configure_phase1_link(cfg, [project])
    project.save({"commit": sha})
    rundir = project.runs / "rep1"
    rundir.mkdir(parents=True)
    write_csv(rundir / "fixture_energy_test_outcomes.csv", [{"nodeid": "test_demo.py::test_x", "outcome": "passed"}])
    with gzip.open(rundir / "fixture_energy.csv.gz", "wt", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=["record_type", "fixture_name", "fixture_source", "fixture_definition_id", "is_project_fixture", "measurement_status"])
        writer.writeheader()
        writer.writerow({"record_type": "fixture", "fixture_name": "fixture_x", "fixture_source": "conftest.py", "fixture_definition_id": "energy1", "is_project_fixture": "True", "measurement_status": "ok"})
    write_csv(rundir / "fixture_energy_rq2_fixtures.csv", [
        {"fixture_definition_id": "energy1", "fixture_name": "fixture_x"},
        {"fixture_definition_id": "extra", "fixture_name": "other"},
    ])
    result = audit_phase1_measurement(project, cfg, rundir)
    assert result["matched"] == result["matched_with_ok_row"] == 1
    assert result["usable_in_phase1"] == 1 and result["missing"] == 0
    report = json.loads((rundir / "phase1_comparison.json").read_text())
    assert report["fixtures"]["excluded_external_phase1_ids"] == ["plugin"]
    assert result["tests_missing"] == result["tests_additional"] == 0
    with (rundir / "phase1_matched_fixtures.csv").open(newline="") as stream:
        assert [row["fixture_definition_id"] for row in csv.DictReader(stream)] == ["energy1"]
    info = {"phase1_alignment_status": "available", "phase1_alignment": result, "analysis_eligible": True}
    apply_phase1_alignment_policy(info)
    assert info["phase1_policy_status"] == "matched" and info["analysis_eligible"]
    cfg.phase1_audit.write_text(cfg.phase1_audit.read_text() + "\n")
    with pytest.raises(SystemExit, match="ligação"):
        configure_phase1_link(cfg, [project])


def test_phase1_link_rejects_stale_workspace_commit(tmp_path):
    cfg, project, _ = make_case(tmp_path)
    project.row["commit_sha"] = "b" * 40
    with pytest.raises(SystemExit, match="diverge"):
        configure_phase1_link(cfg, [project])


def test_audit_preserves_good_fixture_when_another_is_missing(tmp_path):
    cfg, project, sha = make_case(tmp_path)
    result = next(cfg.phase1_archive.glob('campaign/pilot/demo/*/results/project_result.json'))
    result.write_text(json.dumps({'project_id': 'demo', 'commit_sha': sha,
                                  'fixture_repetition_summary': {'id1': {'usable': True}, 'id2': {'usable': True}}}))
    normal = result.parent / 'python-3.11-normal-1.json'
    data = json.loads(normal.read_text())
    data['fixture_defs']['id2'] = {'file': 'conftest.py', 'name': 'fixture_y'}
    normal.write_text(json.dumps(data, indent=2))
    configure_phase1_link(cfg, [project])
    project.save({'commit': sha})
    rundir = project.runs / 'rep1'
    write_csv(rundir / 'fixture_energy_test_outcomes.csv', [{'nodeid': 'test_demo.py::test_x', 'outcome': 'passed'}])
    with gzip.open(rundir / 'fixture_energy.csv.gz', 'wt', newline='') as stream:
        fields = ['record_type', 'fixture_name', 'fixture_source', 'fixture_definition_id', 'is_project_fixture', 'measurement_status']
        writer = csv.DictWriter(stream, fieldnames=fields)
        writer.writeheader()
        writer.writerow(dict(zip(fields, ['fixture', 'fixture_x', 'conftest.py', 'energy1', 'True', 'ok'])))
    write_csv(rundir / 'fixture_energy_rq2_fixtures.csv', [{'fixture_definition_id': 'energy1'}])
    alignment = audit_phase1_measurement(project, cfg, rundir)
    info = {'phase1_alignment_status': 'available', 'phase1_alignment': alignment, 'analysis_eligible': True}
    apply_phase1_alignment_policy(info)
    assert alignment['missing'] == 1 and alignment['matched_summary_count'] == 1
    assert info['phase1_policy_status'] == 'partial' and info['analysis_eligible']


def test_phase1_link_rejects_incomplete_existing_manifest(tmp_path):
    cfg, _, _ = make_case(tmp_path)
    with pytest.raises(SystemExit, match="seleção completa"):
        configure_phase1_link(cfg, [])


def test_phase1_link_rejects_legacy_measurements_without_policy(tmp_path):
    cfg, project, sha = make_case(tmp_path)
    project.save({"commit": sha, "reps": {"1": {"status": "ok", "analysis_eligible": True}}})
    with pytest.raises(SystemExit, match="sem política"):
        configure_phase1_link(cfg, [project])


@pytest.mark.parametrize("field", ["missing", "ambiguous", "missing_definition", "tests_missing", "tests_additional", "matched_missing_summary"])
def test_alignment_mismatch_preserves_matched_fixtures(field):
    alignment = {"usable_in_phase1": 2, "matched_with_ok_row": 1, "matched_summary_count": 1, field: 1}
    info = {"phase1_alignment_status": "available", "phase1_alignment": alignment, "analysis_eligible": True, "measurement_quality": "good"}
    apply_phase1_alignment_policy(info)
    assert info["phase1_policy_status"] == "partial"
    assert info["analysis_eligible"] and not info["phase1_aggregate_eligible"]
    assert info["measurement_quality"] == "degraded"


def test_alignment_error_requires_review():
    info = {"phase1_alignment_status": "error", "analysis_eligible": True}
    apply_phase1_alignment_policy(info)
    assert info["phase1_policy_status"] == "review"
    assert info["quality_reasons"] == ["phase1_comparison_unavailable"]


def test_alignment_without_any_usable_fixture_requires_review():
    info = {"phase1_alignment_status": "available", "phase1_alignment": {"usable_in_phase1": 2, "matched_summary_count": 0}, "analysis_eligible": True}
    apply_phase1_alignment_policy(info)
    assert info["phase1_policy_status"] == "review" and not info["analysis_eligible"]


def test_partial_fixture_results_and_project_aggregates_are_separated(tmp_path):
    cfg, project, sha = make_case(tmp_path)
    configure_phase1_link(cfg, [project])
    state = project.load()
    state["commit"] = sha
    info = {"status": "ok", "analysis_eligible": True, "measurement_quality": "good",
            "phase1_alignment_status": "available", "phase1_alignment": {
                "usable_in_phase1": 2, "matched_summary_count": 1, "tests_missing": 1}}
    apply_phase1_alignment_policy(info)
    state["reps"] = {"1": info}
    project.save(state)
    rundir = project.runs / "rep1"
    write_csv(rundir / "phase1_matched_fixtures.csv", [{"fixture_definition_id": "f1"}])
    write_csv(rundir / "fixture_energy_rq1_summary.csv", [{"phase": "setup"}])
    write_csv(rundir / "fixture_energy_rq2_scopes.csv", [{"fixture_scope": "session"}])
    consolidate([project], cfg)
    out = cfg.workspace / "resultados"
    with (out / "rq2_fixtures_all.csv").open(newline="") as stream:
        assert len(list(csv.DictReader(stream))) == 1
    with (out / "rq1_all.csv").open(newline="") as stream:
        assert not list(csv.DictReader(stream))
    with (out / "rq1_review.csv").open(newline="") as stream:
        rows = list(csv.DictReader(stream))
        assert len(rows) == 1 and rows[0]["phase1_policy_status"] == "partial"
