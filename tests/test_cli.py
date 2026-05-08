from unittest.mock import patch, MagicMock
from pathlib import Path

import yaml
from typer.testing import CliRunner

from spike_executor.cli import app


runner = CliRunner()


class TestGeneratePlan:
    @patch("spike_executor.cli.render_template")
    def test_success(self, mock_render):
        mock_render.return_value = Path("artifacts/SPIKE-Plan-myproject.md")
        result = runner.invoke(app, ["generate-plan", "myproject"])
        assert result.exit_code == 0
        assert "SPIKE plan generated" in result.output
        assert "Approve Plan" in result.output
        mock_render.assert_called_once()

    @patch("spike_executor.cli.render_template")
    def test_output_mentions_project(self, mock_render):
        mock_render.return_value = Path("artifacts/SPIKE-Plan-myproject.md")
        result = runner.invoke(app, ["generate-plan", "myproject"])
        assert "myproject" in result.output

    @patch("spike_executor.cli.render_template")
    def test_artifact_path(self, mock_render):
        mock_render.return_value = Path("artifacts/SPIKE-Plan-myproject.md")
        runner.invoke(app, ["generate-plan", "myproject"])
        call_args = mock_render.call_args
        assert "SPIKE-Plan-myproject.md" in call_args[0][1]


class TestPreviewJira:
    @patch("spike_executor.cli.render_template")
    def test_spike_preview(self, mock_render, work_dir):
        mock_render.return_value = Path("artifacts/SPIKE-Jira-Preview-myproject.md")
        result = runner.invoke(app, ["preview-jira", "myproject", "--type", "spike"])
        assert result.exit_code == 0
        assert "Jira structure preview generated" in result.output
        assert "Create SPIKE Jiras" in result.output

    @patch("spike_executor.cli.render_template")
    def test_shows_counts(self, mock_render, work_dir):
        mock_render.return_value = Path("artifacts/SPIKE-Jira-Preview-myproject.md")
        result = runner.invoke(app, ["preview-jira", "myproject", "--type", "spike"])
        assert "epics" in result.output
        assert "stories" in result.output


class TestSyncJira:
    @patch("spike_executor.cli.render_template")
    @patch("spike_executor.cli.build_jira_payloads")
    @patch("spike_executor.cli.create_jira_epics")
    def test_sync_with_jira(self, mock_create, mock_build, mock_render, work_dir, monkeypatch):
        mock_build.return_value = [{"fields": {"issuetype": {"name": "Epic"}, "summary": "Test"}}]
        mock_create.return_value = [{"key": "PROJ-1"}]
        mock_render.return_value = Path("artifacts/SPIKE-Jira-Tickets-myproject.md")
        monkeypatch.setenv("JIRA_URL", "https://jira.example.com")
        monkeypatch.setenv("JIRA_USERNAME", "user")
        monkeypatch.setenv("JIRA_API_TOKEN", "token")
        result = runner.invoke(app, ["sync-jira", "myproject"])
        assert result.exit_code == 0
        assert "PROJ-1" in result.output
        assert "SPIKE issues synced" in result.output

    @patch("spike_executor.cli.render_template")
    @patch("spike_executor.cli.build_jira_payloads")
    def test_dry_run_no_jira_url(self, mock_build, mock_render, work_dir, monkeypatch):
        mock_build.return_value = [{"fields": {"issuetype": {"name": "Epic"}, "summary": "Test"}}]
        mock_render.return_value = Path("artifacts/SPIKE-Jira-Tickets-myproject.md")
        monkeypatch.delenv("JIRA_URL", raising=False)
        result = runner.invoke(app, ["sync-jira", "myproject"])
        assert "DRY-RUN" in result.output

    @patch("spike_executor.cli.render_template")
    @patch("spike_executor.cli.build_jira_payloads")
    @patch("spike_executor.cli.create_jira_epics")
    def test_next_step_message(self, mock_create, mock_build, mock_render, work_dir, monkeypatch):
        mock_build.return_value = [{"fields": {"issuetype": {"name": "Epic"}, "summary": "Test"}}]
        mock_create.return_value = [{"key": "PROJ-1"}]
        mock_render.return_value = Path("artifacts/Jira-Links-myproject-spike.md")
        monkeypatch.setenv("JIRA_URL", "https://jira.example.com")
        monkeypatch.setenv("JIRA_USERNAME", "user")
        monkeypatch.setenv("JIRA_API_TOKEN", "token")
        result = runner.invoke(app, ["sync-jira", "myproject"])
        assert "Start Research" in result.output


