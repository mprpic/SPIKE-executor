from unittest.mock import patch, MagicMock
from pathlib import Path

from typer.testing import CliRunner

from spike_executor.cli import app


runner = CliRunner()


class TestGeneratePlan:
    @patch("spike_executor.cli.render_template")
    def test_success(self, mock_render):
        mock_render.return_value = Path("artifacts/spike_plan.md")
        result = runner.invoke(app, ["generate-plan", "myproject"])
        assert result.exit_code == 0
        assert "Next step" in result.output
        mock_render.assert_called_once()

    @patch("spike_executor.cli.render_template")
    def test_output_mentions_project(self, mock_render):
        mock_render.return_value = Path("artifacts/spike_plan.md")
        result = runner.invoke(app, ["generate-plan", "myproject"])
        assert "myproject" in result.output


class TestGenerateBreakdown:
    @patch("spike_executor.cli.render_template")
    def test_success(self, mock_render):
        mock_render.return_value = Path("artifacts/jira_breakdown.md")
        result = runner.invoke(app, ["generate-breakdown", "myproject"])
        assert result.exit_code == 0
        assert "Next step" in result.output


class TestRunTests:
    @patch("spike_executor.cli.run_cluster_tests")
    def test_success(self, mock_tests):
        mock_tests.return_value = {"scc_check": True, "ubi_check": True}
        result = runner.invoke(app, ["run-tests", "myproject"])
        assert result.exit_code == 0
        assert "scc_check" in result.output
        assert "PASS" in result.output

    @patch("spike_executor.cli.run_cluster_tests")
    def test_shows_failures(self, mock_tests):
        mock_tests.return_value = {"scc_check": False, "ubi_check": False}
        result = runner.invoke(app, ["run-tests", "myproject"])
        assert "FAIL" in result.output


class TestCalculateScore:
    @patch("spike_executor.cli.calculate_final_score")
    def test_go_decision(self, mock_score):
        mock_score.return_value = (100, "GO")
        result = runner.invoke(app, ["calculate-score", "myproject"])
        assert result.exit_code == 0
        assert "GO" in result.output
        assert "Next step" in result.output

    @patch("spike_executor.cli.calculate_final_score")
    def test_nogo_decision(self, mock_score):
        mock_score.return_value = (40, "NO-GO")
        result = runner.invoke(app, ["calculate-score", "myproject"])
        assert "NO-GO" in result.output


class TestGenerateRfe:
    @patch("spike_executor.cli.render_template")
    def test_success(self, mock_render):
        mock_render.return_value = Path("artifacts/rfe_document.md")
        result = runner.invoke(app, ["generate-rfe", "myproject"])
        assert result.exit_code == 0
        assert "Next step" in result.output


class TestSyncJira:
    @patch("spike_executor.cli.parse_breakdown")
    @patch("spike_executor.cli.build_jira_payloads")
    @patch("spike_executor.cli.create_jira_epics")
    def test_success(self, mock_create, mock_build, mock_parse, tmp_path, monkeypatch):
        monkeypatch.chdir(tmp_path)
        (tmp_path / "artifacts").mkdir()
        (tmp_path / "artifacts" / "jira_breakdown.md").write_text("## EPIC: Test")
        mock_parse.return_value = [{"name": "Epic", "tasks": []}]
        mock_build.return_value = [{"fields": {}}]
        mock_create.return_value = [{"key": "PROJ-1"}]
        monkeypatch.setenv("JIRA_URL", "https://jira.example.com")
        monkeypatch.setenv("JIRA_USERNAME", "user")
        monkeypatch.setenv("JIRA_API_TOKEN", "token")
        result = runner.invoke(
            app, ["sync-jira", "myproject", "--type", "spike"],
        )
        assert result.exit_code == 0
        assert "PROJ-1" in result.output

    @patch("spike_executor.cli.parse_breakdown")
    @patch("spike_executor.cli.build_jira_payloads")
    @patch("spike_executor.cli.create_jira_epics")
    def test_shows_next_step(self, mock_create, mock_build, mock_parse, tmp_path, monkeypatch):
        monkeypatch.chdir(tmp_path)
        (tmp_path / "artifacts").mkdir()
        (tmp_path / "artifacts" / "jira_breakdown.md").write_text("")
        mock_parse.return_value = []
        mock_build.return_value = []
        mock_create.return_value = []
        result = runner.invoke(
            app, ["sync-jira", "myproject", "--type", "spike"],
        )
        assert "Next step" in result.output or "Complete" in result.output or "DRY-RUN" in result.output
