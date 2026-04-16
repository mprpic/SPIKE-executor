import pytest
from jinja2 import TemplateNotFound, UndefinedError

from spike_executor.plan_generator import render_template


SAMPLE_CONTEXT = {
    "project": "test-project",
    "date": "2026-04-16",
    "hypothesis": "GPU workloads can run rootless under restricted-v2 SCC",
    "objectives": ["Validate SCC compliance", "Test UBI compatibility"],
    "risks": ["Cluster unavailable", "SCC policy changes"],
    "timeline_days": 10,
    "openshift_version": "4.14",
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

    def test_render_template_missing_variable(self, artifact_dir, template_dir):
        output = artifact_dir / "spike_plan.md"
        incomplete_context = {"project": "test"}
        with pytest.raises(UndefinedError):
            render_template(
                "spike_plan.md.j2", str(output), incomplete_context,
                templates_dir=str(template_dir),
            )

    def test_render_template_creates_parent_dirs(self, tmp_path, template_dir):
        output = tmp_path / "deep" / "nested" / "spike_plan.md"
        result = render_template(
            "spike_plan.md.j2", str(output), SAMPLE_CONTEXT,
            templates_dir=str(template_dir),
        )
        assert result.exists()

    def test_render_substitutes_list_variables(self, artifact_dir, template_dir):
        output = artifact_dir / "spike_plan.md"
        render_template(
            "spike_plan.md.j2", str(output), SAMPLE_CONTEXT,
            templates_dir=str(template_dir),
        )
        content = output.read_text()
        assert "Validate SCC compliance" in content
        assert "Test UBI compatibility" in content
