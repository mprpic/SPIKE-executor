import os

import pytest

from spike_executor.test_generator import (
    parse_plan_phase2,
    generate_test_script,
    generate_test_plan,
    SUITE_CHECKS,
)


SAMPLE_PLAN = """\
# SPIKE Investigation Plan: test-project

**Date:** 2026-04-16

---

## Phase 1: Community Health & Project Discovery

### 1.1 Community Health
Some content here.

---

## Phase 2: RHOAI-Specific Integration

### 2.1 UBI Feasibility

- **Analyze Dockerfiles:** Identify current base images
- **Select Target UBI:** Determine the appropriate UBI tier
- **Assess Package Availability:** Verify required upstream packages
- **Evaluate Multi-Architecture Support:** Ensure images can be built for x86_64

### 2.2 Operator Integration

- **Map to DataScienceCluster (DSC):** Determine how the project will be represented
- **Identify OLM Needs:** Assess if the project brings its own operator
- **Assess RBAC & Multi-Tenancy:** Evaluate authentication and authorization

### 2.3 Security & Enterprise Hardening

- **Run Rootless Container Checks:** Verify non-root execution
- **Audit Software Supply Chain:** Scan for known CVEs
- **Evaluate FIPS Compliance:** Check crypto modules
- **Plan for Air-Gapped Environments:** Verify no hardcoded URLs

### 2.4 Hardware & MLOps Synergy

- **Test NVIDIA GPU Operator Synergy:** Validate GPU resource allocation
- **Verify Telemetry & Observability:** Ensure Prometheus metrics
- **Assess Data Plane Integration:** Test S3/MinIO connections

---

## Phase 3: SPIKE Deliverables & Go/No-Go Decision

Some deliverables content.
"""


class TestParsePlanPhase2:
    def test_extracts_all_domains(self, tmp_path):
        plan = tmp_path / "plan.md"
        plan.write_text(SAMPLE_PLAN)
        result = parse_plan_phase2(str(plan))
        assert set(result.keys()) == {"ubi", "operator", "security", "hardware"}

    def test_ubi_items(self, tmp_path):
        plan = tmp_path / "plan.md"
        plan.write_text(SAMPLE_PLAN)
        result = parse_plan_phase2(str(plan))
        assert len(result["ubi"]) == 4
        assert "Analyze Dockerfiles" in result["ubi"]

    def test_operator_items(self, tmp_path):
        plan = tmp_path / "plan.md"
        plan.write_text(SAMPLE_PLAN)
        result = parse_plan_phase2(str(plan))
        assert len(result["operator"]) == 3

    def test_security_items(self, tmp_path):
        plan = tmp_path / "plan.md"
        plan.write_text(SAMPLE_PLAN)
        result = parse_plan_phase2(str(plan))
        assert len(result["security"]) == 4

    def test_hardware_items(self, tmp_path):
        plan = tmp_path / "plan.md"
        plan.write_text(SAMPLE_PLAN)
        result = parse_plan_phase2(str(plan))
        assert len(result["hardware"]) == 3

    def test_empty_plan(self, tmp_path):
        plan = tmp_path / "plan.md"
        plan.write_text("# Empty plan\nNo Phase 2 here.")
        result = parse_plan_phase2(str(plan))
        for domain_items in result.values():
            assert domain_items == []


