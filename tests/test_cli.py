from unittest.mock import patch, MagicMock
from pathlib import Path

import yaml
from typer.testing import CliRunner

from spike_executor.cli import app, _load_dotenv_file, _jira_env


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
    @patch("spike_executor.cli.transition_issue")
    @patch("spike_executor.cli.render_template")
    @patch("spike_executor.cli.build_jira_payloads")
    @patch("spike_executor.cli.create_jira_epics")
    def test_sync_with_jira(self, mock_create, mock_build, mock_render, mock_transition, work_dir, monkeypatch):
        mock_build.return_value = [{"fields": {"issuetype": {"name": "Epic"}, "summary": "Test"}}]
        mock_create.return_value = [{"key": "PROJ-1"}]
        mock_render.return_value = Path("artifacts/SPIKE-Jira-Tickets-myproject.md")
        mock_transition.return_value = True
        monkeypatch.setenv("JIRA_SERVER", "https://jira.example.com")
        monkeypatch.setenv("JIRA_USER", "user")
        monkeypatch.setenv("JIRA_TOKEN", "token")
        result = runner.invoke(app, ["sync-jira", "myproject"])
        assert result.exit_code == 0
        assert "PROJ-1" in result.output
        assert "SPIKE issues synced" in result.output

    @patch("spike_executor.cli.render_template")
    @patch("spike_executor.cli.build_jira_payloads")
    def test_dry_run_no_jira_url(self, mock_build, mock_render, work_dir, monkeypatch):
        mock_build.return_value = [{"fields": {"issuetype": {"name": "Epic"}, "summary": "Test"}}]
        mock_render.return_value = Path("artifacts/SPIKE-Jira-Tickets-myproject.md")
        monkeypatch.delenv("JIRA_SERVER", raising=False)
        monkeypatch.delenv("JIRA_URL", raising=False)
        monkeypatch.delenv("JIRA_USER", raising=False)
        monkeypatch.delenv("JIRA_USERNAME", raising=False)
        monkeypatch.delenv("JIRA_TOKEN", raising=False)
        monkeypatch.delenv("JIRA_API_TOKEN", raising=False)
        result = runner.invoke(app, ["sync-jira", "myproject"], input="n\n")
        assert "dry-run" in result.output.lower()

    @patch("spike_executor.cli.transition_issue")
    @patch("spike_executor.cli.render_template")
    @patch("spike_executor.cli.build_jira_payloads")
    @patch("spike_executor.cli.create_jira_epics")
    def test_next_step_message(self, mock_create, mock_build, mock_render, mock_transition, work_dir, monkeypatch):
        mock_build.return_value = [{"fields": {"issuetype": {"name": "Epic"}, "summary": "Test"}}]
        mock_create.return_value = [{"key": "PROJ-1"}]
        mock_render.return_value = Path("artifacts/Jira-Links-myproject-spike.md")
        mock_transition.return_value = True
        monkeypatch.setenv("JIRA_SERVER", "https://jira.example.com")
        monkeypatch.setenv("JIRA_USER", "user")
        monkeypatch.setenv("JIRA_TOKEN", "token")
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
        monkeypatch.delenv("JIRA_SERVER", raising=False)
        monkeypatch.delenv("JIRA_URL", raising=False)
        monkeypatch.delenv("JIRA_USER", raising=False)
        monkeypatch.delenv("JIRA_USERNAME", raising=False)
        monkeypatch.delenv("JIRA_TOKEN", raising=False)
        monkeypatch.delenv("JIRA_API_TOKEN", raising=False)
        result = runner.invoke(app, ["update-jira-tickets", "myproject"], input="n\n")
        assert result.exit_code == 0
        assert "No Jira credentials provided" in result.output

    def test_no_links_file(self, work_dir, monkeypatch):
        (work_dir / "artifacts").mkdir()
        (work_dir / "artifacts" / "Research-Findings-myproject.yaml").write_text("project: myproject\n")
        monkeypatch.setenv("JIRA_SERVER", "https://jira.example.com")
        monkeypatch.setenv("JIRA_USER", "user")
        monkeypatch.setenv("JIRA_TOKEN", "token")
        result = runner.invoke(app, ["update-jira-tickets", "myproject"])
        assert result.exit_code == 0
        assert "Approve Research" in result.output

    @patch("spike_executor.cli.transition_issue")
    @patch("spike_executor.cli.add_labels")
    @patch("spike_executor.cli.add_comment")
    @patch("spike_executor.cli.parse_jira_links_with_summary")
    def test_updates_tickets_with_targeted_comments(self, mock_parse, mock_comment, mock_labels, mock_transition, work_dir, monkeypatch):
        (work_dir / "artifacts").mkdir()
        (work_dir / "artifacts" / "Research-Findings-myproject.yaml").write_text(
            "community_health:\n  health_assessment: Healthy\nlicense:\n  type: Apache-2.0\n  compatible: true\n"
        )
        (work_dir / "artifacts" / "Jira-Links-myproject-spike.md").write_text("placeholder")
        monkeypatch.setenv("JIRA_SERVER", "https://jira.example.com")
        monkeypatch.setenv("JIRA_USER", "user")
        monkeypatch.setenv("JIRA_TOKEN", "token")
        mock_parse.return_value = [
            {"key": "PROJ-1", "type": "Epic", "summary": "myproject Community Assessment"},
            {"key": "PROJ-2", "type": "Story", "summary": "Community health audit"},
            {"key": "PROJ-3", "type": "Story", "summary": "Architecture review"},
        ]
        mock_comment.return_value = {"id": "1"}
        mock_transition.return_value = True

        result = runner.invoke(app, ["update-jira-tickets", "myproject"])
        assert result.exit_code == 0
        assert "Commented: PROJ-2" in result.output
        assert "Commented: PROJ-3" in result.output
        assert "Skipped: PROJ-1" in result.output
        assert "Approve Research" in result.output
        assert mock_comment.call_count == 2
        assert mock_labels.call_count == 2

    @patch("spike_executor.cli.transition_issue")
    @patch("spike_executor.cli.add_labels")
    @patch("spike_executor.cli.add_comment")
    @patch("spike_executor.cli.parse_jira_links_with_summary")
    def test_comment_contains_targeted_section(self, mock_parse, mock_comment, mock_labels, mock_transition, work_dir, monkeypatch):
        (work_dir / "artifacts").mkdir()
        (work_dir / "artifacts" / "Research-Findings-myproject.yaml").write_text(
            "community_health:\n  health_assessment: Healthy\n  stars: 5000\n"
            "license:\n  type: Apache-2.0\n"
        )
        (work_dir / "artifacts" / "Jira-Links-myproject-spike.md").write_text("placeholder")
        monkeypatch.setenv("JIRA_SERVER", "https://jira.example.com")
        monkeypatch.setenv("JIRA_USER", "user")
        monkeypatch.setenv("JIRA_TOKEN", "token")
        mock_parse.return_value = [
            {"key": "PROJ-2", "type": "Story", "summary": "Community health audit"},
        ]
        mock_comment.return_value = {"id": "1"}
        mock_transition.return_value = True

        runner.invoke(app, ["update-jira-tickets", "myproject"])
        comment_md = mock_comment.call_args[0][1]
        assert "Community Health" in comment_md
        assert "License" not in comment_md

    @patch("spike_executor.cli.add_comment")
    @patch("spike_executor.cli.parse_jira_links_with_summary")
    def test_dry_run_no_update(self, mock_parse, mock_comment, work_dir, monkeypatch):
        (work_dir / "artifacts").mkdir()
        (work_dir / "artifacts" / "Research-Findings-myproject.yaml").write_text("project: myproject\n")
        (work_dir / "artifacts" / "Jira-Links-myproject-spike.md").write_text("placeholder")
        monkeypatch.setenv("JIRA_SERVER", "https://jira.example.com")
        monkeypatch.setenv("JIRA_USER", "user")
        monkeypatch.setenv("JIRA_TOKEN", "token")
        mock_parse.return_value = []

        result = runner.invoke(app, ["update-jira-tickets", "myproject"])
        assert result.exit_code == 0
        assert "No real Jira ticket keys" in result.output
        mock_comment.assert_not_called()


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


