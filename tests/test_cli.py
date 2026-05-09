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
        assert "Epic summary: PROJ-1" in result.output
        assert "Approve Research" in result.output
        assert mock_comment.call_count == 3
        assert mock_labels.call_count == 3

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


class TestBuildEpicSummary:
    def test_summary_contains_key_findings(self):
        from spike_executor.cli import _build_epic_summary
        findings = {
            "community_health": {
                "stars": 10300, "contributors": 130,
                "health_assessment": "Healthy",
            },
            "license": {"type": "Apache-2.0", "compatible_with_redhat": True},
            "architecture": {"kubernetes_native": False, "deployment_model": "Library"},
            "security_analysis": {
                "rootless_feasible": True, "fips_compatible": False,
                "code_security_scan": {
                    "dangerous_patterns": [
                        {"pattern": "pickle.load", "severity": "critical", "locations": ["a.py", "b.py"]},
                    ],
                },
            },
            "ubi_analysis": {"dockerfile_complexity": "Moderate"},
        }
        summary = _build_epic_summary("TestProject", findings)
        assert "Healthy" in summary
        assert "10300" in summary
        assert "Apache-2.0" in summary
        assert "Compatible" in summary
        assert "pickle.load" in summary
        assert "Pre-Score Estimate" in summary

    def test_summary_includes_risk_flags(self):
        from spike_executor.cli import _build_epic_summary
        findings = {
            "community_health": {
                "stars": 500, "contributors": 10, "health_assessment": "At-Risk",
                "test_infrastructure": {
                    "derived_coverage": {
                        "untested_modules": [
                            {"module": "core", "why_risky": "Main logic"},
                            {"module": "api", "why_risky": "API layer"},
                        ],
                    },
                },
            },
            "architecture": {
                "api_surface": {
                    "health_endpoints": {"readiness_probe": False, "metrics_endpoint": False},
                },
            },
            "security_analysis": {
                "code_security_scan": {"dangerous_patterns": []},
            },
        }
        summary = _build_epic_summary("TestProject", findings)
        assert "Risk Flags" in summary
        assert "untested module" in summary
        assert "health" in summary.lower() or "endpoints" in summary.lower()

    def test_summary_with_empty_findings(self):
        from spike_executor.cli import _build_epic_summary
        summary = _build_epic_summary("TestProject", {})
        assert "SPIKE Research Summary" in summary
        assert "Pre-Score Estimate" in summary

    @patch("spike_executor.cli.transition_issue")
    @patch("spike_executor.cli.add_labels")
    @patch("spike_executor.cli.add_comment")
    @patch("spike_executor.cli.parse_jira_links_with_summary")
    def test_epic_gets_summary_comment(self, mock_parse, mock_comment, mock_labels, mock_transition, work_dir, monkeypatch):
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
            {"key": "PROJ-1", "type": "Epic", "summary": "myproject RHOAI Integration"},
        ]
        mock_comment.return_value = {"id": "1"}
        mock_transition.return_value = True

        result = runner.invoke(app, ["update-jira-tickets", "myproject"])
        assert result.exit_code == 0
        assert "Epic summary: PROJ-1" in result.output
        comment_md = mock_comment.call_args[0][1]
        assert "SPIKE Research Summary" in comment_md
        assert "Pre-Score Estimate" in comment_md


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

    def test_derived_coverage_consistency_warns(self, work_dir):
        (work_dir / "artifacts").mkdir()
        findings = {
            "project": "myproject",
            "community_health": {
                "test_infrastructure": {
                    "test_coverage_percentage": 0,
                    "derived_coverage": {
                        "total_test_files": 42,
                        "total_source_files": 78,
                    },
                },
            },
            "license": {"type": "MIT", "spdx_identifier": "MIT"},
        }
        with open(work_dir / "artifacts" / "Research-Findings-myproject.yaml", "w") as f:
            yaml.dump(findings, f)
        result = runner.invoke(app, ["validate-research", "myproject"])
        report = (work_dir / "artifacts" / "Research-Validation-myproject.md").read_text()
        assert "Derived Coverage Consistency" in report
        assert "42 test files" in report
        assert "WARN" in report

    def test_airgap_contradiction_warns(self, work_dir):
        (work_dir / "artifacts").mkdir()
        findings = {
            "project": "myproject",
            "security_analysis": {
                "airgap_ready": True,
                "code_security_scan": {
                    "hardcoded_urls": [
                        {"url": "https://pypi.org/simple", "file_path": "setup.py",
                         "purpose": "Package registry", "overridable": False},
                    ],
                },
            },
            "license": {"type": "MIT", "spdx_identifier": "MIT"},
        }
        with open(work_dir / "artifacts" / "Research-Findings-myproject.yaml", "w") as f:
            yaml.dump(findings, f)
        result = runner.invoke(app, ["validate-research", "myproject"])
        report = (work_dir / "artifacts" / "Research-Validation-myproject.md").read_text()
        assert "Air-Gap Validation" in report
        assert "non-overridable" in report
        assert "pypi.org" in report

    def test_fips_crypto_contradiction_warns(self, work_dir):
        (work_dir / "artifacts").mkdir()
        findings = {
            "project": "myproject",
            "security_analysis": {
                "fips_compatible": True,
                "code_security_scan": {
                    "crypto_assessment": {
                        "deprecated_algorithms": ["MD5", "SHA1"],
                    },
                },
            },
            "license": {"type": "MIT", "spdx_identifier": "MIT"},
        }
        with open(work_dir / "artifacts" / "Research-Findings-myproject.yaml", "w") as f:
            yaml.dump(findings, f)
        result = runner.invoke(app, ["validate-research", "myproject"])
        report = (work_dir / "artifacts" / "Research-Validation-myproject.md").read_text()
        assert "FIPS Crypto Cross-Check" in report
        assert "deprecated crypto" in report.lower() or "MD5" in report

    def test_llm_section_completeness_warns(self, work_dir):
        (work_dir / "artifacts").mkdir()
        findings = {
            "project": "myproject",
            "community_health": {
                "test_infrastructure": {
                    "derived_coverage": {
                        "test_to_source_ratio": "TBD",
                        "total_test_files": 0,
                        "total_source_files": 0,
                        "estimated_coverage": "TBD",
                    },
                },
                "code_quality": {
                    "language_breakdown": "TBD",
                    "type_safety": "TBD",
                    "code_style": "TBD",
                },
                "dependency_health": {
                    "total_direct_dependencies": 0,
                    "pinning_strategy": "TBD",
                    "lock_file_present": False,
                },
            },
            "architecture": {
                "api_surface": {
                    "public_api_type": "TBD",
                    "api_stability": "TBD",
                },
            },
            "security_analysis": {
                "code_security_scan": {
                    "dangerous_patterns": "TBD",
                    "hardcoded_urls": "TBD",
                },
            },
            "license": {"type": "MIT", "spdx_identifier": "MIT"},
        }
        with open(work_dir / "artifacts" / "Research-Findings-myproject.yaml", "w") as f:
            yaml.dump(findings, f)
        result = runner.invoke(app, ["validate-research", "myproject"])
        report = (work_dir / "artifacts" / "Research-Validation-myproject.md").read_text()
        assert "LLM-Derived Section Completeness" in report
        assert "WARN" in report

    def test_kb_requirements_warns_rootless_false(self, work_dir):
        (work_dir / "artifacts").mkdir()
        findings = {
            "project": "myproject",
            "security_analysis": {
                "rootless_feasible": False,
                "fips_compatible": False,
                "airgap_ready": False,
            },
            "architecture": {
                "api_surface": {
                    "health_endpoints": {
                        "readiness_probe": False,
                        "metrics_endpoint": False,
                    },
                },
            },
            "ubi_analysis": {
                "dockerfile_complexity": "Complex",
            },
            "license": {"type": "MIT", "spdx_identifier": "MIT"},
        }
        with open(work_dir / "artifacts" / "Research-Findings-myproject.yaml", "w") as f:
            yaml.dump(findings, f)
        result = runner.invoke(app, ["validate-research", "myproject"])
        report = (work_dir / "artifacts" / "Research-Validation-myproject.md").read_text()
        assert "KB Requirements Pre-Check" in report
        assert "sec_rootless" in report
        assert "sec_fips_crypto" in report
        assert "hw_prometheus" in report
        assert "ubi_dockerfile" in report

    def test_validation_all_pass_when_clean(self, work_dir):
        (work_dir / "artifacts").mkdir()
        findings = {
            "project": "myproject",
            "community_health": {
                "stars": 5000, "forks": 200,
                "test_infrastructure": {
                    "test_coverage_percentage": 80,
                    "derived_coverage": {"total_test_files": 42},
                },
                "code_quality": {"language_breakdown": [{"language": "Python", "percentage": 95}]},
                "dependency_health": {"total_direct_dependencies": 10, "pinning_strategy": "exact"},
            },
            "architecture": {
                "api_surface": {
                    "public_api_type": "REST",
                    "health_endpoints": {"readiness_probe": True, "metrics_endpoint": True},
                },
            },
            "security_analysis": {
                "rootless_feasible": True,
                "fips_compatible": True,
                "airgap_ready": True,
                "code_security_scan": {
                    "dangerous_patterns": [{"pattern": "TBD"}],
                    "hardcoded_urls": [],
                    "crypto_assessment": {"deprecated_algorithms": []},
                },
            },
            "ubi_analysis": {"dockerfile_complexity": "Simple"},
            "license": {"type": "Apache-2.0", "spdx_identifier": "Apache-2.0"},
        }
        with open(work_dir / "artifacts" / "Research-Findings-myproject.yaml", "w") as f:
            yaml.dump(findings, f)
        result = runner.invoke(app, ["validate-research", "myproject"])
        report = (work_dir / "artifacts" / "Research-Validation-myproject.md").read_text()
        assert "Derived Coverage Consistency" in report
        assert "Air-Gap Validation" in report
        assert "FIPS Crypto Cross-Check" in report
        assert "LLM-Derived Section Completeness" in report
        assert "KB Requirements Pre-Check" in report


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
                "multi_model_serving": False, "notes": "TBD",
            },
            "model_ecosystem_detail": {"finding": "TBD", "evidence": [], "guidance": "TBD", "confidence": "low"},
        }
        lines = _format_model_ecosystem(data)
        text = "\n".join(lines)
        assert "ONNX" in text
        assert "SafeTensors" in text
        assert "GPTQ" in text
        assert "custom-rt" in text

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


