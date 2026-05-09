import copy
import logging
import re
import time
from pathlib import Path

import requests

logger = logging.getLogger(__name__)

SPIKE_LABEL_PREFIX = "spike-executor-"
SPIKE_LABELS = {
    "auto_created": f"{SPIKE_LABEL_PREFIX}auto-created",
    "auto_updated": f"{SPIKE_LABEL_PREFIX}auto-updated",
    "spike": f"{SPIKE_LABEL_PREFIX}spike",
}

RETRYABLE_STATUS_CODES = {429, 502, 503, 504}
MAX_RETRIES = 3
REQUEST_TIMEOUT = 60


def _parse_inline_marks(text: str) -> list[dict]:
    """Split text on **bold** spans and return ADF text nodes with marks."""
    segments = re.split(r"(\*\*.+?\*\*)", text)
    nodes: list[dict] = []
    for seg in segments:
        if not seg:
            continue
        if seg.startswith("**") and seg.endswith("**"):
            nodes.append({"type": "text", "text": seg[2:-2], "marks": [{"type": "strong"}]})
        else:
            nodes.append({"type": "text", "text": seg})
    return nodes


def markdown_to_adf(markdown: str) -> dict:
    """Convert a markdown string to Atlassian Document Format (ADF).

    Handles the subset used by SPIKE-executor: headings, bold, bullet lists,
    checkboxes, numbered items, horizontal rules, and paragraphs.
    """
    if not markdown.strip():
        return {"type": "doc", "version": 1, "content": [{"type": "paragraph", "content": []}]}

    content: list[dict] = []
    list_items: list[dict] = []

    def _flush_list():
        if list_items:
            content.append({"type": "bulletList", "content": list(list_items)})
            list_items.clear()

    for line in markdown.split("\n"):
        stripped = line.strip()

        if not stripped:
            _flush_list()
            continue

        if re.match(r"^-{3,}\s*$", stripped):
            _flush_list()
            content.append({"type": "rule"})
            continue

        heading_match = re.match(r"^(#{1,6})\s+(.+)$", stripped)
        if heading_match:
            _flush_list()
            level = len(heading_match.group(1))
            text = heading_match.group(2)
            content.append({
                "type": "heading",
                "attrs": {"level": level},
                "content": _parse_inline_marks(text),
            })
            continue

        list_match = re.match(r"^-\s+(.*)$", stripped)
        if list_match:
            item_text = list_match.group(1)
            item_text = re.sub(r"^\[[ x]]\s*", "", item_text)
            item_text = re.sub(r"^\d+\.\s+", "", item_text)
            list_items.append({
                "type": "listItem",
                "content": [{"type": "paragraph", "content": _parse_inline_marks(item_text)}],
            })
            continue

        _flush_list()
        content.append({"type": "paragraph", "content": _parse_inline_marks(stripped)})

    _flush_list()

    if not content:
        content.append({"type": "paragraph", "content": []})

    return {"type": "doc", "version": 1, "content": content}


def _api_call_with_retry(
    method: str,
    url: str,
    *,
    json: dict | None = None,
    auth: tuple[str, str] | None = None,
    headers: dict | None = None,
) -> requests.Response:
    """Make an HTTP request with retry and exponential backoff for transient errors."""
    for attempt in range(MAX_RETRIES + 1):
        response = getattr(requests, method)(
            url,
            json=json,
            auth=auth,
            headers=headers,
            timeout=REQUEST_TIMEOUT,
        )
        if response.status_code not in RETRYABLE_STATUS_CODES or attempt == MAX_RETRIES:
            return response
        wait = 4 ** attempt
        logger.warning(
            "Jira API returned %d, retrying in %ds (attempt %d/%d)",
            response.status_code, wait, attempt + 1, MAX_RETRIES,
        )
        time.sleep(wait)
    return response