class TestStorySectionMapping:
    """Test the _match_sections_for_summary helper."""

    def test_community_health_audit(self):
        from spike_executor.cli import _match_sections_for_summary
        assert _match_sections_for_summary("Community health audit") == ["community_health"]

    def test_architecture_review(self):
        from spike_executor.cli import _match_sections_for_summary
        assert _match_sections_for_summary("Architecture review") == ["architecture", "performance"]

    def test_license_compliance_check(self):
        from spike_executor.cli import _match_sections_for_summary
        assert _match_sections_for_summary("License compliance check") == ["license"]

    def test_ubi_feasibility(self):
        from spike_executor.cli import _match_sections_for_summary
        assert _match_sections_for_summary("UBI feasibility analysis") == ["ubi_analysis"]

    def test_operator_integration(self):
        from spike_executor.cli import _match_sections_for_summary
        assert _match_sections_for_summary("Operator integration design") == ["operator_analysis"]

    def test_security_hardening(self):
        from spike_executor.cli import _match_sections_for_summary
        assert _match_sections_for_summary("Security hardening review") == ["security_analysis"]

    def test_hardware_mlops(self):
        from spike_executor.cli import _match_sections_for_summary
        assert _match_sections_for_summary("Hardware & MLOps synergy") == ["hardware_analysis"]

    def test_case_insensitive(self):
        from spike_executor.cli import _match_sections_for_summary
        assert _match_sections_for_summary("COMMUNITY HEALTH audit") == ["community_health"]

    def test_model_ecosystem(self):
        from spike_executor.cli import _match_sections_for_summary
        assert _match_sections_for_summary("Model ecosystem analysis") == ["model_ecosystem"]

    def test_unrecognized_returns_empty(self):
        from spike_executor.cli import _match_sections_for_summary
        assert _match_sections_for_summary("myproject Community Assessment") == []

    def test_epic_returns_empty(self):
        from spike_executor.cli import _match_sections_for_summary
        assert _match_sections_for_summary("myproject RHOAI Integration") == []