class TestResearch:
    @patch("spike_executor.cli.render_template")
    def test_success(self, mock_render, work_dir):
        mock_render.return_value = Path("artifacts/Research-Findings-myproject.yaml")
        result = runner.invoke(app, ["research", "myproject"])
        assert result.exit_code == 0
        assert "Research findings YAML scaffold generated" in result.output
        assert "Approve Research" in result.output

    @patch("spike_executor.cli.render_template")
    def test_artifact_name(self, mock_render, work_dir):
        mock_render.return_value = Path("artifacts/Research-Findings-myproject.yaml")
        runner.invoke(app, ["research", "myproject"])
        first_call = mock_render.call_args_list[0]
        assert "Research-Findings-myproject.yaml" in first_call[0][1]


class TestUpdateJiraTickets:
    def test_missing_findings(self, work_dir):
        result = runner.invoke(app, ["update-jira-tickets", "myproject"])
        assert result.exit_code == 1

    def test_no_jira_url(self, work_dir, monkeypatch):
        (work_dir / "artifacts").mkdir()
        (work_dir / "artifacts" / "Research-Findings-myproject.yaml").write_text("project: myproject\n")
        monkeypatch.delenv("JIRA_URL", raising=False)
        result = runner.invoke(app, ["update-jira-tickets", "myproject"])
        assert result.exit_code == 0
        assert "JIRA_SERVER not set" in result.output

    def test_no_links_file(self, work_dir, monkeypatch):
        (work_dir / "artifacts").mkdir()
        (work_dir / "artifacts" / "Research-Findings-myproject.yaml").write_text("project: myproject\n")
        monkeypatch.setenv("JIRA_URL", "https://jira.example.com")
        monkeypatch.setenv("JIRA_USERNAME", "user")
        monkeypatch.setenv("JIRA_API_TOKEN", "token")
        result = runner.invoke(app, ["update-jira-tickets", "myproject"])
        assert result.exit_code == 0
        assert "Approve Research" in result.output

    @patch("spike_executor.cli.add_labels")
    @patch("spike_executor.cli.update_jira_issue")
    @patch("spike_executor.cli.parse_jira_links")
    def test_updates_tickets_with_findings(self, mock_parse, mock_update, mock_labels, work_dir, monkeypatch):
        (work_dir / "artifacts").mkdir()
        (work_dir / "artifacts" / "Research-Findings-myproject.yaml").write_text(
            "community_health:\n  health_assessment: Healthy\nlicense:\n  type: Apache-2.0\n  compatible: true\n"
        )
        (work_dir / "artifacts" / "Jira-Links-myproject-spike.md").write_text("placeholder")
        monkeypatch.setenv("JIRA_URL", "https://jira.example.com")
        monkeypatch.setenv("JIRA_USERNAME", "user")
        monkeypatch.setenv("JIRA_API_TOKEN", "token")
        mock_parse.return_value = ["PROJ-1", "PROJ-2", "PROJ-3"]
        mock_update.return_value = {"key": "PROJ-1", "status": "updated"}

        result = runner.invoke(app, ["update-jira-tickets", "myproject"])
        assert result.exit_code == 0
        assert "Updated: PROJ-1" in result.output
        assert "3 tickets updated" in result.output
        assert "Approve Research" in result.output
        assert mock_update.call_count == 3
        assert mock_labels.call_count == 3

    @patch("spike_executor.cli.update_jira_issue")
    @patch("spike_executor.cli.parse_jira_links")
    def test_dry_run_no_update(self, mock_parse, mock_update, work_dir, monkeypatch):
        (work_dir / "artifacts").mkdir()
        (work_dir / "artifacts" / "Research-Findings-myproject.yaml").write_text("project: myproject\n")
        (work_dir / "artifacts" / "Jira-Links-myproject-spike.md").write_text("placeholder")
        monkeypatch.setenv("JIRA_URL", "https://jira.example.com")
        monkeypatch.setenv("JIRA_USERNAME", "user")
        monkeypatch.setenv("JIRA_API_TOKEN", "token")
        mock_parse.return_value = []

        result = runner.invoke(app, ["update-jira-tickets", "myproject"])
        assert result.exit_code == 0
        assert "No real Jira ticket keys" in result.output
        mock_update.assert_not_called()


