import re
import subprocess
from pathlib import Path


_SCRIPTS_DIR = str(Path(__file__).resolve().parent.parent.parent / "scripts")
_CHECK_PATTERN = re.compile(r"^(\w+)\s+\[(PASS|FAIL)\]", re.MULTILINE)


def run_cluster_tests(project_name: str) -> dict[str, bool]:
    """Execute the OpenShift cluster test script and parse results.

    Returns a dict mapping check names (lowercase) to boolean pass/fail.
    Raises RuntimeError if the script exits non-zero.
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