class TestJiraEnvDiscovery:
    def test_env_vars_take_priority(self, monkeypatch, tmp_path, work_dir):
        (work_dir / ".env").write_text("JIRA_SERVER=https://dotenv.example.com\nJIRA_USER=dotenv\nJIRA_TOKEN=dotenv_token\n")
        monkeypatch.setenv("JIRA_SERVER", "https://env.example.com")
        monkeypatch.setenv("JIRA_USER", "envuser")
        monkeypatch.setenv("JIRA_TOKEN", "envtoken")
        url, user, token = _jira_env()
        assert url == "https://env.example.com"
        assert user == "envuser"
        assert token == "envtoken"

    def test_dotenv_fallback(self, monkeypatch, work_dir):
        monkeypatch.delenv("JIRA_SERVER", raising=False)
        monkeypatch.delenv("JIRA_URL", raising=False)
        monkeypatch.delenv("JIRA_USER", raising=False)
        monkeypatch.delenv("JIRA_USERNAME", raising=False)
        monkeypatch.delenv("JIRA_TOKEN", raising=False)
        monkeypatch.delenv("JIRA_API_TOKEN", raising=False)
        (work_dir / ".env").write_text("JIRA_SERVER=https://dotenv.example.com\nJIRA_USER=dotuser\nJIRA_TOKEN=dottoken\n")
        url, user, token = _jira_env()
        assert url == "https://dotenv.example.com"
        assert user == "dotuser"
        assert token == "dottoken"

    def test_empty_returns_empty(self, monkeypatch, work_dir):
        monkeypatch.delenv("JIRA_SERVER", raising=False)
        monkeypatch.delenv("JIRA_URL", raising=False)
        monkeypatch.delenv("JIRA_USER", raising=False)
        monkeypatch.delenv("JIRA_USERNAME", raising=False)
        monkeypatch.delenv("JIRA_TOKEN", raising=False)
        monkeypatch.delenv("JIRA_API_TOKEN", raising=False)
        url, user, token = _jira_env()
        assert url == ""
        assert user == ""
        assert token == ""