class TestGenerateTestPlanCmd:
    @patch("spike_executor.cli.generate_test_plan")
    def test_success(self, mock_plan, work_dir):
        (work_dir / "artifacts").mkdir()
        (work_dir / "artifacts" / "SPIKE-Plan-myproject.md").write_text("# Plan")
        mock_plan.return_value = Path("artifacts/Test-Plan-myproject.md")
        result = runner.invoke(app, ["generate-test-plan-cmd", "myproject"])
        assert result.exit_code == 0
        assert "Test plan generated" in result.output
        assert "Approve Test Plan" in result.output

    def test_missing_plan(self, work_dir):
        result = runner.invoke(app, ["generate-test-plan-cmd", "myproject"])
        assert result.exit_code == 1


class TestGenerateTestSuite:
    @patch("spike_executor.cli.generate_test_script")
    @patch("spike_executor.cli.parse_plan_phase2")
    def test_success(self, mock_parse, mock_script, work_dir):
        (work_dir / "artifacts").mkdir()
        (work_dir / "artifacts" / "SPIKE-Plan-myproject.md").write_text("# Plan")
        (work_dir / "artifacts" / "Test-Plan-myproject.md").write_text("# Test Plan")
        mock_parse.return_value = {"ubi": [], "operator": [], "security": [], "hardware": []}
        mock_script.return_value = Path("artifacts/test_suite_myproject.py")
        result = runner.invoke(app, ["generate-test-suite", "myproject"])
        assert result.exit_code == 0
        assert "Test suite generated" in result.output
        assert "Start Execution" in result.output

    def test_missing_plan(self, work_dir):
        result = runner.invoke(app, ["generate-test-suite", "myproject"])
        assert result.exit_code == 1

    def test_missing_test_plan(self, work_dir):
        (work_dir / "artifacts").mkdir()
        (work_dir / "artifacts" / "SPIKE-Plan-myproject.md").write_text("# Plan")
        result = runner.invoke(app, ["generate-test-suite", "myproject"])
        assert result.exit_code == 1


class TestRunTests:
    @patch("spike_executor.cli.run_generated_tests")
    def test_success(self, mock_tests, work_dir):
        (work_dir / "artifacts").mkdir()
        (work_dir / "artifacts" / "test_suite_myproject.py").write_text("# pytest suite")
        mock_tests.return_value = {"ubi_base_image": True, "sec_rootless": False}
        result = runner.invoke(app, ["run-tests", "myproject"])
        assert result.exit_code == 0
        assert "PASS" in result.output
        assert "FAIL" in result.output

    def test_missing_script(self, work_dir):
        result = runner.invoke(app, ["run-tests", "myproject"])
        assert result.exit_code == 1

    @patch("spike_executor.cli.run_generated_tests")
    def test_writes_results_yaml(self, mock_tests, work_dir):
        (work_dir / "artifacts").mkdir()
        (work_dir / "artifacts" / "test_suite_myproject.py").write_text("# pytest suite")
        mock_tests.return_value = {"ubi_base_image": True}
        runner.invoke(app, ["run-tests", "myproject"])
        results_file = work_dir / "artifacts" / "Test-Results-myproject.yaml"
        assert results_file.exists()

    @patch("spike_executor.cli.run_generated_tests")
    def test_next_step_message(self, mock_tests, work_dir):
        (work_dir / "artifacts").mkdir()
        (work_dir / "artifacts" / "test_suite_myproject.py").write_text("# pytest suite")
        mock_tests.return_value = {"ubi_base_image": True}
        result = runner.invoke(app, ["run-tests", "myproject"])
        assert "calculate-score" in result.output


