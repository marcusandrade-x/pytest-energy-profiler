#!/usr/bin/env bash
# Run from a staged workspace as phase1runner.
set -euo pipefail

workspace="$(cd "$(dirname "$0")" && pwd)"
runner_venv=/home/phase1runner/phase1-venv
launcher=/var/tmp/phase1-pilot-b39a78c/phase1/isolators/sudo_unshare.sh
cd "$workspace"

if [[ "$(id -un)" != phase1runner ]]; then
  echo "Execute como phase1runner." >&2
  exit 1
fi
exec 9>"$workspace/campaign.lock"
flock -n 9 || { echo "Já existe uma execução neste workspace." >&2; exit 1; }

if [[ ! -f python_overrides.json ]]; then
  "$runner_venv/bin/python" - "$runner_venv/bin/uv" <<'PY'
import json
import subprocess
import sys
from pathlib import Path

uv = sys.argv[1]
versions = json.loads(Path("python_minors.json").read_text())
interpreters = {}
for minor in sorted(set(versions.values())):
    subprocess.run([uv, "python", "install", minor], check=True)
    interpreters[minor] = subprocess.check_output(
        [uv, "python", "find", "--managed-python", minor], text=True
    ).strip()
temporary = Path("python_overrides.json.tmp")
temporary.write_text(json.dumps(
    {project: {"python": interpreters[minor]} for project, minor in versions.items()}, indent=2
) + "\n")
temporary.replace("python_overrides.json")
PY
fi

"$runner_venv/bin/python" energy_orchestrator.py rodar \
  --workspace "$workspace" \
  --resultados "$workspace/energy_candidates.csv" \
  --phase1-audit "$workspace/eligibility_audit_portable.csv" \
  --phase1-archive "$workspace/archive" \
  --profiler "$workspace/fixture_energy_profiler.py" \
  --overrides "$workspace/python_overrides.json" \
  --isolation-launcher "$launcher" \
  --profiler-requirements 'pytest==9.2.0 codecarbon==3.3.2' \
  --pytest-args='--continue-on-collection-errors' \
  --jobs 1 --lote 1 --reps 2 --min-free-gib 10 --exigir-maquina-quieta \
  "$@"
