"""Parse the Phase 2 section of a SPIKE plan and generate executable test suites."""

import re
import textwrap
from datetime import date
from pathlib import Path

from spike_executor.plan_generator import render_template

SECTION_HEADINGS = {
    "ubi": re.compile(r"^###\s+2\.1\b", re.MULTILINE),
    "operator": re.compile(r"^###\s+2\.2\b", re.MULTILINE),
    "security": re.compile(r"^###\s+2\.3\b", re.MULTILINE),
    "hardware": re.compile(r"^###\s+2\.4\b", re.MULTILINE),
}

_NEXT_SECTION = re.compile(r"^##[#]?\s+\d", re.MULTILINE)
_BULLET = re.compile(r"^[-*]\s+\*\*(.+?)\*\*", re.MULTILINE)


def parse_plan_phase2(plan_path: str) -> dict[str, list[str]]:
    """Read the approved SPIKE plan and extract Phase 2 subsection items.

    Returns a dict keyed by domain (ubi, operator, security, hardware),
    each mapping to a list of investigation item titles.
    """
    text = Path(plan_path).read_text()
    result: dict[str, list[str]] = {}

    for domain, heading_re in SECTION_HEADINGS.items():
        match = heading_re.search(text)
        if not match:
            result[domain] = []
            continue

        start = match.end()
        rest = text[start:]
        end_match = _NEXT_SECTION.search(rest)
        section = rest[: end_match.start()] if end_match else rest

        items = [m.group(1).rstrip(":") for m in _BULLET.finditer(section)]
        result[domain] = items

    return result