class TestCalculateScore:
    def test_go_decision(self, work_dir):
        (work_dir / "artifacts").mkdir()
        all_pass = {
            "ubi_base_image": True, "ubi_package_deps": True, "ubi_multi_arch": True, "ubi_dockerfile": True,
            "operator_dsc_cr": True, "operator_rbac": True, "operator_olm": True,
            "sec_rootless": True, "sec_cve_scan": True, "sec_fips_crypto": True, "sec_airgap": True,
            "hw_gpu_alloc": True, "hw_prometheus": True, "hw_s3_storage": True,
        }
        with open(work_dir / "artifacts" / "Test-Results-myproject.yaml", "w") as f:
            yaml.dump(all_pass, f)
        result = runner.invoke(app, ["calculate-score", "myproject"])
        assert result.exit_code == 0
        assert "GO" in result.output
        assert "100/100" in result.output
        assert "Generate RFE" in result.output

    def test_nogo_decision(self, work_dir):
        (work_dir / "artifacts").mkdir()
        all_fail = {"ubi_base_image": False, "sec_rootless": False}
        with open(work_dir / "artifacts" / "Test-Results-myproject.yaml", "w") as f:
            yaml.dump(all_fail, f)
        result = runner.invoke(app, ["calculate-score", "myproject"])
        assert "NO-GO" in result.output
        assert "does not meet feasibility threshold" in result.output

    def test_missing_results(self, work_dir):
        result = runner.invoke(app, ["calculate-score", "myproject"])
        assert result.exit_code == 1

    @patch("spike_executor.cli.render_template")
    def test_writes_feasibility_report(self, mock_render, work_dir):
        mock_render.return_value = Path("artifacts/Feasibility-Report-myproject.md")
        (work_dir / "artifacts").mkdir()
        with open(work_dir / "artifacts" / "Test-Results-myproject.yaml", "w") as f:
            yaml.dump({"ubi_base_image": True}, f)
        runner.invoke(app, ["calculate-score", "myproject"])
        report = work_dir / "artifacts" / "Feasibility-Report-myproject.yaml"
        assert report.exists()
        data = yaml.safe_load(report.read_text())
        assert "score" in data
        assert "decision" in data
        assert "domain_scores" in data

    @patch("spike_executor.cli.render_template")
    def test_security_gate_warning(self, mock_render, work_dir):
        mock_render.return_value = Path("artifacts/Feasibility-Report-myproject.md")
        (work_dir / "artifacts").mkdir()
        results = {
            "ubi_base_image": True, "ubi_package_deps": True, "ubi_multi_arch": True, "ubi_dockerfile": True,
            "operator_dsc_cr": True, "operator_rbac": True, "operator_olm": True,
            "sec_rootless": False, "sec_cve_scan": True, "sec_fips_crypto": True, "sec_airgap": True,
            "hw_gpu_alloc": True, "hw_prometheus": True, "hw_s3_storage": True,
        }
        with open(work_dir / "artifacts" / "Test-Results-myproject.yaml", "w") as f:
            yaml.dump(results, f)
        result = runner.invoke(app, ["calculate-score", "myproject"])
        assert "Security gate triggered" in result.output


class TestGenerateRfe:
    @patch("spike_executor.cli.render_template")
    @patch("spike_executor.cli.mark_step_complete")
    def test_success(self, mock_mark, mock_render, work_dir):
        mock_render.return_value = Path("artifacts/RFE-Input-myproject.md")
        result = runner.invoke(app, ["generate-rfe", "myproject"])
        assert result.exit_code == 0
        assert "RFE input document generated" in result.output
        assert "Approve RFE" in result.output

    @patch("spike_executor.cli.render_template")
    @patch("spike_executor.cli.mark_step_complete")
    def test_artifact_name(self, mock_mark, mock_render, work_dir):
        mock_render.return_value = Path("artifacts/RFE-Input-myproject.md")
        runner.invoke(app, ["generate-rfe", "myproject"])
        call_args = mock_render.call_args
        assert "RFE-Input-myproject.md" in call_args[0][1]

    @patch("spike_executor.cli.render_template")
    @patch("spike_executor.cli.mark_step_complete")
    def test_uses_score_data(self, mock_mark, mock_render, work_dir):
        (work_dir / "artifacts").mkdir()
        score_data = {"score": 85, "decision": "GO"}
        with open(work_dir / "artifacts" / "Feasibility-Report-myproject.yaml", "w") as f:
            yaml.dump(score_data, f)
        mock_render.return_value = Path("artifacts/RFE-Input-myproject.md")
        runner.invoke(app, ["generate-rfe", "myproject"])
        call_args = mock_render.call_args
        context = call_args[0][2]
        assert "85" in context["business_justification"]


