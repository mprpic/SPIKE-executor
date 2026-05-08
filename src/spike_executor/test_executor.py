"""Execute generated pytest test suites and parse JUnit XML results."""

import re
import subprocess
import tempfile
import xml.etree.ElementTree as ET
from pathlib import Path


_SCRIPTS_DIR = str(Path(__file__).resolve().parent.parent.parent / "scripts")
_CHECK_PATTERN = re.compile(r"^(\w+)\s+\[(PASS|FAIL)\]", re.MULTILINE)
_TOTAL_PASSED = re.compile(r"^TOTAL_PASSED:\s*(\d+)", re.MULTILINE)
_TOTAL_FAILED = re.compile(r"^TOTAL_FAILED:\s*(\d+)", re.MULTILINE)


def _parse_junit_xml(xml_path: str) -> dict[str, bool]:
    """Parse a JUnit XML file into a dict of check_name -> bool.

    Test function names are expected to be 'test_{check_id}'.
    The 'test_' prefix is stripped to get the check_id.
    Skipped tests are excluded from results.
    """
    tree = ET.parse(xml_path)
    root = tree.getroot()

    results: dict[str, bool] = {}
    for testcase in root.iter("testcase"):
        name = testcase.get("name", "")
        if name.startswith("test_"):
            check_id = name[5:]
        else:
            check_id = name

        has_failure = testcase.find("failure") is not None
        has_error = testcase.find("error") is not None
        has_skipped = testcase.find("skipped") is not None

        if has_skipped:
            continue
        results[check_id] = not (has_failure or has_error)

    return results


def run_generated_tests(script_path: str, project_name: str) -> dict[str, bool]:
    """Execute a generated pytest suite and parse JUnit XML results.

    Returns a dict mapping check names (lowercase) to boolean pass/fail.
    Raises RuntimeError if the script is not found or not logged in.
    """
    path = Path(script_path)
    if not path.exists():
        raise RuntimeError(f"Test script not found: {script_path}")

    with tempfile.NamedTemporaryFile(suffix=".xml", delete=False) as tmp:
        xml_path = tmp.name

    try:
        result = subprocess.run(
            ["python", "-m", "pytest", str(path), f"--junitxml={xml_path}", "-v"],
            capture_output=True,
            text=True,
        )

        combined_output = (result.stdout or "") + (result.stderr or "")
        if "Not logged into OpenShift" in combined_output:
            raise RuntimeError("Not logged into OpenShift. Run `oc login` first.")

        return _parse_junit_xml(xml_path)
    finally:
        Path(xml_path).unlink(missing_ok=True)


def run_cluster_tests(project_name: str) -> dict[str, bool]:
    """Execute the legacy static OpenShift cluster test script.

    Kept for backward compatibility.
    """
    script_path = str(Path(_SCRIPTS_DIR) / "openshift_tests.sh")

    try:
        result = subprocess.run(
            ["bash", script_path, project_name],
            capture_output=True,
            text=True,
            check=True,
        )
    except subprocess.CalledProcessError as exc:
        raise RuntimeError(
            f"Cluster test script failed with exit code {exc.returncode}: "
            f"{exc.stderr}"
        ) from exc

    results: dict[str, bool] = {}
    for match in _CHECK_PATTERN.finditer(result.stdout):
        check_name = match.group(1).lower()
        passed = match.group(2) == "PASS"
        results[check_name] = passed

    return results