def resolve_user_field(
    jira_url: str,
    username: str,
    token: str,
) -> dict:
    """Resolve the authenticated user to a Jira user field dict.

    Jira Cloud requires ``{"accountId": "..."}`` while Jira Server uses
    ``{"name": "..."}``.  Calls ``/rest/api/3/myself`` to discover the
    correct format.  Returns an empty dict on failure so callers can
    gracefully omit reporter/assignee.
    """
    if not jira_url or not username or not token:
        return {}
    try:
        endpoint = f"{jira_url.rstrip('/')}/rest/api/3/myself"
        resp = _api_call_with_retry(
            "get", endpoint, auth=(username, token),
            headers={"Content-Type": "application/json"},
        )
        if resp.status_code == 200:
            data = resp.json()
            if "accountId" in data:
                return {"accountId": data["accountId"]}
            if "name" in data:
                return {"name": data["name"]}
    except Exception:
        logger.warning("Failed to resolve Jira user, skipping reporter/assignee")
    return {}


def add_labels(
    issue_key: str,
    labels: list[str],
    jira_url: str,
    username: str,
    token: str,
) -> None:
    """Add labels to an existing Jira issue without replacing existing ones."""
    if not jira_url:
        raise ValueError("jira_url is required but was empty")
    if not issue_key:
        raise ValueError("issue_key is required but was empty")

    endpoint = f"{jira_url.rstrip('/')}/rest/api/3/issue/{issue_key}"
    payload = {"update": {"labels": [{"add": label} for label in labels]}}

    response = _api_call_with_retry(
        "put",
        endpoint,
        json=payload,
        auth=(username, token),
        headers={"Content-Type": "application/json"},
    )
    response.raise_for_status()


def remove_labels(
    issue_key: str,
    labels: list[str],
    jira_url: str,
    username: str,
    token: str,
) -> None:
    """Remove labels from an existing Jira issue."""
    if not jira_url:
        raise ValueError("jira_url is required but was empty")
    if not issue_key:
        raise ValueError("issue_key is required but was empty")

    endpoint = f"{jira_url.rstrip('/')}/rest/api/3/issue/{issue_key}"
    payload = {"update": {"labels": [{"remove": label} for label in labels]}}

    response = _api_call_with_retry(
        "put",
        endpoint,
        json=payload,
        auth=(username, token),
        headers={"Content-Type": "application/json"},
    )
    response.raise_for_status()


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


def parse_jira_links(filepath: str) -> list[str]:
    """Parse ticket keys from a Jira links markdown table.

    Reads lines matching ``| # | KEY | Type | ...`` and returns a list of
    issue keys (e.g. ``['PROJ-1', 'PROJ-2']``).  Keys starting with
    ``DRY-RUN`` are filtered out.
    """
    text = Path(filepath).read_text()
    if not text.strip():
        return []

    pattern = re.compile(r"^\|\s*\d+\s*\|\s*(\S+)\s*\|", re.MULTILINE)
    keys = [m.group(1) for m in pattern.finditer(text)]
    return [k for k in keys if not k.startswith("DRY-RUN")]