class TestLoadDotenvFile:
    def test_parses_env_file(self, work_dir):
        (work_dir / ".env").write_text(
            '# comment\nJIRA_SERVER=https://test.com\nJIRA_USER="myuser"\nJIRA_TOKEN=mytoken\n'
        )
        url, user, token = _load_dotenv_file()
        assert url == "https://test.com"
        assert user == "myuser"
        assert token == "mytoken"

    def test_no_env_file(self, work_dir):
        url, user, token = _load_dotenv_file()
        assert url == ""
        assert user == ""
        assert token == ""

    def test_legacy_names(self, work_dir):
        (work_dir / ".env").write_text("JIRA_URL=https://legacy.com\nJIRA_USERNAME=leguser\nJIRA_API_TOKEN=legtoken\n")
        url, user, token = _load_dotenv_file()
        assert url == "https://legacy.com"
        assert user == "leguser"
        assert token == "legtoken"


class TestSyncJiraTransitions:
    @patch("spike_executor.cli.transition_issue")
    @patch("spike_executor.cli.render_template")
    @patch("spike_executor.cli.build_jira_payloads")
    @patch("spike_executor.cli.create_jira_epics")
    def test_transitions_to_in_progress(self, mock_create, mock_build, mock_render, mock_transition, work_dir, monkeypatch):
        mock_build.return_value = [{"fields": {"issuetype": {"name": "Epic"}, "summary": "Test"}}]
        mock_create.return_value = [{"key": "PROJ-1"}]
        mock_render.return_value = Path("artifacts/SPIKE-Jira-Tickets-myproject.md")
        mock_transition.return_value = True
        monkeypatch.setenv("JIRA_SERVER", "https://jira.example.com")
        monkeypatch.setenv("JIRA_USER", "user")
        monkeypatch.setenv("JIRA_TOKEN", "token")
        result = runner.invoke(app, ["sync-jira", "myproject"])
        assert result.exit_code == 0
        assert "In Progress" in result.output
        mock_transition.assert_called_once_with("PROJ-1", "In Progress", "https://jira.example.com", "user", "token")

    @patch("spike_executor.cli.transition_issue")
    @patch("spike_executor.cli.render_template")
    @patch("spike_executor.cli.build_jira_payloads")
    @patch("spike_executor.cli.create_jira_epics")
    def test_passes_username_to_build_payloads(self, mock_create, mock_build, mock_render, mock_transition, work_dir, monkeypatch):
        mock_build.return_value = [{"fields": {"issuetype": {"name": "Epic"}, "summary": "Test"}}]
        mock_create.return_value = [{"key": "PROJ-1"}]
        mock_render.return_value = Path("artifacts/SPIKE-Jira-Tickets-myproject.md")
        mock_transition.return_value = True
        monkeypatch.setenv("JIRA_SERVER", "https://jira.example.com")
        monkeypatch.setenv("JIRA_USER", "testuser@example.com")
        monkeypatch.setenv("JIRA_TOKEN", "token")
        runner.invoke(app, ["sync-jira", "myproject"])
        _, kwargs = mock_build.call_args
        assert kwargs["username"] == "testuser@example.com"