class TestFormatCommunityHealthEnhanced:
    def test_closed_issues_rendered(self):
        from spike_executor.cli import _format_community_health
        lines = _format_community_health({"closed_issues": 2800})
        text = "\n".join(lines)
        assert "Closed Issues" in text
        assert "2800" in text

    def test_maintainers_table_rendered(self):
        from spike_executor.cli import _format_community_health
        data = {
            "maintainers": [
                {"name": "Alice", "github_handle": "@alice", "organization": "ACME", "role": "Lead"},
                {"name": "Bob", "github_handle": "@bob", "organization": "ACME", "role": "Maintainer"},
            ],
        }
        lines = _format_community_health(data)
        text = "\n".join(lines)
        assert "### Maintainers" in text
        assert "Alice" in text
        assert "Bob" in text
        assert "ACME" in text

    def test_maintainers_skipped_when_tbd(self):
        from spike_executor.cli import _format_community_health
        data = {"maintainers": [{"name": "TBD", "github_handle": "TBD", "organization": "TBD", "role": "TBD"}]}
        lines = _format_community_health(data)
        text = "\n".join(lines)
        assert "### Maintainers" not in text

    def test_major_organizations_rendered(self):
        from spike_executor.cli import _format_community_health
        data = {
            "major_organizations": [
                {"name": "AWS", "contribution_type": "Code / Funding", "evidence_url": "https://github.com/example"},
            ],
        }
        lines = _format_community_health(data)
        text = "\n".join(lines)
        assert "### Major Contributing Organizations" in text
        assert "AWS" in text

    def test_communication_channels_rendered(self):
        from spike_executor.cli import _format_community_health
        data = {
            "communication_channels": [
                {"platform": "Slack", "url": "https://slack.example.com", "activity_level": "Active"},
            ],
        }
        lines = _format_community_health(data)
        text = "\n".join(lines)
        assert "### Communication Channels" in text
        assert "Slack" in text

    def test_pr_practices_rendered(self):
        from spike_executor.cli import _format_community_health
        data = {
            "pr_review_practices": {
                "required_reviewers": 2,
                "merge_policy": "Squash",
                "avg_pr_review_time": "3 days",
                "pr_quality_assessment": "Rigorous",
                "ci_checks_on_pr": ["lint", "test"],
            },
        }
        lines = _format_community_health(data)
        text = "\n".join(lines)
        assert "### PR & Code Quality" in text
        assert "Rigorous" in text
        assert "Squash" in text
        assert "lint, test" in text

    def test_dependency_management_rendered(self):
        from spike_executor.cli import _format_community_health
        data = {
            "dependency_management": {"tool": "Dependabot", "auto_update_enabled": True, "pinned_versions": True},
        }
        lines = _format_community_health(data)
        text = "\n".join(lines)
        assert "### Dependency Management" in text
        assert "Dependabot" in text

    def test_documentation_rendered(self):
        from spike_executor.cli import _format_community_health
        data = {
            "documentation": {
                "readme_quality": "Comprehensive",
                "api_docs_present": True,
                "api_docs_url": "https://docs.example.com",
                "contributing_guide": True,
                "contributing_url": "https://contrib.example.com",
                "architecture_docs": False,
            },
        }
        lines = _format_community_health(data)
        text = "\n".join(lines)
        assert "### Documentation" in text
        assert "Comprehensive" in text
        assert "https://docs.example.com" in text

    def test_release_process_and_changelog_rendered(self):
        from spike_executor.cli import _format_community_health
        data = {
            "release_cadence": {
                "latest_version": "v2.0",
                "latest_release_date": "2025-01-01",
                "total_releases": 10,
                "avg_days_between_releases": 60,
                "release_cadence_assessment": "Regular",
                "previous_version": "v1.9",
                "previous_release_date": "2024-11-01",
                "release_process": "Tag-based",
                "changelog_quality": "Comprehensive",
            },
        }
        lines = _format_community_health(data)
        text = "\n".join(lines)
        assert "Previous Version" in text
        assert "v1.9" in text
        assert "Release Process" in text
        assert "Tag-based" in text
        assert "Changelog Quality" in text

    def test_test_infra_extras_rendered(self):
        from spike_executor.cli import _format_community_health
        data = {
            "test_infrastructure": {
                "ci_system": "GitHub Actions",
                "test_frameworks": ["pytest"],
                "test_coverage_percentage": 80,
                "test_types_present": ["unit"],
                "test_gaps_assessment": "Adequate",
                "ci_config_url": "https://github.com/example/.github",
                "test_execution_time": "10 minutes",
                "flaky_test_assessment": "Occasional",
            },
        }
        lines = _format_community_health(data)
        text = "\n".join(lines)
        assert "CI Config" in text
        assert "Test Execution Time" in text
        assert "Flaky Tests" in text