class TestApproveRfe:
    @patch("spike_executor.cli.save_state")
    @patch("spike_executor.cli.load_state")
    @patch("spike_executor.cli.mark_step_complete")
    def test_submit_action(self, mock_mark, mock_load, mock_save, work_dir):
        (work_dir / "artifacts").mkdir()
        (work_dir / "artifacts" / "RFE-Input-myproject.md").write_text("# RFE")
        mock_load.return_value = {"completed_steps": []}
        result = runner.invoke(app, ["approve-rfe", "myproject", "--action", "submit"])
        assert result.exit_code == 0
        assert "RFE approved for submission" in result.output
        mock_mark.assert_called_once_with("myproject", "8b")

    @patch("spike_executor.cli.save_state")
    @patch("spike_executor.cli.load_state")
    def test_save_action(self, mock_load, mock_save, work_dir):
        (work_dir / "artifacts").mkdir()
        (work_dir / "artifacts" / "RFE-Input-myproject.md").write_text("# RFE")
        mock_load.return_value = {"completed_steps": []}
        result = runner.invoke(app, ["approve-rfe", "myproject", "--action", "save"])
        assert result.exit_code == 0
        assert "RFE saved for later review" in result.output
        state = mock_save.call_args[0][1]
        assert state["rfe_status"] == "pending_approval"

    def test_missing_rfe(self, work_dir):
        result = runner.invoke(app, ["approve-rfe", "myproject"])
        assert result.exit_code == 1


class TestComplete:
    @patch("spike_executor.cli.render_template")
    @patch("spike_executor.cli.mark_step_complete")
    @patch("spike_executor.cli.load_state")
    def test_generates_summary(self, mock_load, mock_mark, mock_render, work_dir):
        mock_load.return_value = {
            "completed_steps": ["2", "3", "4"],
            "rfe_status": "approved",
            "rfe_artifact": "artifacts/RFE-Input-myproject.md",
            "last_updated": "2026-05-08",
        }
        (work_dir / "artifacts").mkdir()
        score_data = {
            "score": 85,
            "decision": "GO",
            "domain_scores": {
                "ubi": {"weight": 25, "weighted_score": 25.0},
                "operator": {"weight": 20, "weighted_score": 20.0},
                "security": {"weight": 30, "weighted_score": 20.0},
                "hardware": {"weight": 25, "weighted_score": 20.0},
            },
        }
        with open(work_dir / "artifacts" / "Feasibility-Report-myproject.yaml", "w") as f:
            yaml.dump(score_data, f)

        mock_render.return_value = Path("artifacts/SPIKE-Summary-myproject.md")
        result = runner.invoke(app, ["complete", "myproject"])
        assert result.exit_code == 0
        assert "SPIKE investigation complete" in result.output
        assert "GO" in result.output
        mock_mark.assert_called_once_with("myproject", "9")

    @patch("spike_executor.cli.render_template")
    @patch("spike_executor.cli.mark_step_complete")
    @patch("spike_executor.cli.load_state")
    def test_shows_rfe_status(self, mock_load, mock_mark, mock_render, work_dir):
        mock_load.return_value = {
            "completed_steps": [],
            "rfe_status": "pending_approval",
        }
        mock_render.return_value = Path("artifacts/SPIKE-Summary-myproject.md")
        result = runner.invoke(app, ["complete", "myproject"])
        assert "pending_approval" in result.output
