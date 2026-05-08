"""Workflow state persistence for SPIKE investigations.

Reads and writes ``.spike-state-{project}.json`` files in the artifacts
directory, allowing workflows to be paused and resumed across sessions.
"""

import json
import os
from datetime import date
from pathlib import Path


ARTIFACTS = "artifacts"

ALL_STEPS = [
    "1", "2", "3", "4", "5a", "5b",
    "6", "7a", "7b", "8a", "8b", "9",
]


def _state_path(project: str) -> Path:
    return Path(ARTIFACTS) / f".spike-state-{project}.json"


def load_state(project: str) -> dict:
    """Load workflow state for a project, or return a fresh default."""
    path = _state_path(project)
    if path.exists():
        with open(path) as f:
            return json.load(f)
    return {
        "project": project,
        "current_step": "1",
        "completed_steps": [],
        "rfe_status": "not_started",
        "rfe_artifact": "",
        "score": None,
        "decision": None,
        "last_updated": str(date.today()),
    }


def save_state(project: str, state: dict) -> Path:
    """Persist workflow state to disk."""
    os.makedirs(ARTIFACTS, exist_ok=True)
    state["last_updated"] = str(date.today())
    path = _state_path(project)
    with open(path, "w") as f:
        json.dump(state, f, indent=2)
    return path


def mark_step_complete(project: str, step: str, **extra) -> dict:
    """Mark a step as complete and advance current_step."""
    state = load_state(project)
    if step not in state["completed_steps"]:
        state["completed_steps"].append(step)

    idx = ALL_STEPS.index(step) if step in ALL_STEPS else -1
    if idx + 1 < len(ALL_STEPS):
        state["current_step"] = ALL_STEPS[idx + 1]

    state.update(extra)
    save_state(project, state)
    return state


def get_next_step(project: str) -> str | None:
    """Return the next uncompleted step, or None if all done."""
    state = load_state(project)
    completed = set(state.get("completed_steps", []))
    for step in ALL_STEPS:
        if step not in completed:
            return step
    return None


def format_status(state: dict) -> str:
    """Produce a human-readable status summary."""
    completed = state.get("completed_steps", [])
    current = state.get("current_step", "1")
    lines = [
        f"Project: {state['project']}",
        f"Current step: {current}",
        f"Completed: {', '.join(completed) if completed else 'none'}",
        f"Score: {state.get('score', 'N/A')}",
        f"Decision: {state.get('decision', 'N/A')}",
        f"RFE status: {state.get('rfe_status', 'N/A')}",
        f"Last updated: {state.get('last_updated', 'N/A')}",
    ]
    return "\n".join(lines)