class TestFormatArchitectureEnhanced:
    def test_state_management_and_extension_points(self):
        from spike_executor.cli import _format_architecture
        data = {
            "state_management": "Stateful with PVC",
            "extension_points": "Plugin system",
            "notes": "Requires custom wrapper for serving",
        }
        lines = _format_architecture(data)
        text = "\n".join(lines)
        assert "State Management" in text
        assert "Stateful with PVC" in text
        assert "Extension Points" in text
        assert "Plugin system" in text
        assert "Requires custom wrapper" in text


class TestFormatSecurityEnhanced:
    def test_policy_url_and_disclosure(self):
        from spike_executor.cli import _format_security_analysis
        data = {
            "security_policy_url": "https://github.com/example/SECURITY.md",
            "vulnerability_disclosure": "Responsible",
            "notes": "Automated scanning via Dependabot",
        }
        lines = _format_security_analysis(data)
        text = "\n".join(lines)
        assert "Security Policy URL" in text
        assert "SECURITY.md" in text
        assert "Vulnerability Disclosure" in text
        assert "Responsible" in text
        assert "Automated scanning" in text


class TestFormatHardwareEnhanced:
    def test_notes_rendered(self):
        from spike_executor.cli import _format_hardware_analysis
        data = {"notes": "DCGM Exporter provides GPU metrics"}
        lines = _format_hardware_analysis(data)
        text = "\n".join(lines)
        assert "DCGM Exporter" in text


class TestFormatLicenseEnhanced:
    def test_export_control_risk(self):
        from spike_executor.cli import _format_license
        data = {"export_control_risk": False}
        lines = _format_license(data)
        text = "\n".join(lines)
        assert "Export Control Risk" in text
        assert "False" in text


class TestFormatUbiEnhanced:
    def test_current_base_images_rendered(self):
        from spike_executor.cli import _format_ubi_analysis
        data = {
            "current_base_images": ["ubuntu:20.04", "nvidia/cuda:12.0-runtime-ubuntu22.04"],
        }
        lines = _format_ubi_analysis(data)
        text = "\n".join(lines)
        assert "### Current Base Images" in text
        assert "ubuntu:20.04" in text
        assert "nvidia/cuda" in text

    def test_current_base_images_skipped_when_tbd(self):
        from spike_executor.cli import _format_ubi_analysis
        data = {"current_base_images": ["TBD"]}
        lines = _format_ubi_analysis(data)
        text = "\n".join(lines)
        assert "### Current Base Images" not in text


class TestFormatEcosystemIntelligence:
    def test_empty_data_returns_header(self):
        from spike_executor.cli import _format_ecosystem_intelligence
        lines = _format_ecosystem_intelligence({})
        assert lines[0] == "## Ecosystem Intelligence"

    def test_populated_forks_and_demand(self):
        from spike_executor.cli import _format_ecosystem_intelligence
        data = {
            "fork_analysis": [
                {"fork_owner": "corp-org", "org_affiliation": "Corp Inc",
                 "fork_purpose": "Production", "activity_level": "Active",
                 "notable_divergences": "Custom API", "fork_url": "https://github.com/corp-org/proj",
                 "last_commit_date": "2025-12-01"},
            ],
            "upstream_collaboration": [
                {"url": "https://github.com/kserve/kserve/issues/123", "title": "Add support for X",
                 "type": "Issue", "status": "Open", "repo": "kserve/kserve",
                 "relevance_to_rhoai": "High", "opportunity_type": "Collaborate"},
            ],
            "issue_demand_analysis": {
                "total_open_issues": 100, "total_closed_issues": 500,
                "feature_requests_count": 40, "bugs_count": 60,
                "feature_vs_bug_ratio": "40:60",
                "top_requested_features": [
                    {"title": "GPU autoscaling", "issue_url": "https://github.com/example/1",
                     "thumbs_up": 25, "relevance_to_rhoai": "High"},
                ],
                "bug_severity_breakdown": {"critical": 2, "high": 10, "medium": 30, "low": 18},
                "code_quality_assessment": "Good",
            },
            "low_hanging_fruits": [
                {"title": "Fix container docs", "issue_url": "https://github.com/example/42",
                 "labels": ["good first issue", "docs"], "relevance_to_rhoai": "Medium",
                 "estimated_effort": "Small"},
            ],
            "ecosystem_intelligence_detail": {
                "finding": "Active ecosystem with multiple enterprise forks",
                "evidence": ["https://github.com/example"],
                "guidance": "Collaborate on KServe integration",
                "confidence": "high",
            },
        }
        lines = _format_ecosystem_intelligence(data)
        text = "\n".join(lines)
        assert "### Notable Forks" in text
        assert "corp-org" in text
        assert "Corp Inc" in text
        assert "### Upstream Collaboration Signals" in text
        assert "kserve/kserve" in text
        assert "Collaborate" in text
        assert "### Issue Demand Analysis" in text
        assert "100" in text
        assert "GPU autoscaling" in text
        assert "### Low-Hanging Fruits" in text
        assert "Fix container docs" in text
        assert "### Analysis" in text
        assert "Active ecosystem" in text

    def test_tbd_sections_skipped(self):
        from spike_executor.cli import _format_ecosystem_intelligence
        data = {
            "fork_analysis": [{"fork_owner": "TBD"}],
            "upstream_collaboration": [{"url": "TBD"}],
            "issue_demand_analysis": {"total_open_issues": 0},
            "low_hanging_fruits": [{"title": "TBD"}],
            "ecosystem_intelligence_detail": {"finding": "TBD"},
        }
        lines = _format_ecosystem_intelligence(data)
        text = "\n".join(lines)
        assert "### Notable Forks" not in text
        assert "### Upstream Collaboration" not in text
        assert "### Issue Demand" not in text
        assert "### Low-Hanging Fruits" not in text
        assert "### Analysis" not in text


