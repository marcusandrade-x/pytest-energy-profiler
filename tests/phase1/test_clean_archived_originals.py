import hashlib
import json

import pytest

from scripts import clean_archived_phase1_originals as cleaner


def setup_campaign(tmp_path, monkeypatch):
    original = tmp_path / "original"
    archive = tmp_path / "archive"
    original.mkdir()
    (archive / "example").mkdir(parents=True)
    (original / "result.json").write_text("evidence")
    (original / "unarchived.txt").write_text("preserve")
    (archive / "example" / "result.json").write_text("evidence")
    digest = hashlib.sha256(b"evidence").hexdigest()
    manifest = {"status": "complete", "schema_version": 1,
                "sources": {"example": str(original)},
                "files": [{"campaign": "example", "path": "result.json", "size": 8, "sha256": digest}]}
    (archive / "archive_manifest.json").write_text(json.dumps(manifest))
    monkeypatch.setattr(cleaner, "ALLOWED", {"example": original})
    return original, archive


def test_cleanup_removes_only_verified_original(tmp_path, monkeypatch):
    original, archive = setup_campaign(tmp_path, monkeypatch)
    monkeypatch.setattr("sys.argv", ["cleanup", "--archive", str(archive), "--delete"])
    assert cleaner.main() == 0
    assert not (original / "result.json").exists()
    assert (original / "unarchived.txt").exists()
    assert (archive / "example" / "result.json").exists()


def test_cleanup_refuses_changed_original_before_deleting(tmp_path, monkeypatch):
    original, archive = setup_campaign(tmp_path, monkeypatch)
    (original / "result.json").write_text("changed!")
    monkeypatch.setattr("sys.argv", ["cleanup", "--archive", str(archive), "--delete"])
    with pytest.raises(ValueError, match="checksum"):
        cleaner.main()
    assert (original / "result.json").read_text() == "changed!"
