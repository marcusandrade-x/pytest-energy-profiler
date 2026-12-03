#!/usr/bin/env python3
"""Copy campaign evidence to a new archive and verify every copied file.

Campaign sources use NAME=PATH. Generated project source trees are omitted;
all other regular files are preserved and hashed. Originals are not modified.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import time
from pathlib import Path


def digest(path: Path) -> str:
    result = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            result.update(block)
    return result.hexdigest()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--campaign", action="append", required=True, metavar="NAME=PATH")
    parser.add_argument("--destination", type=Path, required=True)
    parser.add_argument("--reserve-gib", type=float, default=5.0)
    args = parser.parse_args()
    if args.reserve_gib < 0:
        parser.error("reserve-gib precisa ser não negativo")
    sources: dict[str, Path] = {}
    for value in args.campaign:
        name, sep, raw = value.partition("=")
        if not sep or not re.fullmatch(r"[a-zA-Z0-9_-]+", name) or name in sources:
            parser.error(f"campanha inválida ou repetida: {value}")
        path = Path(raw).resolve()
        if not path.is_dir():
            parser.error(f"diretório não encontrado: {path}")
        sources[name] = path
    destination = args.destination.resolve()
    if destination.exists():
        parser.error(f"destino já existe: {destination}")
    for path in sources.values():
        if destination.is_relative_to(path) or path.is_relative_to(destination):
            parser.error("origem e destino não podem estar um dentro do outro")
    files = []
    omitted = []
    for name, root in sources.items():
        def fail_walk(error: OSError) -> None:
            raise error

        for current, dirs, filenames in os.walk(root, topdown=True, followlinks=False, onerror=fail_walk):
            current_path = Path(current)
            relative = current_path.relative_to(root)
            for directory in list(dirs):
                child = current_path / directory
                rel = child.relative_to(root)
                if child.is_symlink() or (len(rel.parts) == 4 and rel.parts[0] == "pilot" and directory == "source"):
                    omitted.append({"campaign": name, "path": str(rel), "reason": "symlink" if child.is_symlink() else "generated_project_source"})
                    dirs.remove(directory)
            for filename in filenames:
                path = current_path / filename
                rel = path.relative_to(root)
                if path.is_symlink():
                    omitted.append({"campaign": name, "path": str(rel), "reason": "symlink"})
                elif path.is_file():
                    files.append((name, root, path, rel, path.stat().st_size))
    destination.parent.mkdir(parents=True, exist_ok=True)
    required = sum(item[4] for item in files)
    available = shutil.disk_usage(destination.parent).free
    if available - required < args.reserve_gib * 1024 ** 3:
        parser.error(f"espaço insuficiente: precisa de {required} bytes mais reserva; disponíveis {available}")
    destination.mkdir()
    print(f"Copiando {len(files)} arquivos ({required} bytes); reserva exigida: {args.reserve_gib:g} GiB", flush=True)
    manifest = {"schema_version": 1, "created_at_epoch": int(time.time()),
                "sources": {name: str(path) for name, path in sources.items()},
                "omitted": omitted, "files": [], "status": "in_progress"}
    try:
        for index, (name, root, source, rel, size) in enumerate(files, start=1):
            target = destination / name / rel
            target.parent.mkdir(parents=True, exist_ok=True)
            before = source.stat()
            if before.st_size != size:
                raise RuntimeError(f"origem mudou após inventário: {source}")
            shutil.copy2(source, target)
            source_hash, target_hash = digest(source), digest(target)
            after = source.stat()
            if (before.st_size, before.st_mtime_ns) != (after.st_size, after.st_mtime_ns) or source_hash != target_hash:
                raise RuntimeError(f"origem mudou ou checksum divergente: {source}")
            manifest["files"].append({"campaign": name, "path": str(rel), "size": size, "sha256": source_hash})
            if index % 100 == 0:
                print(f"Verificados {index}/{len(files)} arquivos", flush=True)
        with (destination / "SHA256SUMS").open("x", encoding="utf-8", newline="\n") as checksums:
            for item in manifest["files"]:
                name = str(Path(item["campaign"]) / item["path"])
                escaped = "\\" in name or "\n" in name
                name = name.replace("\\", "\\\\").replace("\n", "\\n")
                prefix = "\\" if escaped else ""
                checksums.write(f"{prefix}{item['sha256']}  {name}\n")
        manifest["status"] = "complete"
    finally:
        (destination / "archive_manifest.json").write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"Arquivo verificado: {destination}; arquivos={len(files)}; bytes={required}; omitidos={len(omitted)}")
    print("Os caminhos absolutos dentro de relatórios foram preservados; use o mapeamento sources do manifesto.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