class TestMatchSectionsForSummaryEcosystem:
    def test_ecosystem_intelligence(self):
        from spike_executor.cli import _match_sections_for_summary
        assert _match_sections_for_summary("Ecosystem intelligence analysis") == ["ecosystem_intelligence"]

    def test_ecosystem_case_insensitive(self):
        from spike_executor.cli import _match_sections_for_summary
        assert _match_sections_for_summary("ECOSYSTEM intelligence") == ["ecosystem_intelligence"]


class TestFormatCommunityHealthDerived:
    """Tests for LLM-derived sub-sections: derived_coverage, code_quality, dependency_health."""

    def test_derived_coverage_populated(self):
        from spike_executor.cli import _format_community_health
        data = {
            "stars": 100, "forks": 50, "watchers": 10, "contributors": 20,
            "open_issues": 5, "closed_issues": 50, "median_issue_close_days": 3,
            "health_assessment": "Healthy",
            "test_infrastructure": {
                "ci_system": "GitHub Actions",
                "derived_coverage": {
                    "test_to_source_ratio": "42 test files / 78 source files (54%)",
                    "total_test_files": 42,
                    "total_source_files": 78,
                    "total_test_functions": 310,
                    "per_module_coverage": [
                        {"module": "core", "source_files": 30, "test_files": 25, "assessment": "Well-tested"},
                        {"module": "cli", "source_files": 10, "test_files": 2, "assessment": "Partially-tested"},
                    ],
                    "untested_modules": [
                        {"module": "utils", "why_risky": "Configuration parsing used by operator"},
                    ],
                    "test_quality_indicators": {
                        "mocking_strategy": "Mixed",
                        "fixture_patterns": "Shared fixtures",
                        "assertion_quality": "Strong assertions",
                        "edge_case_coverage": "Partial",
                    },
                    "estimated_coverage": "~60-70% for core, ~20% for CLI",
                },
            },
        }
        lines = _format_community_health(data)
        text = "\n".join(lines)
        assert "### LLM-Derived Coverage Analysis" in text
        assert "42 test files / 78 source files (54%)" in text
        assert "310" in text
        assert "#### Per-Module Coverage" in text
        assert "core" in text
        assert "Well-tested" in text
        assert "#### Untested Modules" in text
        assert "utils" in text
        assert "#### Test Quality Indicators" in text
        assert "Mixed" in text
        assert "Strong assertions" in text

    def test_derived_coverage_tbd_skipped(self):
        from spike_executor.cli import _format_community_health
        data = {
            "stars": 100, "forks": 50, "watchers": 10, "contributors": 20,
            "open_issues": 5, "closed_issues": 50, "median_issue_close_days": 3,
            "health_assessment": "Healthy",
            "test_infrastructure": {
                "ci_system": "GitHub Actions",
                "derived_coverage": {"test_to_source_ratio": "TBD"},
            },
        }
        lines = _format_community_health(data)
        text = "\n".join(lines)
        assert "### LLM-Derived Coverage Analysis" not in text

    def test_code_quality_populated(self):
        from spike_executor.cli import _format_community_health
        data = {
            "stars": 100, "forks": 50, "watchers": 10, "contributors": 20,
            "open_issues": 5, "closed_issues": 50, "median_issue_close_days": 3,
            "health_assessment": "Healthy",
            "code_quality": {
                "language_breakdown": [
                    {"language": "Python", "percentage": 85},
                    {"language": "Shell", "percentage": 15},
                ],
                "type_safety": {"type_hints_usage": "Partial", "type_checker": "mypy", "strict_mode": False},
                "code_style": {"linter": "ruff", "formatter": "black", "style_consistency": "Consistent"},
                "error_handling": {"strategy": "Exceptions", "graceful_degradation": True, "error_message_quality": "Descriptive"},
                "documentation_coverage": {"docstring_coverage": "~60%", "inline_comments": "Adequate", "api_documentation_generated": True},
                "complexity": {"overall_assessment": "Moderate", "deeply_nested_modules": ["parser.py"], "notes": "Some complex parsing logic"},
                "code_quality_detail": {"finding": "Good quality codebase", "evidence": ["https://example.com"], "guidance": "Maintain ruff", "confidence": "high"},
            },
        }
        lines = _format_community_health(data)
        text = "\n".join(lines)
        assert "### Code Quality (LLM-Derived)" in text
        assert "Python" in text
        assert "85%" in text
        assert "ruff" in text
        assert "black" in text
        assert "Exceptions" in text
        assert "~60%" in text
        assert "Moderate" in text
        assert "parser.py" in text
        assert "Good quality codebase" in text

    def test_code_quality_tbd_skipped(self):
        from spike_executor.cli import _format_community_health
        data = {
            "stars": 100, "forks": 50, "watchers": 10, "contributors": 20,
            "open_issues": 5, "closed_issues": 50, "median_issue_close_days": 3,
            "health_assessment": "Healthy",
            "code_quality": {
                "code_style": {"linter": "TBD"},
            },
        }
        lines = _format_community_health(data)
        text = "\n".join(lines)
        assert "### Code Quality" not in text

    def test_dependency_health_populated(self):
        from spike_executor.cli import _format_community_health
        data = {
            "stars": 100, "forks": 50, "watchers": 10, "contributors": 20,
            "open_issues": 5, "closed_issues": 50, "median_issue_close_days": 3,
            "health_assessment": "Healthy",
            "dependency_health": {
                "total_direct_dependencies": 45,
                "total_transitive_dependencies": 200,
                "dependency_tree_depth": 5,
                "pinning_strategy": "Range",
                "lock_file_present": True,
                "notable_heavy_deps": [
                    {"package": "torch", "size_impact": "~2GB", "alternatives": "torch-cpu"},
                ],
                "outdated_deps": [
                    {"package": "numpy", "current_version": "1.24.0", "latest_version": "1.26.0", "versions_behind": 4},
                ],
                "dependency_health_detail": {"finding": "Heavy PyTorch dep", "evidence": [], "guidance": "Use CPU variant", "confidence": "medium"},
            },
        }
        lines = _format_community_health(data)
        text = "\n".join(lines)
        assert "### Dependency Health (LLM-Derived)" in text
        assert "45" in text
        assert "200" in text
        assert "Range" in text
        assert "torch" in text
        assert "~2GB" in text
        assert "numpy" in text
        assert "1.24.0" in text
        assert "Heavy PyTorch dep" in text

    def test_dependency_health_zero_skipped(self):
        from spike_executor.cli import _format_community_health
        data = {
            "stars": 100, "forks": 50, "watchers": 10, "contributors": 20,
            "open_issues": 5, "closed_issues": 50, "median_issue_close_days": 3,
            "health_assessment": "Healthy",
            "dependency_health": {"total_direct_dependencies": 0},
        }
        lines = _format_community_health(data)
        text = "\n".join(lines)
        assert "### Dependency Health" not in text


