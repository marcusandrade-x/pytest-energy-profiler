from argparse import Namespace
import os
import sys

import pytest

from scripts.energy_orchestrator import main, run_test_command


def test_isolated_command_preserves_arguments_and_limits(tmp_path):
    launcher = tmp_path / "launcher"
    launcher.write_text('#!/bin/sh\ntest "$1" = -- || exit 64\nshift\nexec "$@"\n')
    launcher.chmod(0o755)
    cfg = Namespace(isolation_launcher=launcher, project_memory_max_gib=9, project_swap_max_gib=3)
    log = tmp_path / "run.log"
    code = "import os, sys; print(os.environ['PHASE1_COMMAND_TIMEOUT_SECONDS'], sys.argv[1])"
    result = run_test_command(cfg, [sys.executable, "-c", code, "literal $HOME"],
                              cwd=tmp_path, env=os.environ.copy(), log_path=log, timeout=90)
    assert result.returncode == 0
    assert log.read_text().splitlines()[-1] == "90 literal $HOME"


@pytest.mark.parametrize(("marker", "exit_code", "timeout", "oom"), [
    ("PHASE1_CGROUP_TIMEOUT=1", 124, True, False),
    ("PHASE1_CGROUP_OOM=1", 1, False, True),
    ("", 124, False, False),
])
def test_systemd_result_ignores_markers_from_previous_attempt(tmp_path, marker, exit_code, timeout, oom):
    launcher = tmp_path / "launcher"
    launcher.write_text(f"#!/bin/sh\necho '{marker} unit=phase1-project-test.service'\nexit {exit_code}\n")
    launcher.chmod(0o755)
    cfg = Namespace(isolation_launcher=launcher, project_memory_max_gib=9, project_swap_max_gib=3)
    log = tmp_path / "run.log"
    log.write_text("PHASE1_CGROUP_TIMEOUT=1 unit=phase1-project-previous.service\n")
    result = run_test_command(cfg, ["/usr/bin/true"], cwd=tmp_path, env={}, log_path=log, timeout=30)
    assert (result.timed_out, result.cgroup_oom) == (timeout, oom)


def test_linked_campaign_refuses_execution_without_launcher(tmp_path):
    with pytest.raises(SystemExit, match="--isolation-launcher"):
        main(["rodar", "--workspace", str(tmp_path), "--phase1-audit", "audit.csv",
              "--phase1-archive", "archive"])