class TestGenerateTestSuite:
    def test_creates_python_file(self, tmp_path):
        phase2 = {"ubi": ["item1"], "operator": [], "security": [], "hardware": []}
        path = generate_test_script(phase2, "myproj", str(tmp_path))
        assert path.exists()
        assert path.name == "test_suite_myproj.py"

    def test_file_is_valid_python(self, tmp_path):
        phase2 = {"ubi": [], "operator": [], "security": [], "hardware": []}
        path = generate_test_script(phase2, "myproj", str(tmp_path))
        content = path.read_text()
        compile(content, str(path), "exec")

    def test_imports_pytest(self, tmp_path):
        phase2 = {"ubi": [], "operator": [], "security": [], "hardware": []}
        path = generate_test_script(phase2, "myproj", str(tmp_path))
        content = path.read_text()
        assert "import pytest" in content

    def test_has_oc_login_fixture(self, tmp_path):
        phase2 = {"ubi": [], "operator": [], "security": [], "hardware": []}
        path = generate_test_script(phase2, "myproj", str(tmp_path))
        content = path.read_text()
        assert "def check_oc_login" in content
        assert "oc" in content

    def test_has_namespace_fixture_with_cleanup(self, tmp_path):
        phase2 = {"ubi": [], "operator": [], "security": [], "hardware": []}
        path = generate_test_script(phase2, "myproj", str(tmp_path))
        content = path.read_text()
        assert "def namespace" in content
        assert "yield" in content
        assert "delete" in content

    def test_has_oc_helper(self, tmp_path):
        phase2 = {"ubi": [], "operator": [], "security": [], "hardware": []}
        path = generate_test_script(phase2, "myproj", str(tmp_path))
        content = path.read_text()
        assert "def _oc(" in content

    def test_contains_all_check_ids(self, tmp_path):
        phase2 = {"ubi": ["item1"], "operator": ["item1"], "security": ["item1"], "hardware": ["item1"]}
        path = generate_test_script(phase2, "myproj", str(tmp_path))
        content = path.read_text()
        for domain_checks in SUITE_CHECKS.values():
            for check_id, _, _ in domain_checks:
                assert f"def test_{check_id}" in content

    def test_groups_by_domain_class(self, tmp_path):
        phase2 = {"ubi": ["item1"], "operator": ["item1"], "security": ["item1"], "hardware": ["item1"]}
        path = generate_test_script(phase2, "myproj", str(tmp_path))
        content = path.read_text()
        assert "class TestUbi" in content
        assert "class TestOperator" in content
        assert "class TestSecurity" in content
        assert "class TestHardware" in content

    def test_creates_output_directory(self, tmp_path):
        out = tmp_path / "deep" / "nested"
        phase2 = {"ubi": [], "operator": [], "security": [], "hardware": []}
        path = generate_test_script(phase2, "myproj", str(out))
        assert path.exists()

    def test_contains_project_name(self, tmp_path):
        phase2 = {"ubi": [], "operator": [], "security": [], "hardware": []}
        path = generate_test_script(phase2, "myproj", str(tmp_path))
        content = path.read_text()
        assert 'PROJECT = "myproj"' in content
        assert 'NS = "spike-test-myproj"' in content


class TestGenerateTestPlan:
    def test_creates_plan_file(self, tmp_path, template_dir):
        path = generate_test_plan("myproj", str(tmp_path), templates_dir=str(template_dir))
        assert path.exists()
        assert path.name == "Test-Plan-myproj.md"

    def test_plan_contains_project_name(self, tmp_path, template_dir):
        path = generate_test_plan("myproj", str(tmp_path), templates_dir=str(template_dir))
        content = path.read_text()
        assert "myproj" in content

    def test_plan_contains_all_suites(self, tmp_path, template_dir):
        path = generate_test_plan("myproj", str(tmp_path), templates_dir=str(template_dir))
        content = path.read_text()
        assert "Suite 1: UBI Feasibility" in content
        assert "Suite 2: Operator Integration" in content
        assert "Suite 3: Security" in content
        assert "Suite 4: Hardware" in content


class TestProjectSpecificUbiImage:
    def test_uses_default_image_without_dockerfile(self, tmp_path):
        phase2 = {"ubi": ["item1"], "operator": [], "security": [], "hardware": []}
        path = generate_test_script(phase2, "myproj", str(tmp_path))
        content = path.read_text()
        assert "UBI_DOCKERFILE = None" in content
        assert 'PROJECT_IMAGE = DEFAULT_IMAGE' in content
        assert "def build_project_image" not in content

    def test_uses_project_image_with_dockerfile(self, tmp_path):
        dockerfile = tmp_path / "Dockerfile.ubi-myproj"
        dockerfile.write_text("FROM registry.access.redhat.com/ubi9/ubi-minimal\n")
        phase2 = {"ubi": ["item1"], "operator": [], "security": [], "hardware": []}
        path = generate_test_script(phase2, "myproj", str(tmp_path), ubi_dockerfile_path=str(dockerfile))
        content = path.read_text()
        assert f'UBI_DOCKERFILE = "{dockerfile}"' in content
        assert 'PROJECT_IMAGE = "spike-myproj-ubi:test"' in content
        assert "def build_project_image" in content

    def test_generated_code_is_valid_python_with_dockerfile(self, tmp_path):
        dockerfile = tmp_path / "Dockerfile.ubi-myproj"
        dockerfile.write_text("FROM registry.access.redhat.com/ubi9/ubi-minimal\n")
        phase2 = {"ubi": [], "operator": [], "security": [], "hardware": []}
        path = generate_test_script(phase2, "myproj", str(tmp_path), ubi_dockerfile_path=str(dockerfile))
        content = path.read_text()
        compile(content, str(path), "exec")

    def test_project_image_used_in_checks(self, tmp_path):
        dockerfile = tmp_path / "Dockerfile.ubi-myproj"
        dockerfile.write_text("FROM registry.access.redhat.com/ubi9/ubi-minimal\n")
        phase2 = {"ubi": ["item1"], "operator": [], "security": ["item1"], "hardware": ["item1"]}
        path = generate_test_script(phase2, "myproj", str(tmp_path), ubi_dockerfile_path=str(dockerfile))
        content = path.read_text()
        assert "PROJECT_IMAGE" in content
        assert "DEFAULT_IMAGE" in content