class TestFormatSecurityCodeScan:
    """Tests for code_security_scan sub-section in security_analysis."""

    def test_code_scan_populated(self):
        from spike_executor.cli import _format_security_analysis
        data = {
            "rootless_feasible": True,
            "known_cves": [],
            "fips_compatible": True,
            "airgap_ready": False,
            "security_policy_present": True,
            "sbom_available": False,
            "signed_releases": False,
            "code_security_scan": {
                "dangerous_patterns": [
                    {
                        "pattern": "pickle.load",
                        "severity": "critical",
                        "locations": ["src/model_loader.py", "src/cache.py"],
                        "rhoai_impact": "Arbitrary code execution in model loading",
                        "remediation": "Use safetensors or torch.load with weights_only=True",
                    },
                ],
                "hardcoded_urls": [
                    {"url": "https://huggingface.co/models", "file_path": "src/download.py",
                     "purpose": "Model download", "overridable": True},
                ],
                "input_validation": {
                    "assessment": "Partial",
                    "unvalidated_entry_points": [
                        {"function": "load_model", "file_path": "src/api.py", "risk": "Path traversal"},
                    ],
                },
                "crypto_assessment": {
                    "tls_verification": "Sometimes skipped",
                    "deprecated_algorithms": ["MD5"],
                    "notes": "verify=False found in tests only",
                },
                "dependency_risk": {
                    "total_direct_deps": 30,
                    "total_transitive_deps": 150,
                    "known_vulnerable_deps": [
                        {"package": "pillow", "vulnerability": "CVE-2023-44271", "severity": "high"},
                    ],
                    "abandoned_deps": [
                        {"package": "deprecated-lib", "last_update": "2021-03-15"},
                    ],
                    "supply_chain_assessment": "Moderate",
                },
            },
        }
        lines = _format_security_analysis(data)
        text = "\n".join(lines)
        assert "### Code Security Scan (LLM-Derived)" in text
        assert "pickle.load" in text
        assert "critical" in text
        assert "src/model_loader.py" in text
        assert "#### Hardcoded URLs" in text
        assert "huggingface.co" in text
        assert "#### Input Validation" in text
        assert "Partial" in text
        assert "load_model" in text
        assert "#### Crypto Assessment" in text
        assert "Sometimes skipped" in text
        assert "MD5" in text
        assert "#### Dependency Risk" in text
        assert "30" in text
        assert "pillow" in text
        assert "#### Abandoned Dependencies" in text
        assert "deprecated-lib" in text

    def test_code_scan_tbd_skipped(self):
        from spike_executor.cli import _format_security_analysis
        data = {
            "rootless_feasible": True,
            "known_cves": [],
            "fips_compatible": True,
            "airgap_ready": False,
            "security_policy_present": True,
            "sbom_available": False,
            "signed_releases": False,
            "code_security_scan": {
                "dangerous_patterns": [{"pattern": "TBD"}],
            },
        }
        lines = _format_security_analysis(data)
        text = "\n".join(lines)
        assert "### Code Security Scan" not in text


class TestFormatArchitectureApiSurface:
    """Tests for api_surface sub-section in architecture."""

    def test_api_surface_populated(self):
        from spike_executor.cli import _format_architecture
        data = {
            "kubernetes_native": True,
            "deployment_model": "Deployment",
            "api_compatibility": "KServe V2",
            "container_architecture": "Single container",
            "state_management": "Stateless",
            "multi_tenancy": "Namespace-isolated",
            "extension_points": "Plugin system",
            "api_surface": {
                "public_api_type": "REST",
                "api_stability": "Stable",
                "breaking_change_frequency": "Rare",
                "versioning_strategy": "Semantic",
                "configuration_methods": [
                    {"method": "Environment variables", "documented": True},
                    {"method": "Config file", "documented": True},
                ],
                "health_endpoints": {
                    "readiness_probe": True,
                    "liveness_probe": True,
                    "startup_probe": False,
                    "metrics_endpoint": True,
                },
                "observability": {
                    "structured_logging": True,
                    "tracing_support": True,
                    "log_levels_configurable": True,
                },
                "api_surface_detail": {
                    "finding": "Well-designed API surface",
                    "evidence": ["https://example.com/api"],
                    "guidance": "Ready for KServe integration",
                    "confidence": "high",
                },
            },
        }
        lines = _format_architecture(data)
        text = "\n".join(lines)
        assert "### API & Integration Surface (LLM-Derived)" in text
        assert "REST" in text
        assert "Stable" in text
        assert "Semantic" in text
        assert "#### Configuration Methods" in text
        assert "Environment variables" in text
        assert "#### Health Endpoints" in text
        assert "#### Observability" in text
        assert "Well-designed API surface" in text

    def test_api_surface_tbd_skipped(self):
        from spike_executor.cli import _format_architecture
        data = {
            "kubernetes_native": True,
            "deployment_model": "Deployment",
            "api_compatibility": "KServe V2",
            "container_architecture": "Single container",
            "state_management": "Stateless",
            "multi_tenancy": "Namespace-isolated",
            "extension_points": "Plugin system",
            "api_surface": {"public_api_type": "TBD"},
        }
        lines = _format_architecture(data)
        text = "\n".join(lines)
        assert "### API & Integration Surface" not in text