def build_jira_payloads(
    epics: list[dict],
    project_key: str,
    priority: str = "Normal",
    username: str = "",
    user_field: dict | None = None,
) -> list[dict]:
    """Build Jira REST API JSON payloads from parsed epic/task data.

    Returns a flat list: one payload per epic, followed by its stories.
    Every payload includes ``spike-executor-auto-created`` and
    ``spike-executor-spike`` labels for identification.
    Each payload has a ``_meta`` key (stripped before POST) indicating
    its type and parent epic index for hierarchy linking.

    When *user_field* is provided (e.g. ``{"accountId": "..."}`` for
    Jira Cloud or ``{"name": "..."}`` for Jira Server), it is set as
    both reporter and assignee on every issue.  Falls back to
    ``{"name": username}`` when only *username* is given (legacy).
    """
    auto_labels = [SPIKE_LABELS["auto_created"], SPIKE_LABELS["spike"]]
    resolved = user_field or ({"name": username} if username else {})
    user_fields: dict = {}
    if resolved:
        user_fields = {
            "reporter": resolved,
            "assignee": resolved,
        }

    payloads: list[dict] = []
    epic_index = 0

    for epic in epics:
        labels = list(set(epic.get("labels", []) + auto_labels))
        fields = {
            "project": {"key": project_key},
            "issuetype": {"name": "Epic"},
            "summary": epic["name"],
            "description": epic.get("description", ""),
            "labels": labels,
            "priority": {"name": priority},
            **user_fields,
        }
        payloads.append({
            "_meta": {"type": "epic", "epic_index": epic_index},
            "fields": fields,
        })

        for task in epic.get("tasks", []):
            task_labels = list(set(task.get("labels", []) + auto_labels))
            task_fields = {
                "project": {"key": project_key},
                "issuetype": {"name": "Story"},
                "summary": task["name"],
                "description": task.get("description", ""),
                "labels": task_labels,
                "priority": {"name": priority},
                **user_fields,
            }
            payloads.append({
                "_meta": {"type": "story", "epic_index": epic_index},
                "fields": task_fields,
            })

        epic_index += 1

    return payloads


def create_jira_epics(
    payloads: list[dict],
    jira_url: str,
    username: str,
    token: str,
) -> list[dict]:
    """POST issue payloads to the Jira REST API.

    Creates Epics first, then links Stories to their parent Epic via
    the ``parent`` field. Returns a list of response dicts (one per
    created issue). Uses retry with exponential backoff for transient errors.
    Raises ValueError if jira_url is empty.
    """
    if not jira_url:
        raise ValueError("jira_url is required but was empty")

    results: list[dict] = []
    endpoint = f"{jira_url.rstrip('/')}/rest/api/3/issue"
    epic_keys: dict[int, str] = {}

    for payload in payloads:
        meta = payload.pop("_meta", {})
        issue_type = meta.get("type", "")
        epic_idx = meta.get("epic_index")

        if issue_type == "story" and epic_idx in epic_keys:
            payload["fields"]["parent"] = {"key": epic_keys[epic_idx]}

        post_payload = copy.deepcopy(payload)
        desc = post_payload.get("fields", {}).get("description")
        if isinstance(desc, str) and desc:
            post_payload["fields"]["description"] = markdown_to_adf(desc)

        response = _api_call_with_retry(
            "post",
            endpoint,
            json=post_payload,
            auth=(username, token),
            headers={"Content-Type": "application/json"},
        )
        if not response.ok:
            logger.error(
                "Jira API error %d for %s: %s",
                response.status_code,
                post_payload.get("fields", {}).get("summary", "?"),
                response.text[:500],
            )
            response.raise_for_status()
        result = response.json()
        results.append(result)

        if issue_type == "epic" and epic_idx is not None:
            epic_keys[epic_idx] = result.get("key", "")

    return results


def update_jira_issue(
    issue_key: str,
    update_fields: dict,
    jira_url: str,
    username: str,
    token: str,
) -> dict:
    """PUT updated fields to an existing Jira issue.

    Returns the response dict.
    Uses retry with exponential backoff for transient errors.
    Raises ValueError if jira_url or issue_key is empty.
    """
    if not jira_url:
        raise ValueError("jira_url is required but was empty")
    if not issue_key:
        raise ValueError("issue_key is required but was empty")

    endpoint = f"{jira_url.rstrip('/')}/rest/api/3/issue/{issue_key}"
    api_fields = dict(update_fields)
    if isinstance(api_fields.get("description"), str) and api_fields["description"]:
        api_fields["description"] = markdown_to_adf(api_fields["description"])
    payload = {"fields": api_fields}

    response = _api_call_with_retry(
        "put",
        endpoint,
        json=payload,
        auth=(username, token),
        headers={"Content-Type": "application/json"},
    )
    response.raise_for_status()
    return {"key": issue_key, "status": "updated"}


