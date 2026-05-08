import json

from spike_executor.state import (
    load_state,
    save_state,
    mark_step_complete,
    get_next_step,
    format_status,
)


class TestLoadState:
    def test_fresh_state(self, work_dir):
        state = load_state("myproject")
        assert state["project"] == "myproject"
        assert state["current_step"] == "1"
        assert state["completed_steps"] == []
        assert state["rfe_status"] == "not_started"

    def test_existing_state(self, work_dir):
        (work_dir / "artifacts").mkdir()
        (work_dir / "artifacts" / ".spike-state-myproject.json").write_text(
            json.dumps({"project": "myproject", "current_step": "5a", "completed_steps": ["1", "2", "3", "4"]})
        )
        state = load_state("myproject")
        assert state["current_step"] == "5a"
        assert state["completed_steps"] == ["1", "2", "3", "4"]


class TestSaveState:
    def test_creates_file(self, work_dir):
        state = {"project": "myproject", "current_step": "2", "completed_steps": ["1"]}
        path = save_state("myproject", state)
        assert path.exists()
        saved = json.loads(path.read_text())
        assert saved["project"] == "myproject"
        assert "last_updated" in saved

    def test_creates_artifacts_dir(self, work_dir):
        state = {"project": "myproject", "current_step": "1", "completed_steps": []}
        save_state("myproject", state)
        assert (work_dir / "artifacts").is_dir()


class TestMarkStepComplete:
    def test_marks_and_advances(self, work_dir):
        state = mark_step_complete("myproject", "2")
        assert "2" in state["completed_steps"]
        assert state["current_step"] == "3"

    def test_no_duplicate_steps(self, work_dir):
        mark_step_complete("myproject", "2")
        state = mark_step_complete("myproject", "2")
        assert state["completed_steps"].count("2") == 1

    def test_extra_fields(self, work_dir):
        state = mark_step_complete("myproject", "7b", score=82, decision="PIVOT")
        assert state["score"] == 82
        assert state["decision"] == "PIVOT"


class TestGetNextStep:
    def test_fresh_project(self, work_dir):
        assert get_next_step("myproject") == "1"

    def test_after_some_steps(self, work_dir):
        mark_step_complete("myproject", "1")
        mark_step_complete("myproject", "2")
        assert get_next_step("myproject") == "3"

    def test_all_done(self, work_dir):
        from spike_executor.state import ALL_STEPS
        for step in ALL_STEPS:
            mark_step_complete("myproject", step)
        assert get_next_step("myproject") is None


class TestFormatStatus:
    def test_fresh_state(self):
        state = {
            "project": "myproject",
            "current_step": "1",
            "completed_steps": [],
            "score": None,
            "decision": None,
            "rfe_status": "not_started",
            "last_updated": "2026-05-08",
        }
        output = format_status(state)
        assert "Project: myproject" in output
        assert "Current step: 1" in output
        assert "Completed: none" in output

    def test_with_progress(self):
        state = {
            "project": "vllm",
            "current_step": "8a",
            "completed_steps": ["1", "2", "3", "4", "5a", "5b", "6", "7a", "7b"],
            "score": 92,
            "decision": "GO",
            "rfe_status": "not_started",
            "last_updated": "2026-05-08",
        }
        output = format_status(state)
        assert "Score: 92" in output
        assert "Decision: GO" in output
