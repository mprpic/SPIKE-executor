import subprocess
from unittest.mock import patch, MagicMock

import pytest

from spike_executor.test_executor import run_cluster_tests


PASS_STDOUT = """\
Creating ephemeral namespace spike-test-myproj...
Namespace spike-test-myproj created.
Applying restricted-v2 SCC to default service account...
SCC_CHECK [PASS]
Deploying UBI minimal image...
Waiting for pod readiness...
UBI_CHECK [PASS]
Tearing down namespace spike-test-myproj...
"""

FAIL_STDOUT = """\
Creating ephemeral namespace spike-test-myproj...
Namespace spike-test-myproj created.
Applying restricted-v2 SCC to default service account...
SCC_CHECK [FAIL]
UBI_CHECK [FAIL]
"""

MIXED_STDOUT = """\
SCC_CHECK [PASS]
UBI_CHECK [FAIL]
"""


class TestRunClusterTests:
    @patch("spike_executor.test_executor.subprocess.run")
    def test_all_pass(self, mock_run):
        mock_run.return_value = MagicMock(
            stdout=PASS_STDOUT, stderr="", returncode=0,
        )
        result = run_cluster_tests("myproj")
        assert result == {"scc_check": True, "ubi_check": True}

    @patch("spike_executor.test_executor.subprocess.run")
    def test_all_fail(self, mock_run):
        mock_run.return_value = MagicMock(
            stdout=FAIL_STDOUT, stderr="", returncode=0,
        )
        result = run_cluster_tests("myproj")
        assert result == {"scc_check": False, "ubi_check": False}

    @patch("spike_executor.test_executor.subprocess.run")
    def test_mixed_results(self, mock_run):
        mock_run.return_value = MagicMock(
            stdout=MIXED_STDOUT, stderr="", returncode=0,
        )
        result = run_cluster_tests("myproj")
        assert result == {"scc_check": True, "ubi_check": False}

    @patch("spike_executor.test_executor.subprocess.run")
    def test_script_error(self, mock_run):
        mock_run.side_effect = subprocess.CalledProcessError(
            returncode=1, cmd="openshift_tests.sh",
        )
        with pytest.raises(RuntimeError, match="Cluster test script failed"):
            run_cluster_tests("myproj")

    @patch("spike_executor.test_executor.subprocess.run")
    def test_calls_correct_script(self, mock_run):
        mock_run.return_value = MagicMock(
            stdout=PASS_STDOUT, stderr="", returncode=0,
        )
        run_cluster_tests("testproj")
        args = mock_run.call_args[0][0]
        assert "openshift_tests.sh" in args[1]
        assert args[2] == "testproj"
