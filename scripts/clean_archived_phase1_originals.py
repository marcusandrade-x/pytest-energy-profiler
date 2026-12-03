#!/usr/bin/env python3
"""Remove only verified copies of archived files from known Phase 1 directories.

The default is verification only. --delete requires the independent backup to
have been verified separately; neither the archive nor omitted files are removed.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path


ALLOWED = {
    "full_417": Path("/var/tmp/phase1-full-417-c457d5a/artifacts"),
    "isolation_retry": Path("/var/tmp/phase1-isolation-retry-20261119-b39a78c/artifacts"),
    "recovery_24": Path("/var/tmp/phase1-recovery-24-20261121/artifacts"),
    "eligibility": Path("/var/tmp/phase1-eligibility-20261121"),
}


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archive", type=Path, required=True)
    parser.add_argument("--delete", action="store_true", help="remove as cópias originais após verificação completa")
    args = parser.parse_args()
    archive = args.archive.resolve(strict=True)
    manifest = json.loads((archive / "archive_manifest.json").read_text(encoding="utf-8"))
    if manifest.get("status") != "complete" or manifest.get("schema_version") != 1:
        parser.error("manifesto ausente ou incompleto")
    entries = manifest.get("files")
    if not isinstance(entries, list) or not entries:
        parser.error("manifesto sem arquivos")
    if set(manifest.get("sources", {})) != set(ALLOWED):
        parser.error("campanhas do manifesto não correspondem às origens esperadas")
    for name, path in ALLOWED.items():
        if manifest["sources"].get(name) != str(path):
            parser.error(f"origem inesperada para {name}")
    checked = []
    seen = set()
    total = 0
    for index, entry in enumerate(entries, 1):
        name = entry.get("campaign")
        raw = entry.get("path")
        expected = entry.get("sha256")
        if name not in ALLOWED or not isinstance(raw, str) or not isinstance(expected, str):
            raise ValueError("entrada inválida no manifesto")
        relative = Path(raw)
        if relative.is_absolute() or not relative.parts or ".." in relative.parts or (name, raw) in seen:
            raise ValueError(f"caminho duplicado ou inválido: {name}/{raw}")
        seen.add((name, raw))
        origin = ALLOWED[name] / relative
        saved = archive / name / relative
        if origin.is_symlink() or saved.is_symlink():
            raise ValueError(f"arquivo é symlink: {origin}")
        if not origin.resolve(strict=True).is_relative_to(ALLOWED[name].resolve(strict=True)):
            raise ValueError(f"origem fora do diretório autorizado: {origin}")
        if not saved.resolve(strict=True).is_relative_to(archive):
            raise ValueError(f"cópia fora do arquivo: {saved}")
        before = origin.stat()
        if before.st_size != entry.get("size") or sha256(origin) != expected or sha256(saved) != expected:
            raise ValueError(f"arquivo mudou ou checksum não confere: {origin}")
        after = origin.stat()
        if (before.st_dev, before.st_ino, before.st_size, before.st_mtime_ns) != (after.st_dev, after.st_ino, after.st_size, after.st_mtime_ns):
            raise ValueError(f"origem mudou durante a leitura: {origin}")
        checked.append((origin, after))
        total += after.st_size
        if index % 100 == 0:
            print(f"Verificados {index}/{len(entries)} arquivos", flush=True)
    print(f"Verificados {len(checked)} arquivos; tamanho lógico: {total} bytes", flush=True)
    if not args.delete:
        print("Simulação concluída: nenhum arquivo removido.")
        return 0
    for index, (path, before) in enumerate(checked, 1):
        now = path.stat()
        if (before.st_dev, before.st_ino, before.st_size, before.st_mtime_ns) != (now.st_dev, now.st_ino, now.st_size, now.st_mtime_ns):
            raise RuntimeError(f"origem mudou após verificação; limpeza interrompida: {path}")
        path.unlink()
        if index % 100 == 0:
            print(f"Removidos {index}/{len(checked)} originais", flush=True)
    print(f"Removidos {len(checked)} arquivos originais; cópia e arquivos omitidos preservados.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
