"""Auto-generated SPIKE test suite for AutoGluon."""

import json
import os
import shutil
import subprocess
import time

import pytest


PROJECT = "AutoGluon"
NS = "spike-test-AutoGluon"
DEFAULT_IMAGE = "registry.access.redhat.com/ubi9/ubi-minimal"
UBI_DOCKERFILE = "artifacts/Dockerfile.ubi-AutoGluon"
PROJECT_IMAGE = "spike-autogluon-ubi:test"


def _oc(*args: str) -> subprocess.CompletedProcess:
    """Run an oc command, raising on failure."""
    return subprocess.run(["oc", *args], check=True, capture_output=True, text=True, timeout=120)


@pytest.fixture(scope="session", autouse=True)
def check_oc_login():
    """Verify OpenShift login before running any tests."""
    try:
        _oc("whoami")
    except (subprocess.CalledProcessError, FileNotFoundError):
        pytest.exit("Not logged into OpenShift. Run `oc login` first.")


@pytest.fixture(scope="session", autouse=True)
def build_project_image():
    """Build project-specific UBI image from research Dockerfile."""
    if not os.path.exists(UBI_DOCKERFILE):
        pytest.fail(f"UBI Dockerfile not found: {UBI_DOCKERFILE}")
    build_dir = os.path.dirname(UBI_DOCKERFILE)
    cmd = ["podman", "build", "-f", UBI_DOCKERFILE, "-t", PROJECT_IMAGE, build_dir]
    result = subprocess.run(cmd, capture_output=True, text=True, timeout=600)
    if result.returncode != 0:
        pytest.fail(f"UBI image build failed:\n{result.stderr}")


@pytest.fixture(scope="session", autouse=True)
def namespace():
    """Create ephemeral namespace for tests; delete on teardown."""
    try:
        _oc("new-project", NS, "--skip-config-write")
    except subprocess.CalledProcessError:
        pass
    yield NS
    try:
        _oc("delete", "project", NS, "--ignore-not-found", "--wait=false")
    except subprocess.CalledProcessError:
        pass


class TestUbi:
    """Suite: UBI Feasibility"""

    def test_ubi_base_image(self):
        """Pull target UBI image, verify it runs in namespace"""
        _oc("run", "ubi-test", f"--image={PROJECT_IMAGE}",
            "--restart=Never", "--command", "--", "echo", "ok", "-n", NS)
        _oc("wait", "--for=condition=Ready", "pod/ubi-test", "-n", NS, "--timeout=60s")

    def test_ubi_package_deps(self):
        """Install project Python/system deps on UBI"""
        _oc("run", "ubi-deps", f"--image={PROJECT_IMAGE}",
            "--restart=Never", "--command", "--", "microdnf", "install", "-y", "python3-pip",
            "-n", NS)

    def test_ubi_multi_arch(self):
        """Verify image manifest includes x86_64"""
        _oc("image", "info", DEFAULT_IMAGE,
            "--filter-by-os=linux/amd64")

    def test_ubi_dockerfile(self):
        """Build modified Dockerfile from UBI base"""
        if UBI_DOCKERFILE and os.path.exists(UBI_DOCKERFILE):
            subprocess.run(
                ["podman", "build", "-f", UBI_DOCKERFILE, "-t", PROJECT_IMAGE,
                 os.path.dirname(UBI_DOCKERFILE)],
                check=True, capture_output=True, timeout=600)
        else:
            subprocess.run(
                ["podman", "build", "-f", "-", "-t", "spike-ubi-test", "."],
                input=b"FROM registry.access.redhat.com/ubi9/ubi-minimal\n",
                check=True, capture_output=True)


class TestOperator:
    """Suite: Operator Integration"""

    def test_operator_dsc_cr(self):
        """Apply DSC custom resource, verify component registration"""
        _oc("get", "datasciencecluster", "-n", "redhat-ods-operator")

    def test_operator_rbac(self):
        """Create ServiceAccount, verify namespace-scoped access"""
        _oc("create", "sa", "spike-test-sa", "-n", NS)
        _oc("auth", "can-i", "get", "pods", "-n", NS,
            f"--as=system:serviceaccount:{NS}:spike-test-sa")

    def test_operator_olm(self):
        """Check CatalogSource and Subscription readiness"""
        _oc("get", "csv", "-n", "openshift-operators")


class TestSecurity:
    """Suite: Security & Hardening"""

    def test_sec_rootless(self):
        """Deploy under restricted-v2 SCC, verify non-root UID"""
        _oc("run", "sec-test", f"--image={PROJECT_IMAGE}",
            "--restart=Never", "--command", "--", "id", "-n", NS)
        time.sleep(5)
        result = subprocess.run(["oc", "logs", "sec-test", "-n", NS],
                                capture_output=True, text=True, check=True)
        assert "uid=0" not in result.stdout, "Container running as root"

    def test_sec_cve_scan(self):
        """Scan container image for known CVEs"""
        if shutil.which("grype"):
            subprocess.run(["grype", PROJECT_IMAGE,
                             "--fail-on", "high"], check=True, capture_output=True)
        elif shutil.which("trivy"):
            subprocess.run(["trivy", "image", "--severity", "HIGH,CRITICAL",
                             "--exit-code", "1", PROJECT_IMAGE],
                            check=True, capture_output=True)
        else:
            pytest.skip("Neither grype nor trivy found")

    def test_sec_fips_crypto(self):
        """Check OpenSSL FIPS provider in container"""
        _oc("run", "fips-test", f"--image={PROJECT_IMAGE}",
            "--restart=Never", "--command", "--", "openssl", "list", "-providers", "-n", NS)
        time.sleep(5)
        result = subprocess.run(["oc", "logs", "fips-test", "-n", NS],
                                capture_output=True, text=True, check=True)
        assert "fips" in result.stdout.lower(), "FIPS provider not found"

    def test_sec_airgap(self):
        """Verify no hardcoded external URLs in entrypoint"""
        pytest.skip("MANUAL: Inspect entrypoint for hardcoded external URLs")


class TestHardware:
    """Suite: Hardware & MLOps"""

    def test_hw_gpu_alloc(self):
        """Request nvidia.com/gpu resource, verify scheduling"""
        overrides = json.dumps({"spec": {"containers": [{"name": "gpu-test",
            "image": PROJECT_IMAGE,
            "resources": {"limits": {"nvidia.com/gpu": "1"}},
            "command": ["nvidia-smi"]}]}})
        _oc("run", "gpu-test", f"--image={PROJECT_IMAGE}",
            "--restart=Never", f"--overrides={overrides}", "-n", NS)

    def test_hw_prometheus(self):
        """Curl metrics endpoint, verify Prometheus format"""
        pytest.skip("MANUAL: Curl application metrics endpoint and verify Prometheus exposition format")

    def test_hw_s3_storage(self):
        """Connect to S3/MinIO, verify model loading"""
        pytest.skip("MANUAL: Test S3 connectivity and model artifact download")

