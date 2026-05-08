import subprocess
from unittest.mock import patch, MagicMock

import pytest

from spike_executor.test_executor import run_generated_tests, run_cluster_tests, _parse_junit_xml


JUNIT_ALL_PASS = """\
<?xml version="1.0" encoding="utf-8"?>
<testsuites>
  <testsuite name="pytest" tests="14" errors="0" failures="0" skipped="0">
    <testcase classname="test_suite_myproj.TestUbi" name="test_ubi_base_image" time="1.0"/>
    <testcase classname="test_suite_myproj.TestUbi" name="test_ubi_package_deps" time="1.0"/>
    <testcase classname="test_suite_myproj.TestUbi" name="test_ubi_multi_arch" time="0.5"/>
    <testcase classname="test_suite_myproj.TestUbi" name="test_ubi_dockerfile" time="2.0"/>
    <testcase classname="test_suite_myproj.TestOperator" name="test_operator_dsc_cr" time="1.0"/>
    <testcase classname="test_suite_myproj.TestOperator" name="test_operator_rbac" time="1.0"/>
    <testcase classname="test_suite_myproj.TestOperator" name="test_operator_olm" time="0.5"/>
    <testcase classname="test_suite_myproj.TestSecurity" name="test_sec_rootless" time="6.0"/>
    <testcase classname="test_suite_myproj.TestSecurity" name="test_sec_cve_scan" time="30.0"/>
    <testcase classname="test_suite_myproj.TestSecurity" name="test_sec_fips_crypto" time="6.0"/>
    <testcase classname="test_suite_myproj.TestSecurity" name="test_sec_airgap" time="0.1"/>
    <testcase classname="test_suite_myproj.TestHardware" name="test_hw_gpu_alloc" time="5.0"/>
    <testcase classname="test_suite_myproj.TestHardware" name="test_hw_prometheus" time="0.1"/>
    <testcase classname="test_suite_myproj.TestHardware" name="test_hw_s3_storage" time="0.1"/>
  </testsuite>
</testsuites>
"""

JUNIT_MIXED = """\
<?xml version="1.0" encoding="utf-8"?>
<testsuites>
  <testsuite name="pytest" tests="5" errors="0" failures="2" skipped="1">
    <testcase classname="test_suite_myproj.TestUbi" name="test_ubi_base_image" time="1.0"/>
    <testcase classname="test_suite_myproj.TestUbi" name="test_ubi_package_deps" time="1.0">
      <failure message="CalledProcessError">Command failed</failure>
    </testcase>
    <testcase classname="test_suite_myproj.TestSecurity" name="test_sec_rootless" time="6.0"/>
    <testcase classname="test_suite_myproj.TestSecurity" name="test_sec_cve_scan" time="30.0">
      <failure message="AssertionError">High CVEs found</failure>
    </testcase>
    <testcase classname="test_suite_myproj.TestHardware" name="test_hw_gpu_alloc" time="5.0">
      <skipped message="MANUAL check"/>
    </testcase>
  </testsuite>
</testsuites>
"""

LEGACY_PASS_STDOUT = """\
Creating ephemeral namespace spike-test-myproj...
Namespace spike-test-myproj created.
Applying restricted-v2 SCC to default service account...
SCC_CHECK [PASS]
Deploying UBI minimal image...
Waiting for pod readiness...
UBI_CHECK [PASS]
Tearing down namespace spike-test-myproj...
"""


class TestParseJunitXml:
    def test_all_pass(self, tmp_path):
        xml_file = tmp_path / "results.xml"
        xml_file.write_text(JUNIT_ALL_PASS)
        result = _parse_junit_xml(str(xml_file))
        assert result["ubi_base_image"] is True
        assert result["sec_rootless"] is True
        assert result["hw_gpu_alloc"] is True
        assert len(result) == 14

    def test_mixed_results(self, tmp_path):
        xml_file = tmp_path / "results.xml"
        xml_file.write_text(JUNIT_MIXED)
        result = _parse_junit_xml(str(xml_file))
        assert result["ubi_base_image"] is True
        assert result["ubi_package_deps"] is False
        assert result["sec_rootless"] is True
        assert result["sec_cve_scan"] is False

    def test_skipped_excluded(self, tmp_path):
        xml_file = tmp_path / "results.xml"
        xml_file.write_text(JUNIT_MIXED)
        result = _parse_junit_xml(str(xml_file))
        assert "hw_gpu_alloc" not in result

    def test_strips_test_prefix(self, tmp_path):
        xml_file = tmp_path / "results.xml"
        xml_file.write_text(JUNIT_ALL_PASS)
        result = _parse_junit_xml(str(xml_file))
        assert all(not k.startswith("test_") for k in result)


class TestRunGeneratedTests:
    @patch("spike_executor.test_executor._parse_junit_xml")
    @patch("spike_executor.test_executor.subprocess.run")
    def test_all_pass(self, mock_run, mock_parse, tmp_path):
        script = tmp_path / "test_suite_myproj.py"
        script.write_text("# pytest file")
        mock_run.return_value = MagicMock(stdout="", stderr="", returncode=0)
        mock_parse.return_value = {
            "ubi_base_image": True, "ubi_package_deps": True,
            "sec_rootless": True, "hw_gpu_alloc": True,
        }
        result = run_generated_tests(str(script), "myproj")
        assert result["ubi_base_image"] is True
        assert len(result) == 4

    def test_script_not_found(self):
        with pytest.raises(RuntimeError, match="Test script not found"):
            run_generated_tests("/nonexistent/test_suite.py", "myproj")

    @patch("spike_executor.test_executor.subprocess.run")
    def test_not_logged_in(self, mock_run, tmp_path):
        script = tmp_path / "test_suite_myproj.py"
        script.write_text("# pytest file")
        mock_run.return_value = MagicMock(
            stdout="Not logged into OpenShift", stderr="", returncode=1,
        )
        with pytest.raises(RuntimeError, match="Not logged into OpenShift"):
            run_generated_tests(str(script), "myproj")

    @patch("spike_executor.test_executor._parse_junit_xml")
    @patch("spike_executor.test_executor.subprocess.run")
    def test_invokes_pytest_with_junitxml(self, mock_run, mock_parse, tmp_path):
        script = tmp_path / "test_suite_myproj.py"
        script.write_text("# pytest file")
        mock_run.return_value = MagicMock(stdout="", stderr="", returncode=0)
        mock_parse.return_value = {}
        run_generated_tests(str(script), "myproj")
        call_args = mock_run.call_args[0][0]
        assert call_args[0:3] == ["python", "-m", "pytest"]
        assert any("--junitxml=" in arg for arg in call_args)


class TestRunClusterTestsLegacy:
    @patch("spike_executor.test_executor.subprocess.run")
    def test_all_pass(self, mock_run):
        mock_run.return_value = MagicMock(
            stdout=LEGACY_PASS_STDOUT, stderr="", returncode=0,
        )
        result = run_cluster_tests("myproj")
        assert result == {"scc_check": True, "ubi_check": True}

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
            stdout=LEGACY_PASS_STDOUT, stderr="", returncode=0,
        )
        run_cluster_tests("testproj")
        args = mock_run.call_args[0][0]
        assert "openshift_tests.sh" in args[1]
        assert args[2] == "testproj"
