import re
from pathlib import Path

import requests


def parse_breakdown(filepath: str) -> list[dict]:
    """Parse a Jira breakdown markdown file into structured epic/task data.

    Identifies ``## EPIC`` and ``#### TASK`` headers, extracts
    ``**Description:**`` and ``**Labels:**`` metadata from each section.
    """
    text = Path(filepath).read_text()
    if not text.strip():
        return []

    epics: list[dict] = []
    epic_sections = re.split(r"^## EPIC:\s*", text, flags=re.MULTILINE)

    for section in epic_sections[1:]:
        lines = section.strip().split("\n")
        epic_name = lines[0].strip()

        epic_desc = _extract_metadata(section, "Description")
        epic_labels = _extract_labels(section)

        tasks = _extract_tasks(section)

        epics.append({
            "name": epic_name,
            "description": epic_desc,
            "labels": epic_labels,
            "tasks": tasks,
        })

    return epics


def _extract_metadata(text: str, field: str) -> str:
    """Extract a **Field:** value from markdown text."""
    pattern = rf"\*\*{field}:\*\*\s*(.+)"
    match = re.search(pattern, text)
    return match.group(1).strip() if match else ""


def _extract_labels(text: str) -> list[str]:
    """Extract **Labels:** as a list from the first occurrence before any TASK header."""
    task_pos = text.find("#### TASK:")
    search_text = text[:task_pos] if task_pos != -1 else text
    raw = _extract_metadata(search_text, "Labels")
    if not raw:
        return []
    return [label.strip() for label in raw.split(",") if label.strip()]


def _extract_tasks(epic_section: str) -> list[dict]:
    """Extract tasks from an epic section."""
    tasks: list[dict] = []
    task_sections = re.split(r"^#### TASK:\s*", epic_section, flags=re.MULTILINE)

    for section in task_sections[1:]:
        lines = section.strip().split("\n")
        task_name = lines[0].strip()
        task_desc = _extract_metadata(section, "Description")
        task_labels = _extract_task_labels(section)
        tasks.append({
            "name": task_name,
            "description": task_desc,
            "labels": task_labels,
        })

    return tasks


def _extract_task_labels(text: str) -> list[str]:
    """Extract **Labels:** from a task section."""
    raw = _extract_metadata(text, "Labels")
    if not raw:
        return []
    return [label.strip() for label in raw.split(",") if label.strip()]


def build_jira_payloads(epics: list[dict], project_key: str) -> list[dict]:
    """Build Jira REST API JSON payloads from parsed epic/task data.

    Returns a flat list: one payload per epic, followed by one per task.
    """
    payloads: list[dict] = []

    for epic in epics:
        payloads.append({
            "fields": {
                "project": {"key": project_key},
                "issuetype": {"name": "Epic"},
                "summary": epic["name"],
                "description": epic.get("description", ""),
                "labels": epic.get("labels", []),
            }
        })

        for task in epic.get("tasks", []):
            payloads.append({
                "fields": {
                    "project": {"key": project_key},
                    "issuetype": {"name": "Task"},
                    "summary": task["name"],
                    "description": task.get("description", ""),
                    "labels": task.get("labels", []),
                }
            })

    return payloads


def create_jira_epics(
    payloads: list[dict],
    jira_url: str,
    username: str,
    token: str,
) -> list[dict]:
    """POST issue payloads to the Jira REST API.

    Returns a list of response dicts (one per created issue).
    Raises ValueError if jira_url is empty.
    """
    if not jira_url:
        raise ValueError("jira_url is required but was empty")

    results: list[dict] = []
    endpoint = f"{jira_url.rstrip('/')}/rest/api/2/issue"

    for payload in payloads:
        response = requests.post(
            endpoint,
            json=payload,
            auth=(username, token),
            headers={"Content-Type": "application/json"},
        )
        response.raise_for_status()
        results.append(response.json())

    return results