class TestUpdateJiraTransitions:
    @patch("spike_executor.cli.transition_issue")
    @patch("spike_executor.cli.add_labels")
    @patch("spike_executor.cli.add_comment")
    @patch("spike_executor.cli.parse_jira_links_with_summary")
    def test_transitions_to_review(self, mock_parse, mock_comment, mock_labels, mock_transition, work_dir, monkeypatch):
        (work_dir / "artifacts").mkdir()
        (work_dir / "artifacts" / "Research-Findings-myproject.yaml").write_text(
            "community_health:\n  health_assessment: Healthy\n"
        )
        (work_dir / "artifacts" / "Jira-Links-myproject-spike.md").write_text("placeholder")
        monkeypatch.setenv("JIRA_SERVER", "https://jira.example.com")
        monkeypatch.setenv("JIRA_USER", "user")
        monkeypatch.setenv("JIRA_TOKEN", "token")
        mock_parse.return_value = [
            {"key": "PROJ-2", "type": "Story", "summary": "Community health audit"},
        ]
        mock_comment.return_value = {"id": "1"}
        mock_transition.return_value = True

        result = runner.invoke(app, ["update-jira-tickets", "myproject"])
        assert result.exit_code == 0
        assert "Review" in result.output
        mock_transition.assert_called_with("PROJ-2", "Review", "https://jira.example.com", "user", "token")


class TestValidateResearch:
    def test_missing_findings(self, work_dir):
        result = runner.invoke(app, ["validate-research", "myproject"])
        assert result.exit_code == 1

    def test_tbd_audit_warns(self, work_dir):
        (work_dir / "artifacts").mkdir()
        findings = {
            "project": "myproject",
            "community_health": {"stars": "TBD", "forks": "TBD", "watchers": "TBD"},
            "license": {"type": "TBD", "spdx_identifier": "TBD"},
        }
        with open(work_dir / "artifacts" / "Research-Findings-myproject.yaml", "w") as f:
            yaml.dump(findings, f)

        result = runner.invoke(app, ["validate-research", "myproject"])
        assert result.exit_code == 0
        assert "Issues found" in result.output
        report = (work_dir / "artifacts" / "Research-Validation-myproject.md").read_text()
        assert "TBD" in report
        assert "WARN" in report

    @patch("spike_executor.cli.requests.head")
    def test_valid_findings_pass(self, mock_head, work_dir):
        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_head.return_value = mock_resp

        (work_dir / "artifacts").mkdir()
        findings = {
            "project": "myproject",
            "community_health": {"stars": 1000, "forks": 200, "health_detail": {
                "finding": "Healthy project",
                "evidence": ["https://github.com/example/repo"],
                "guidance": "Continue",
                "confidence": "high",
            }},
            "license": {"type": "Apache-2.0", "spdx_identifier": "Apache-2.0"},
        }
        with open(work_dir / "artifacts" / "Research-Findings-myproject.yaml", "w") as f:
            yaml.dump(findings, f)

        result = runner.invoke(app, ["validate-research", "myproject"])
        assert result.exit_code == 0
        assert "Validation report" in result.output

    def test_writes_validation_report(self, work_dir):
        (work_dir / "artifacts").mkdir()
        findings = {
            "project": "myproject",
            "license": {"type": "MIT", "spdx_identifier": "MIT"},
        }
        with open(work_dir / "artifacts" / "Research-Findings-myproject.yaml", "w") as f:
            yaml.dump(findings, f)

        runner.invoke(app, ["validate-research", "myproject"])
        report = work_dir / "artifacts" / "Research-Validation-myproject.md"
        assert report.exists()
        assert "Research Validation Report" in report.read_text()