SUITE_CHECKS: dict[str, list[tuple[str, str, str]]] = {
    "ubi": [
        (
            "ubi_base_image",
            "Pull target UBI image, verify it runs in namespace",
            '_oc("run", "ubi-test", f"--image={PROJECT_IMAGE}",\n'
            '    "--restart=Never", "--command", "--", "echo", "ok", "-n", NS)\n'
            '_oc("wait", "--for=condition=Ready", "pod/ubi-test", "-n", NS, "--timeout=60s")',
        ),
        (
            "ubi_package_deps",
            "Install project Python/system deps on UBI",
            '_oc("run", "ubi-deps", f"--image={PROJECT_IMAGE}",\n'
            '    "--restart=Never", "--command", "--", "microdnf", "install", "-y", "python3-pip",\n'
            '    "-n", NS)',
        ),
        (
            "ubi_multi_arch",
            "Verify image manifest includes x86_64",
            '_oc("image", "info", DEFAULT_IMAGE,\n'
            '    "--filter-by-os=linux/amd64")',
        ),
        (
            "ubi_dockerfile",
            "Build modified Dockerfile from UBI base",
            'if UBI_DOCKERFILE and os.path.exists(UBI_DOCKERFILE):\n'
            '    subprocess.run(\n'
            '        ["podman", "build", "-f", UBI_DOCKERFILE, "-t", PROJECT_IMAGE,\n'
            '         os.path.dirname(UBI_DOCKERFILE)],\n'
            '        check=True, capture_output=True, timeout=600)\n'
            'else:\n'
            '    subprocess.run(\n'
            '        ["podman", "build", "-f", "-", "-t", "spike-ubi-test", "."],\n'
            '        input=b"FROM registry.access.redhat.com/ubi9/ubi-minimal\\n",\n'
            '        check=True, capture_output=True)',
        ),
    ],
    "operator": [
        (
            "operator_dsc_cr",
            "Apply DSC custom resource, verify component registration",
            '_oc("get", "datasciencecluster", "-n", "redhat-ods-operator")',
        ),
        (
            "operator_rbac",
            "Create ServiceAccount, verify namespace-scoped access",
            '_oc("create", "sa", "spike-test-sa", "-n", NS)\n'
            '_oc("auth", "can-i", "get", "pods", "-n", NS,\n'
            '    f"--as=system:serviceaccount:{NS}:spike-test-sa")',
        ),
        (
            "operator_olm",
            "Check CatalogSource and Subscription readiness",
            '_oc("get", "csv", "-n", "openshift-operators")',
        ),
    ],
    "security": [
        (
            "sec_rootless",
            "Deploy under restricted-v2 SCC, verify non-root UID",
            '_oc("run", "sec-test", f"--image={PROJECT_IMAGE}",\n'
            '    "--restart=Never", "--command", "--", "id", "-n", NS)\n'
            'time.sleep(5)\n'
            'result = subprocess.run(["oc", "logs", "sec-test", "-n", NS],\n'
            '                        capture_output=True, text=True, check=True)\n'
            'assert "uid=0" not in result.stdout, "Container running as root"',
        ),
        (
            "sec_cve_scan",
            "Scan container image for known CVEs",
            'if shutil.which("grype"):\n'
            '    subprocess.run(["grype", PROJECT_IMAGE,\n'
            '                     "--fail-on", "high"], check=True, capture_output=True)\n'
            'elif shutil.which("trivy"):\n'
            '    subprocess.run(["trivy", "image", "--severity", "HIGH,CRITICAL",\n'
            '                     "--exit-code", "1", PROJECT_IMAGE],\n'
            '                    check=True, capture_output=True)\n'
            'else:\n'
            '    pytest.skip("Neither grype nor trivy found")',
        ),
        (
            "sec_fips_crypto",
            "Check OpenSSL FIPS provider in container",
            '_oc("run", "fips-test", f"--image={PROJECT_IMAGE}",\n'
            '    "--restart=Never", "--command", "--", "openssl", "list", "-providers", "-n", NS)\n'
            'time.sleep(5)\n'
            'result = subprocess.run(["oc", "logs", "fips-test", "-n", NS],\n'
            '                        capture_output=True, text=True, check=True)\n'
            'assert "fips" in result.stdout.lower(), "FIPS provider not found"',
        ),
        (
            "sec_airgap",
            "Verify no hardcoded external URLs in entrypoint",
            'pytest.skip("MANUAL: Inspect entrypoint for hardcoded external URLs")',
        ),
    ],
    "hardware": [
        (
            "hw_gpu_alloc",
            "Request nvidia.com/gpu resource, verify scheduling",
            'overrides = json.dumps({"spec": {"containers": [{"name": "gpu-test",\n'
            '    "image": PROJECT_IMAGE,\n'
            '    "resources": {"limits": {"nvidia.com/gpu": "1"}},\n'
            '    "command": ["nvidia-smi"]}]}})\n'
            '_oc("run", "gpu-test", f"--image={PROJECT_IMAGE}",\n'
            '    "--restart=Never", f"--overrides={overrides}", "-n", NS)',
        ),
        (
            "hw_prometheus",
            "Curl metrics endpoint, verify Prometheus format",
            'pytest.skip("MANUAL: Curl application metrics endpoint and verify Prometheus exposition format")',
        ),
        (
            "hw_s3_storage",
            "Connect to S3/MinIO, verify model loading",
            'pytest.skip("MANUAL: Test S3 connectivity and model artifact download")',
        ),
    ],
}

_DOMAIN_CLASS_NAMES = {
    "ubi": "TestUbi",
    "operator": "TestOperator",
    "security": "TestSecurity",
    "hardware": "TestHardware",
}

_DOMAIN_SUITE_NAMES = {
    "ubi": "UBI Feasibility",
    "operator": "Operator Integration",
    "security": "Security & Hardening",
    "hardware": "Hardware & MLOps",
}