def add_comment(
    issue_key: str,
    comment_markdown: str,
    jira_url: str,
    username: str,
    token: str,
) -> dict:
    """Add a comment to an existing Jira issue.

    Converts markdown to ADF and posts via the Jira REST API v3 comment
    endpoint. Returns the created comment JSON (contains ``id``, ``self``, etc.).
    """
    if not jira_url:
        raise ValueError("jira_url is required but was empty")
    if not issue_key:
        raise ValueError("issue_key is required but was empty")
    if not comment_markdown or not comment_markdown.strip():
        raise ValueError("comment_markdown is required but was empty")

    endpoint = f"{jira_url.rstrip('/')}/rest/api/3/issue/{issue_key}/comment"
    body_adf = markdown_to_adf(comment_markdown)
    payload = {"body": body_adf}

    response = _api_call_with_retry(
        "post",
        endpoint,
        json=payload,
        auth=(username, token),
        headers={"Content-Type": "application/json"},
    )
    response.raise_for_status()
    return response.json()


def get_transitions(
    issue_key: str,
    jira_url: str,
    username: str,
    token: str,
) -> list[dict]:
    """Get available transitions for a Jira issue.

    Returns a list of dicts with ``id`` and ``name`` keys.
    """
    if not jira_url:
        raise ValueError("jira_url is required but was empty")
    if not issue_key:
        raise ValueError("issue_key is required but was empty")

    endpoint = f"{jira_url.rstrip('/')}/rest/api/3/issue/{issue_key}/transitions"
    response = _api_call_with_retry(
        "get",
        endpoint,
        auth=(username, token),
        headers={"Content-Type": "application/json"},
    )
    response.raise_for_status()
    data = response.json()
    return [
        {"id": t["id"], "name": t.get("to", {}).get("name", t.get("name", ""))}
        for t in data.get("transitions", [])
    ]


def transition_issue(
    issue_key: str,
    target_status: str,
    jira_url: str,
    username: str,
    token: str,
) -> bool:
    """Transition a Jira issue to a target status.

    Discovers available transitions, finds one matching *target_status*
    (case-insensitive), and executes it.  Returns ``True`` if the
    transition succeeded, ``False`` if no matching transition was found.
    """
    if not jira_url:
        raise ValueError("jira_url is required but was empty")
    if not issue_key:
        raise ValueError("issue_key is required but was empty")
    if not target_status:
        raise ValueError("target_status is required but was empty")

    transitions = get_transitions(issue_key, jira_url, username, token)
    target_lower = target_status.lower()
    match = None
    for t in transitions:
        if t["name"].lower() == target_lower:
            match = t
            break

    if not match:
        logger.warning(
            "No transition to '%s' found for %s. Available: %s",
            target_status,
            issue_key,
            ", ".join(t["name"] for t in transitions),
        )
        return False

    endpoint = f"{jira_url.rstrip('/')}/rest/api/3/issue/{issue_key}/transitions"
    payload = {"transition": {"id": match["id"]}}
    response = _api_call_with_retry(
        "post",
        endpoint,
        json=payload,
        auth=(username, token),
        headers={"Content-Type": "application/json"},
    )
    response.raise_for_status()
    return True


def parse_jira_links_with_summary(filepath: str) -> list[dict]:
    """Parse ticket keys, types, and summaries from a Jira links markdown table.

    Returns a list of dicts with ``key``, ``type``, and ``summary`` fields.
    Keys starting with ``DRY-RUN`` are filtered out.
    """
    text = Path(filepath).read_text()
    if not text.strip():
        return []

    pattern = re.compile(
        r"^\|\s*\d+\s*\|\s*(\S+)\s*\|\s*(\S+)\s*\|\s*(.+?)\s*\|",
        re.MULTILINE,
    )
    results = []
    for m in pattern.finditer(text):
        key = m.group(1)
        if key.startswith("DRY-RUN"):
            continue
        results.append({
            "key": key,
            "type": m.group(2),
            "summary": m.group(3).strip(),
        })
    return results