class TestFormatModelEcosystem:
    def test_empty_data_returns_header(self):
        from spike_executor.cli import _format_model_ecosystem
        lines = _format_model_ecosystem({})
        assert lines[0] == "## Model Ecosystem"

    def test_populated_formats_and_serving(self):
        from spike_executor.cli import _format_model_ecosystem
        data = {
            "supported_formats": [
                {"format": "ONNX", "native_support": True, "notes": "Built-in"},
                {"format": "SafeTensors", "native_support": False, "notes": "Via HF"},
            ],
            "model_categories": [{"category": "TBD", "supported": False, "notes": "TBD"}],
            "compatible_models": [{"name": "TBD", "format": "TBD", "verified": False, "notes": "TBD"}],
            "model_registries": [{"registry": "TBD", "integration_type": "TBD", "notes": "TBD"}],
            "model_loading": {"mechanism": "S3", "supports_s3": True, "supports_pvc": True,
                              "supports_http": False, "startup_download": True, "preload_capable": False, "notes": "TBD"},
            "quantization": {"supported": True, "methods": [
                {"method": "GPTQ", "supported": True, "notes": "4-bit"},
            ]},
            "rhoai_serving": {
                "kserve_model_format": "custom-rt", "serving_runtime_type": "Custom",
                "multi_model_serving": False, "model_mesh_compatible": True, "notes": "TBD",
            },
            "model_ecosystem_detail": {"finding": "TBD", "evidence": [], "guidance": "TBD", "confidence": "low"},
        }
        lines = _format_model_ecosystem(data)
        text = "\n".join(lines)
        assert "ONNX" in text
        assert "SafeTensors" in text
        assert "GPTQ" in text
        assert "custom-rt" in text
        assert "ModelMesh Compatible" in text

    def test_tbd_sections_skipped(self):
        from spike_executor.cli import _format_model_ecosystem
        data = {
            "supported_formats": [{"format": "TBD", "native_support": False, "notes": "TBD"}],
            "model_categories": [{"category": "TBD", "supported": False, "notes": "TBD"}],
            "compatible_models": [{"name": "TBD", "format": "TBD", "verified": False, "notes": "TBD"}],
            "model_registries": [{"registry": "TBD", "integration_type": "TBD", "notes": "TBD"}],
            "model_loading": {"mechanism": "TBD"},
            "quantization": {"supported": False},
            "rhoai_serving": {"kserve_model_format": "TBD"},
            "model_ecosystem_detail": {"finding": "TBD", "evidence": [], "guidance": "TBD", "confidence": "low"},
        }
        lines = _format_model_ecosystem(data)
        text = "\n".join(lines)
        assert "### Supported Model Formats" not in text
        assert "### Model Loading" not in text
        assert "### RHOAI Serving" not in text


class TestExtractUbiDockerfile:
    def test_missing_findings(self, work_dir):
        result = runner.invoke(app, ["extract-ubi-dockerfile", "myproject"])
        assert result.exit_code == 1

    def test_extracts_dockerfile(self, work_dir):
        (work_dir / "artifacts").mkdir()
        findings = {
            "ubi_analysis": {
                "sample_dockerfile": "FROM registry.access.redhat.com/ubi9/ubi-minimal\nRUN microdnf install python3\nUSER 1001\n"
            }
        }
        with open(work_dir / "artifacts" / "Research-Findings-myproject.yaml", "w") as f:
            yaml.dump(findings, f)

        result = runner.invoke(app, ["extract-ubi-dockerfile", "myproject"])
        assert result.exit_code == 0
        assert "UBI Dockerfile extracted" in result.output
        df = work_dir / "artifacts" / "Dockerfile.ubi-myproject"
        assert df.exists()
        assert "ubi9/ubi-minimal" in df.read_text()

    def test_skips_when_tbd(self, work_dir):
        (work_dir / "artifacts").mkdir()
        findings = {
            "ubi_analysis": {
                "sample_dockerfile": "# TBD — will be generated during research"
            }
        }
        with open(work_dir / "artifacts" / "Research-Findings-myproject.yaml", "w") as f:
            yaml.dump(findings, f)

        result = runner.invoke(app, ["extract-ubi-dockerfile", "myproject"])
        assert result.exit_code == 0
        assert "No sample Dockerfile" in result.output
        df = work_dir / "artifacts" / "Dockerfile.ubi-myproject"
        assert not df.exists()