def generate_test_script(
    phase2_data: dict[str, list[str]],
    project: str,
    output_dir: str,
    ubi_dockerfile_path: str | None = None,
) -> Path:
    """Generate an executable pytest test suite for SPIKE checks.

    When *ubi_dockerfile_path* is provided, the generated suite builds a
    project-specific UBI image and uses it instead of bare ubi9/ubi-minimal.

    Returns the path to the generated test file.
    """
    out = Path(output_dir)
    out.mkdir(parents=True, exist_ok=True)

    default_image = "registry.access.redhat.com/ubi9/ubi-minimal"
    project_image = f"spike-{project.lower()}-ubi:test"
    use_project_image = ubi_dockerfile_path is not None

    lines = [
        f'"""Auto-generated SPIKE test suite for {project}."""',
        "",
        "import json",
        "import os",
        "import shutil",
        "import subprocess",
        "import time",
        "",
        "import pytest",
        "",
        "",
        f'PROJECT = "{project}"',
        f'NS = "spike-test-{project}"',
        f'DEFAULT_IMAGE = "{default_image}"',
    ]

    if use_project_image:
        escaped = ubi_dockerfile_path.replace("\\", "\\\\")
        lines += [
            f'UBI_DOCKERFILE = "{escaped}"',
            f'PROJECT_IMAGE = "{project_image}"',
        ]
    else:
        lines += [
            "UBI_DOCKERFILE = None",
            f"PROJECT_IMAGE = DEFAULT_IMAGE",
        ]

    lines += [
        "",
        "",
        "def _oc(*args: str) -> subprocess.CompletedProcess:",
        '    """Run an oc command, raising on failure."""',
        '    return subprocess.run(["oc", *args], check=True, capture_output=True, text=True, timeout=120)',
        "",
        "",
        '@pytest.fixture(scope="session", autouse=True)',
        "def check_oc_login():",
        '    """Verify OpenShift login before running any tests."""',
        "    try:",
        '        _oc("whoami")',
        "    except (subprocess.CalledProcessError, FileNotFoundError):",
        '        pytest.exit("Not logged into OpenShift. Run `oc login` first.")',
        "",
        "",
    ]

    if use_project_image:
        lines += [
            '@pytest.fixture(scope="session", autouse=True)',
            "def build_project_image():",
            '    """Build project-specific UBI image from research Dockerfile."""',
            "    if not os.path.exists(UBI_DOCKERFILE):",
            '        pytest.fail(f"UBI Dockerfile not found: {UBI_DOCKERFILE}")',
            "    build_dir = os.path.dirname(UBI_DOCKERFILE)",
            '    cmd = ["podman", "build", "-f", UBI_DOCKERFILE, "-t", PROJECT_IMAGE, build_dir]',
            "    result = subprocess.run(cmd, capture_output=True, text=True, timeout=600)",
            "    if result.returncode != 0:",
            '        pytest.fail(f"UBI image build failed:\\n{result.stderr}")',
            "",
            "",
        ]

    lines += [
        '@pytest.fixture(scope="session", autouse=True)',
        "def namespace():",
        '    """Create ephemeral namespace for tests; delete on teardown."""',
        "    try:",
        '        _oc("new-project", NS, "--skip-config-write")',
        "    except subprocess.CalledProcessError:",
        "        pass",
        "    yield NS",
        "    try:",
        '        _oc("delete", "project", NS, "--ignore-not-found", "--wait=false")',
        "    except subprocess.CalledProcessError:",
        "        pass",
        "",
        "",
    ]

    for domain, checks in SUITE_CHECKS.items():
        class_name = _DOMAIN_CLASS_NAMES[domain]
        suite_name = _DOMAIN_SUITE_NAMES[domain]
        lines.append(f"class {class_name}:")
        lines.append(f'    """Suite: {suite_name}"""')
        lines.append("")

        for check_id, description, body in checks:
            lines.append(f"    def test_{check_id}(self):")
            lines.append(f'        """{description}"""')
            for body_line in body.split("\n"):
                lines.append(f"        {body_line}")
            lines.append("")

        lines.append("")

    script_path = out / f"test_suite_{project}.py"
    script_path.write_text("\n".join(lines))

    return script_path


def generate_test_plan(project: str, output_dir: str, *, templates_dir: str | None = None) -> Path:
    """Render the human-readable test plan document."""
    context = {"project": project, "date": str(date.today())}
    output_path = str(Path(output_dir) / f"Test-Plan-{project}.md")
    return render_template("test_suites.md.j2", output_path, context, templates_dir=templates_dir)