class TestLoadRhoaiKb:
    def test_loads_default_kb(self):
        from spike_executor.cli import _load_rhoai_kb
        kb = _load_rhoai_kb()
        assert kb.get("metadata", {}).get("version") == "3.x"
        assert "scoring_criteria" in kb
        assert "platform" in kb
        assert "security" in kb
        assert "kserve_v2" in kb
        assert "reference_runtimes" in kb

    def test_kb_scoring_criteria_has_14_checks(self):
        from spike_executor.cli import _load_rhoai_kb
        kb = _load_rhoai_kb()
        criteria = kb["scoring_criteria"]
        assert len(criteria) == 14
        for check_id, levels in criteria.items():
            assert "full_pass" in levels, f"{check_id} missing full_pass"
            assert "partial" in levels, f"{check_id} missing partial"
            assert "minimal" in levels, f"{check_id} missing minimal"
            assert "fail" in levels, f"{check_id} missing fail"

    def test_kb_deprecated_includes_modelmesh(self):
        from spike_executor.cli import _load_rhoai_kb
        kb = _load_rhoai_kb()
        deprecated_names = [d["name"] for d in kb["platform"]["deprecated"]]
        assert "ModelMesh" in deprecated_names
        assert "TGIS" in deprecated_names

    def test_kb_no_modelmesh_in_reference_runtimes(self):
        from spike_executor.cli import _load_rhoai_kb
        kb = _load_rhoai_kb()
        assert "modelmesh" not in kb["reference_runtimes"]

    def test_missing_file_returns_empty(self, tmp_path):
        from spike_executor.cli import _load_rhoai_kb
        kb = _load_rhoai_kb(tmp_path / "nonexistent.yaml")
        assert kb == {}

    def test_kb_kserve_v2_required_endpoints(self):
        from spike_executor.cli import _load_rhoai_kb
        kb = _load_rhoai_kb()
        endpoints = kb["kserve_v2"]["required_endpoints"]
        paths = [ep["path"] for ep in endpoints]
        assert "/v2/health/ready" in paths
        assert "/v2/models/{model_name}/infer" in paths

    def test_kb_reference_urls(self):
        from spike_executor.cli import _load_rhoai_kb
        kb = _load_rhoai_kb()
        urls = kb["metadata"]["reference_urls"]
        assert any("redhat.com" in u for u in urls)
        assert any("docs.redhat.com" in u for u in urls)


class TestRhoaiContextTemplate:
    def test_template_renders_with_kb(self):
        from spike_executor.cli import _load_rhoai_kb
        from spike_executor.plan_generator import render_template
        kb = _load_rhoai_kb()
        assert kb, "KB must load for this test"
        import tempfile
        with tempfile.NamedTemporaryFile(suffix=".md", delete=False) as f:
            out_path = f.name
        context = {"project": "test-project", "community_url": "https://github.com/test/project", "rhoai_kb": kb}
        render_template("research_prompt.md.j2", out_path, context)
        content = Path(out_path).read_text()
        assert "RHOAI Integration Context" in content
        assert "restricted-v2" in content
        assert "scoring_criteria" not in content or "Scoring Criteria" in content
        assert "/v2/health/ready" in content
        assert "vllm" in content.lower() or "vLLM" in content
        assert "ModelMesh" in content
        assert "Removed" in content
        Path(out_path).unlink()

    def test_template_includes_scoring_criteria(self):
        from spike_executor.cli import _load_rhoai_kb
        from spike_executor.plan_generator import render_template
        kb = _load_rhoai_kb()
        import tempfile
        with tempfile.NamedTemporaryFile(suffix=".md", delete=False) as f:
            out_path = f.name
        context = {"project": "test-project", "community_url": "https://github.com/test/project", "rhoai_kb": kb}
        render_template("research_prompt.md.j2", out_path, context)
        content = Path(out_path).read_text()
        assert "ubi_base_image" in content
        assert "sec_rootless" in content
        assert "hw_prometheus" in content
        assert "Full Pass (3)" in content
        Path(out_path).unlink()

    def test_template_includes_deprecated_components(self):
        from spike_executor.cli import _load_rhoai_kb
        from spike_executor.plan_generator import render_template
        kb = _load_rhoai_kb()
        import tempfile
        with tempfile.NamedTemporaryFile(suffix=".md", delete=False) as f:
            out_path = f.name
        context = {"project": "test-project", "community_url": "https://github.com/test/project", "rhoai_kb": kb}
        render_template("research_prompt.md.j2", out_path, context)
        content = Path(out_path).read_text()
        assert "REMOVED" in content or "Removed" in content
        assert "TGIS" in content
        assert "caikit" in content.lower()
        Path(out_path).unlink()


class TestModelMeshRemoved:
    def test_model_mesh_not_in_formatter(self):
        from spike_executor.cli import _format_model_ecosystem
        data = {
            "supported_formats": [{"format": "ONNX", "native_support": True, "notes": "Built-in"}],
            "rhoai_serving": {
                "kserve_model_format": "custom-rt", "serving_runtime_type": "Custom",
                "multi_model_serving": False, "notes": "TBD",
            },
            "model_ecosystem_detail": {"finding": "TBD", "evidence": [], "guidance": "TBD", "confidence": "low"},
        }
        lines = _format_model_ecosystem(data)
        text = "\n".join(lines)
        assert "ModelMesh" not in text

    @patch("spike_executor.cli.render_template")
    def test_research_defaults_no_model_mesh(self, mock_render, work_dir):
        mock_render.return_value = Path("artifacts/Research-Findings-myproject.yaml")
        runner.invoke(app, ["research", "myproject"])
        for call in mock_render.call_args_list:
            ctx = call[0][2] if len(call[0]) > 2 else call.kwargs.get("context", {})
            me = ctx.get("model_ecosystem", {})
            serving = me.get("rhoai_serving", {})
            if serving:
                assert "model_mesh_compatible" not in serving


