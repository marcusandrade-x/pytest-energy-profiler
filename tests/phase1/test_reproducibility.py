import json
import os
import shutil
import sys
import subprocess
from pathlib import Path
from unittest.mock import patch

import pytest

from scripts import phase1_catalog, phase1_catalog_batch
from scripts.phase1_dynamic_launcher import _progress_manifest, load_sample, parse_arguments, run


def test_catalogs_preserve_different_ast_counts_for_parametrization(tmp_path):
    (tmp_path / "test_example.py").write_text(
        "import pytest\n@pytest.mark.parametrize('x', [1, 2, 3])\ndef test_x(x): pass\n"
    )
    assert phase1_catalog_batch.catalog_test_modules(tmp_path)["test_example.py"] == 1
    assert phase1_catalog.catalog_test_modules(tmp_path)["test_example.py"] == 3


def test_configuration_precedence_cli_environment_file(tmp_path):
    path = tmp_path / "config.json"
    path.write_text(json.dumps({"timeout_per_test": 77, "storage_root": str(tmp_path)}))
    with patch.dict(os.environ, {"PHASE1_CONFIG_TIMEOUT_PER_TEST": "88"}, clear=False):
        assert parse_arguments(["--config", str(path)]).timeout_per_test == 88
        assert parse_arguments(["--config", str(path), "--timeout-per-test", "99"]).timeout_per_test == 99
    with patch.dict(os.environ, {}, clear=True):
        assert parse_arguments(["--config", str(path)]).timeout_per_test == 77


def test_progress_preserves_provenance_override():
    manifest = _progress_manifest({"provenance_override": True, "projects": [], "resumed_from_progress": {"explicit_fingerprint_override": True}})
    assert manifest["provenance_override"] is True
    assert manifest["resumed_from_progress"]["explicit_fingerprint_override"] is True


def test_sample_rejects_missing_sha(tmp_path):
    sample = tmp_path / "sample.csv"
    sample.write_text("project_id,url,commit_sha\nexample,https://example.com/example,\n")
    with pytest.raises(ValueError):
        load_sample(sample)


@pytest.mark.skipif(shutil.which("prlimit") is None, reason="prlimit indisponível")
def test_install_limit_inherited_by_child_process(tmp_path):
    code = "import resource; print(resource.getrlimit(resource.RLIMIT_AS)[0])"
    result = run([sys.executable, "-c", code], cwd=tmp_path, env=dict(os.environ), timeout=5, memory_limit_gib=1)
    assert result["returncode"] == 0
    assert int(result["stdout"].strip()) == 1024 ** 3
    assert result["memory_limit_kind"] == "rlimit_as_per_process"


def test_command_timeout_reports_interruption(tmp_path):
    result = run([sys.executable, "-c", "import time; time.sleep(5)"], cwd=tmp_path, env=dict(os.environ), timeout=0.1)
    assert result["timed_out"] is True


def test_archive_preserves_results_and_refuses_overwrite(tmp_path):
    source = tmp_path / "original"
    result_dir = source / "pilot" / "project" / "a" / "results"
    clone_dir = result_dir.parent / "source"
    result_dir.mkdir(parents=True)
    clone_dir.mkdir()
    (result_dir / "project_result.json").write_text('{"status":"ok"}')
    (clone_dir / "temporary").write_text("clone")
    destination = tmp_path / "archive"
    script = Path(__file__).resolve().parents[2] / "scripts" / "archive_research_artifacts.py"
    command = [sys.executable, str(script), "--campaign", f"campaign={source}",
               "--destination", str(destination), "--reserve-gib", "0"]
    subprocess.run(command, check=True, capture_output=True, text=True)
    manifest = json.loads((destination / "archive_manifest.json").read_text())
    assert manifest["status"] == "complete"
    assert len(manifest["files"]) == 1 and len(manifest["files"][0]["sha256"]) == 64
    if shutil.which("sha256sum"):
        subprocess.run(["sha256sum", "-c", "SHA256SUMS"], cwd=destination, check=True, capture_output=True)
    assert (result_dir / "project_result.json").exists()
    assert not (destination / "campaign" / "pilot" / "project" / "a" / "source").exists()
    assert subprocess.run(command, capture_output=True).returncode != 0
