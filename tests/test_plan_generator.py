import pytest
from jinja2 import TemplateNotFound, UndefinedError

from spike_executor.plan_generator import render_template


SAMPLE_CONTEXT = {
    "project": "test-project",
    "date": "2026-04-16",
    "community_url": "https://github.com/test-project",
    "license_type": "Apache-2.0",
    "target_ubi_tier": "ubi9/ubi-minimal",
    "base_images": ["python:3.11-slim"],
    "operator_name": "test-operator",
    "gpu_required": "true",
    "capabilities": ["Model serving", "Inference optimization"],
    "risks": ["Cluster unavailable", "SCC policy changes"],
    "timeline_days": 10,
}


class TestRenderTemplate:
    def test_render_template_success(self, artifact_dir, template_dir):
        output = artifact_dir / "spike_plan.md"
        result = render_template(
            "spike_plan.md.j2", str(output), SAMPLE_CONTEXT,
            templates_dir=str(template_dir),
        )
        assert result.exists()
        content = result.read_text()
        assert "test-project" in content
        assert "2026-04-16" in content

    def test_render_template_writes_to_artifacts(self, artifact_dir, template_dir):
        output = artifact_dir / "spike_plan.md"
        render_template(
            "spike_plan.md.j2", str(output), SAMPLE_CONTEXT,
            templates_dir=str(template_dir),
        )
        assert output.exists()
        assert output.stat().st_size > 0

    def test_render_template_missing_template(self, artifact_dir, template_dir):
        output = artifact_dir / "missing.md"
        with pytest.raises(TemplateNotFound):
            render_template(
                "nonexistent.md.j2", str(output), SAMPLE_CONTEXT,
                templates_dir=str(template_dir),
            )

    def test_render_template_creates_parent_dirs(self, tmp_path, template_dir):
        output = tmp_path / "deep" / "nested" / "spike_plan.md"
        result = render_template(
            "spike_plan.md.j2", str(output), SAMPLE_CONTEXT,
            templates_dir=str(template_dir),
        )
        assert result.exists()

    def test_render_contains_phase2_sections(self, artifact_dir, template_dir):
        output = artifact_dir / "spike_plan.md"
        render_template(
            "spike_plan.md.j2", str(output), SAMPLE_CONTEXT,
            templates_dir=str(template_dir),
        )
        content = output.read_text()
        assert "Phase 2: RHOAI-Specific Integration" in content
        assert "2.1 UBI Feasibility" in content
        assert "2.2 Operator Integration" in content
        assert "2.3 Security" in content
        assert "2.4 Hardware" in content

    def test_render_contains_community_url(self, artifact_dir, template_dir):
        output = artifact_dir / "spike_plan.md"
        render_template(
            "spike_plan.md.j2", str(output), SAMPLE_CONTEXT,
            templates_dir=str(template_dir),
        )
        content = output.read_text()
        assert "https://github.com/test-project" in content

    def test_render_rfe_template(self, artifact_dir, template_dir):
        rfe_context = {
            "project": "test-project",
            "date": "2026-04-16",
            "title": "Test RFE",
            "priority": "Normal",
            "why_business": "Business reason",
            "why_technical": "Technical reason",
            "why_spike_evidence": "SPIKE score: 90/100",
            "what_summary": "Add test-project as supported component",
            "what_user_capabilities": ["Deploy workloads", "Monitor via dashboard"],
            "outcomes": ["Runs under restricted-v2 SCC", "UBI 9 images"],
        }
        output = artifact_dir / "rfe.md"
        result = render_template(
            "rfe_document.md.j2", str(output), rfe_context,
            templates_dir=str(template_dir),
        )
        content = result.read_text()
        assert "WHY" in content
        assert "WHAT" in content
        assert "OUTCOME" in content
        assert "Business reason" in content

    def test_render_feasibility_report_template(self, artifact_dir, template_dir):
        context = {
            "project": "test-project",
            "date": "2026-04-16",
            "score": 85,
            "decision": "GO",
            "security_gate_triggered": False,
            "domains": [
                {
                    "name": "Ubi",
                    "weight": 25,
                    "raw_score": 12,
                    "max_score": 12,
                    "weighted_score": 25.0,
                    "level": "Full Pass",
                    "checks": [
                        {"name": "ubi_base_image", "score": 3, "level": "Full Pass", "description": "UBI image pulls, runs, and pod reaches Ready state"},
                    ],
                },
            ],
            "recommendations": [],
        }
        output = artifact_dir / "feasibility.md"
        result = render_template(
            "feasibility_report.md.j2", str(output), context,
            templates_dir=str(template_dir),
        )
        content = result.read_text()
        assert "Feasibility" in content
        assert "85" in content
        assert "GO" in content

    def test_render_jira_tickets_template(self, artifact_dir, template_dir):
        context = {
            "project": "test-project",
            "date": "2026-04-16",
            "jira_url": "https://jira.example.com",
            "tickets": [
                {"key": "PROJ-1", "type": "Epic", "summary": "Test Epic", "description": "desc", "labels": ["spike"]},
            ],
        }
        output = artifact_dir / "tickets.md"
        result = render_template(
            "jira_tickets.md.j2", str(output), context,
            templates_dir=str(template_dir),
        )
        content = result.read_text()
        assert "PROJ-1" in content
        assert "Test Epic" in content

    def test_render_rfe_input_template(self, artifact_dir, template_dir):
        context = {
            "title": "Test RFE",
            "priority": "Normal",
            "size": "L",
            "summary": "Enable test-project",
            "problem_statement": "Users cannot deploy",
            "affected_customers": "Data scientists",
            "business_justification": "SPIKE validated",
            "user_scenarios": [
                {"role": "data scientist", "action": "deploy models", "reason": "manual config is hard"},
            ],
            "acceptance_criteria": ["Deploy from dashboard"],
            "success_criteria": "Successful deployment",
            "in_scope": ["T&V runtime"],
            "out_of_scope": ["Custom backends"],
            "open_questions": ["Which version?"],
        }
        output = artifact_dir / "rfe_input.md"
        result = render_template(
            "rfe_input.md.j2", str(output), context,
            templates_dir=str(template_dir),
        )
        content = result.read_text()
        assert "Test RFE" in content
        assert "data scientist" in content