class TestAuditConfidence:
    def test_missing_findings(self, work_dir):
        result = runner.invoke(app, ["audit-confidence", "myproject"])
        assert result.exit_code == 1

    def test_high_confidence_no_evidence_flagged(self, work_dir):
        (work_dir / "artifacts").mkdir()
        findings = {
            "project": "myproject",
            "community_health": {
                "health_detail": {
                    "finding": "Project is healthy", "evidence": [],
                    "guidance": "Continue", "confidence": "high",
                },
            },
        }
        with open(work_dir / "artifacts" / "Research-Findings-myproject.yaml", "w") as f:
            yaml.dump(findings, f)
        result = runner.invoke(app, ["audit-confidence", "myproject"])
        assert result.exit_code == 0
        report = (work_dir / "artifacts" / "Confidence-Audit-myproject.md").read_text()
        assert "ADJUST" in report
        assert "high confidence but no evidence" in report

    def test_contradictory_rootless_flagged(self, work_dir):
        (work_dir / "artifacts").mkdir()
        findings = {
            "project": "myproject",
            "security_analysis": {
                "rootless_feasible": True,
                "rootless_detail": {
                    "finding": "Requires root for GPU initialization",
                    "evidence": ["https://github.com/example"],
                    "guidance": "Fix", "confidence": "medium",
                },
            },
        }
        with open(work_dir / "artifacts" / "Research-Findings-myproject.yaml", "w") as f:
            yaml.dump(findings, f)
        result = runner.invoke(app, ["audit-confidence", "myproject"])
        report = (work_dir / "artifacts" / "Confidence-Audit-myproject.md").read_text()
        assert "Contradictory" in report
        assert "rootless_feasible is true" in report

    def test_generic_short_finding_flagged(self, work_dir):
        (work_dir / "artifacts").mkdir()
        findings = {
            "project": "myproject",
            "license": {
                "license_detail": {
                    "finding": "OK", "evidence": [], "guidance": "None", "confidence": "low",
                },
            },
        }
        with open(work_dir / "artifacts" / "Research-Findings-myproject.yaml", "w") as f:
            yaml.dump(findings, f)
        result = runner.invoke(app, ["audit-confidence", "myproject"])
        report = (work_dir / "artifacts" / "Confidence-Audit-myproject.md").read_text()
        assert "Generic Findings" in report
        assert "very short" in report

    def test_single_domain_evidence_noted(self, work_dir):
        (work_dir / "artifacts").mkdir()
        findings = {
            "project": "myproject",
            "community_health": {
                "health_detail": {
                    "finding": "Project is healthy and well-maintained",
                    "evidence": [
                        "https://github.com/example/repo/issues",
                        "https://github.com/example/repo/pulls",
                        "https://github.com/example/repo/releases",
                    ],
                    "guidance": "Continue", "confidence": "medium",
                },
            },
        }
        with open(work_dir / "artifacts" / "Research-Findings-myproject.yaml", "w") as f:
            yaml.dump(findings, f)
        result = runner.invoke(app, ["audit-confidence", "myproject"])
        report = (work_dir / "artifacts" / "Confidence-Audit-myproject.md").read_text()
        assert "Evidence Quality" in report
        assert "single domain" in report

    def test_cross_section_gpu_inconsistency(self, work_dir):
        (work_dir / "artifacts").mkdir()
        findings = {
            "project": "myproject",
            "performance": {"gpu_required": "true"},
            "hardware_analysis": {"gpu_operator_compatible": False},
        }
        with open(work_dir / "artifacts" / "Research-Findings-myproject.yaml", "w") as f:
            yaml.dump(findings, f)
        result = runner.invoke(app, ["audit-confidence", "myproject"])
        report = (work_dir / "artifacts" / "Confidence-Audit-myproject.md").read_text()
        assert "Cross-Section" in report
        assert "GPU required" in report

    def test_all_pass_when_clean(self, work_dir):
        (work_dir / "artifacts").mkdir()
        findings = {
            "project": "myproject",
            "community_health": {
                "stars": 5000, "health_assessment": "Healthy",
                "health_detail": {
                    "finding": "Project is actively maintained with strong community engagement",
                    "evidence": [
                        "https://github.com/example/repo",
                        "https://blog.example.com/analysis",
                    ],
                    "guidance": "Continue monitoring", "confidence": "high",
                },
            },
            "security_analysis": {
                "rootless_feasible": True,
                "rootless_detail": {
                    "finding": "Runs as non-root user 1001",
                    "evidence": ["https://github.com/example/Dockerfile"],
                    "guidance": "Verify on OCP", "confidence": "high",
                },
            },
            "performance": {"gpu_required": "true"},
            "hardware_analysis": {"gpu_operator_compatible": True},
        }
        with open(work_dir / "artifacts" / "Research-Findings-myproject.yaml", "w") as f:
            yaml.dump(findings, f)
        result = runner.invoke(app, ["audit-confidence", "myproject"])
        report = (work_dir / "artifacts" / "Confidence-Audit-myproject.md").read_text()
        assert "PASS" in report
        assert "Adjustments/flags: 0" in result.output


class TestPreScore:
    def test_missing_findings(self, work_dir):
        result = runner.invoke(app, ["pre-score", "myproject"])
        assert result.exit_code == 1

    def test_generates_md_and_yaml(self, work_dir):
        (work_dir / "artifacts").mkdir()
        findings = {
            "project": "myproject",
            "ubi_analysis": {"dockerfile_complexity": "Simple", "sample_dockerfile": "FROM ubi9",
                             "package_gaps": [], "package_mapping": [],
                             "arch_analysis": {"x86_64": {"feasible": True}, "aarch64": {"feasible": True}}},
            "security_analysis": {"rootless_feasible": True, "known_cves": [], "fips_compatible": True,
                                  "airgap_ready": True,
                                  "code_security_scan": {"hardcoded_urls": [],
                                                          "crypto_assessment": {"deprecated_algorithms": []},
                                                          "dependency_risk": {"known_vulnerable_deps": []}}},
            "operator_analysis": {"dsc_mapping_strategy": "Component", "rbac_requirements": "Namespace-scoped",
                                  "olm_packaging": "CSV packaging"},
            "hardware_analysis": {"gpu_operator_compatible": True, "prometheus_metrics": True,
                                  "s3_storage_support": True},
            "performance": {"gpu_required": "true"},
        }
        with open(work_dir / "artifacts" / "Research-Findings-myproject.yaml", "w") as f:
            yaml.dump(findings, f)
        result = runner.invoke(app, ["pre-score", "myproject"])
        assert result.exit_code == 0
        assert "Pre-score estimate" in result.output
        md_report = (work_dir / "artifacts" / "Pre-Score-myproject.md").read_text()
        assert "Pre-Score Estimate" in md_report
        assert "ESTIMATED" in md_report
        yaml_report = work_dir / "artifacts" / "Pre-Score-myproject.yaml"
        assert yaml_report.exists()
        data = yaml.safe_load(yaml_report.read_text())
        assert data["status"] == "ESTIMATED"
        assert isinstance(data["score"], int)
        assert data["decision"] in ("GO", "PIVOT", "NO-GO")
        assert len(data["estimates"]) == 14

    def test_poor_findings_score_low(self, work_dir):
        (work_dir / "artifacts").mkdir()
        findings = {
            "project": "myproject",
            "security_analysis": {"rootless_feasible": False, "fips_compatible": False,
                                  "airgap_ready": False},
            "hardware_analysis": {"gpu_operator_compatible": False, "prometheus_metrics": False,
                                  "s3_storage_support": False},
            "performance": {"gpu_required": "true"},
        }
        with open(work_dir / "artifacts" / "Research-Findings-myproject.yaml", "w") as f:
            yaml.dump(findings, f)
        result = runner.invoke(app, ["pre-score", "myproject"])
        assert result.exit_code == 0
        assert "NO-GO" in result.output or "PIVOT" in result.output

    def test_includes_scoring_criteria_from_kb(self, work_dir):
        (work_dir / "artifacts").mkdir()
        findings = {
            "project": "myproject",
            "ubi_analysis": {"dockerfile_complexity": "Simple", "sample_dockerfile": "FROM ubi9",
                             "package_gaps": [], "package_mapping": []},
            "security_analysis": {"rootless_feasible": True},
        }
        with open(work_dir / "artifacts" / "Research-Findings-myproject.yaml", "w") as f:
            yaml.dump(findings, f)
        result = runner.invoke(app, ["pre-score", "myproject"])
        md_report = (work_dir / "artifacts" / "Pre-Score-myproject.md").read_text()
        assert "Scoring Criteria Reference" in md_report


class TestDiffResearch:
    def test_missing_current(self, work_dir):
        result = runner.invoke(app, ["diff-research", "myproject", "--baseline", "nonexistent.yaml"])
        assert result.exit_code == 1

    def test_missing_baseline(self, work_dir):
        (work_dir / "artifacts").mkdir()
        (work_dir / "artifacts" / "Research-Findings-myproject.yaml").write_text("project: myproject\n")
        result = runner.invoke(app, ["diff-research", "myproject", "--baseline", "nonexistent.yaml"])
        assert result.exit_code == 1

    def test_metric_changes_detected(self, work_dir):
        (work_dir / "artifacts").mkdir()
        baseline = {"community_health": {"stars": 5000, "forks": 200}}
        current = {"community_health": {"stars": 6000, "forks": 250}}
        baseline_path = work_dir / "baseline.yaml"
        with open(baseline_path, "w") as f:
            yaml.dump(baseline, f)
        with open(work_dir / "artifacts" / "Research-Findings-myproject.yaml", "w") as f:
            yaml.dump(current, f)
        result = runner.invoke(app, ["diff-research", "myproject", "--baseline", str(baseline_path)])
        assert result.exit_code == 0
        report = (work_dir / "artifacts" / "Research-Delta-myproject.md").read_text()
        assert "Metric Changes" in report
        assert "stars" in report
        assert "+20.0%" in report

    def test_assessment_changes_detected(self, work_dir):
        (work_dir / "artifacts").mkdir()
        baseline = {"community_health": {"health_assessment": "At-Risk"}}
        current = {"community_health": {"health_assessment": "Healthy"}}
        baseline_path = work_dir / "baseline.yaml"
        with open(baseline_path, "w") as f:
            yaml.dump(baseline, f)
        with open(work_dir / "artifacts" / "Research-Findings-myproject.yaml", "w") as f:
            yaml.dump(current, f)
        result = runner.invoke(app, ["diff-research", "myproject", "--baseline", str(baseline_path)])
        report = (work_dir / "artifacts" / "Research-Delta-myproject.md").read_text()
        assert "Assessment Changes" in report
        assert "At-Risk" in report
        assert "Healthy" in report

    def test_new_findings_detected(self, work_dir):
        (work_dir / "artifacts").mkdir()
        baseline = {"license": {"spdx_identifier": "TBD"}}
        current = {"license": {"spdx_identifier": "Apache-2.0"}}
        baseline_path = work_dir / "baseline.yaml"
        with open(baseline_path, "w") as f:
            yaml.dump(baseline, f)
        with open(work_dir / "artifacts" / "Research-Findings-myproject.yaml", "w") as f:
            yaml.dump(current, f)
        result = runner.invoke(app, ["diff-research", "myproject", "--baseline", str(baseline_path)])
        report = (work_dir / "artifacts" / "Research-Delta-myproject.md").read_text()
        assert "New Findings" in report
        assert "Apache-2.0" in report

    def test_regressions_detected(self, work_dir):
        (work_dir / "artifacts").mkdir()
        baseline = {"architecture": {"deployment_model": "Deployment"}}
        current = {"architecture": {"deployment_model": "TBD"}}
        baseline_path = work_dir / "baseline.yaml"
        with open(baseline_path, "w") as f:
            yaml.dump(baseline, f)
        with open(work_dir / "artifacts" / "Research-Findings-myproject.yaml", "w") as f:
            yaml.dump(current, f)
        result = runner.invoke(app, ["diff-research", "myproject", "--baseline", str(baseline_path)])
        report = (work_dir / "artifacts" / "Research-Delta-myproject.md").read_text()
        assert "Regressions" in report
        assert "deployment_model" in report

    def test_security_changes_detected(self, work_dir):
        (work_dir / "artifacts").mkdir()
        baseline = {"security_analysis": {"rootless_feasible": False}}
        current = {"security_analysis": {"rootless_feasible": True}}
        baseline_path = work_dir / "baseline.yaml"
        with open(baseline_path, "w") as f:
            yaml.dump(baseline, f)
        with open(work_dir / "artifacts" / "Research-Findings-myproject.yaml", "w") as f:
            yaml.dump(current, f)
        result = runner.invoke(app, ["diff-research", "myproject", "--baseline", str(baseline_path)])
        report = (work_dir / "artifacts" / "Research-Delta-myproject.md").read_text()
        assert "Security Changes" in report
        assert "rootless_feasible" in report

    def test_confidence_changes_detected(self, work_dir):
        (work_dir / "artifacts").mkdir()
        baseline = {"community_health": {"health_detail": {"finding": "OK", "confidence": "low"}}}
        current = {"community_health": {"health_detail": {"finding": "OK", "confidence": "high"}}}
        baseline_path = work_dir / "baseline.yaml"
        with open(baseline_path, "w") as f:
            yaml.dump(baseline, f)
        with open(work_dir / "artifacts" / "Research-Findings-myproject.yaml", "w") as f:
            yaml.dump(current, f)
        result = runner.invoke(app, ["diff-research", "myproject", "--baseline", str(baseline_path)])
        report = (work_dir / "artifacts" / "Research-Delta-myproject.md").read_text()
        assert "Confidence Level Changes" in report

    def test_no_changes_detected(self, work_dir):
        (work_dir / "artifacts").mkdir()
        data = {"project": "myproject", "community_health": {"stars": 5000}}
        baseline_path = work_dir / "baseline.yaml"
        with open(baseline_path, "w") as f:
            yaml.dump(data, f)
        with open(work_dir / "artifacts" / "Research-Findings-myproject.yaml", "w") as f:
            yaml.dump(data, f)
        result = runner.invoke(app, ["diff-research", "myproject", "--baseline", str(baseline_path)])
        assert "Total changes: 0" in result.output
