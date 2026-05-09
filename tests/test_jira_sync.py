import json
from unittest.mock import patch, MagicMock, call

import pytest

from spike_executor.jira_sync import (
    parse_breakdown,
    parse_jira_links,
    parse_jira_links_with_summary,
    build_jira_payloads,
    create_jira_epics,
    update_jira_issue,
    add_comment,
    add_labels,
    remove_labels,
    get_transitions,
    transition_issue,
    markdown_to_adf,
    _api_call_with_retry,
    SPIKE_LABELS,
    REQUEST_TIMEOUT,
    MAX_RETRIES,
)


SAMPLE_BREAKDOWN = """\
# Jira Breakdown: my-project

**Date:** 2026-04-16

---

## EPIC: Platform SCC Migration

**Description:** Migrate all workloads to restricted-v2 SCC profile

**Labels:** spike, scc-migration

#### TASK: Audit current SCC usage

**Description:** Scan all deployments for SCC annotations

**Labels:** spike, audit

#### TASK: Update Helm charts

**Description:** Modify Helm charts to enforce restricted-v2

**Labels:** spike, helm

## EPIC: UBI Base Image Rollout

**Description:** Replace all community images with UBI equivalents

**Labels:** spike, ubi

#### TASK: Inventory container images

**Description:** List all images in use across namespaces

**Labels:** spike, inventory

---
"""


class TestParseBreakdown:
    def test_extracts_epics(self, tmp_path):
        f = tmp_path / "breakdown.md"
        f.write_text(SAMPLE_BREAKDOWN)
        epics = parse_breakdown(str(f))
        assert len(epics) == 2
        assert epics[0]["name"] == "Platform SCC Migration"
        assert epics[1]["name"] == "UBI Base Image Rollout"

    def test_extracts_tasks(self, tmp_path):
        f = tmp_path / "breakdown.md"
        f.write_text(SAMPLE_BREAKDOWN)
        epics = parse_breakdown(str(f))
        assert len(epics[0]["tasks"]) == 2
        assert epics[0]["tasks"][0]["name"] == "Audit current SCC usage"
        assert epics[0]["tasks"][1]["name"] == "Update Helm charts"
        assert len(epics[1]["tasks"]) == 1

    def test_extracts_metadata(self, tmp_path):
        f = tmp_path / "breakdown.md"
        f.write_text(SAMPLE_BREAKDOWN)
        epics = parse_breakdown(str(f))
        assert epics[0]["description"] == "Migrate all workloads to restricted-v2 SCC profile"
        assert epics[0]["labels"] == ["spike", "scc-migration"]
        assert epics[0]["tasks"][0]["description"] == "Scan all deployments for SCC annotations"

    def test_empty_file(self, tmp_path):
        f = tmp_path / "empty.md"
        f.write_text("")
        epics = parse_breakdown(str(f))
        assert epics == []


SAMPLE_JIRA_LINKS = """\
# Jira Tickets: myproject (SPIKE)

**Date:** 2026-04-16
**Jira URL:** https://jira.example.com
**Total Created:** 3

---

| # | Key | Type | Summary | URL |
|---|-----|------|---------|-----|
| 1 | PROJ-1 | Epic | Community Assessment | [PROJ-1](https://jira.example.com/browse/PROJ-1) |
| 2 | PROJ-2 | Task | Community health audit | [PROJ-2](https://jira.example.com/browse/PROJ-2) |
| 3 | PROJ-3 | Task | Architecture review | [PROJ-3](https://jira.example.com/browse/PROJ-3) |
"""

SAMPLE_DRY_RUN_LINKS = """\
# Jira Tickets: myproject (SPIKE (DRY-RUN))

**Date:** 2026-04-16
**Jira URL:** https://jira.example.com
**Total Created:** 2

---

| # | Key | Type | Summary | URL |
|---|-----|------|---------|-----|
| 1 | DRY-RUN-1 | Epic | Community Assessment | [DRY-RUN-1](https://jira.example.com/browse/DRY-RUN-1) |
| 2 | DRY-RUN-2 | Task | Community health audit | [DRY-RUN-2](https://jira.example.com/browse/DRY-RUN-2) |
"""


class TestParseJiraLinks:
    def test_extracts_real_keys(self, tmp_path):
        f = tmp_path / "links.md"
        f.write_text(SAMPLE_JIRA_LINKS)
        keys = parse_jira_links(str(f))
        assert keys == ["PROJ-1", "PROJ-2", "PROJ-3"]

    def test_skips_dry_run_keys(self, tmp_path):
        f = tmp_path / "links.md"
        f.write_text(SAMPLE_DRY_RUN_LINKS)
        keys = parse_jira_links(str(f))
        assert keys == []

    def test_mixed_keys(self, tmp_path):
        mixed = SAMPLE_JIRA_LINKS + (
            "| 4 | DRY-RUN-1 | Task | Dry run task | "
            "[DRY-RUN-1](https://jira.example.com/browse/DRY-RUN-1) |\n"
        )
        f = tmp_path / "links.md"
        f.write_text(mixed)
        keys = parse_jira_links(str(f))
        assert keys == ["PROJ-1", "PROJ-2", "PROJ-3"]

    def test_empty_file(self, tmp_path):
        f = tmp_path / "empty.md"
        f.write_text("")
        keys = parse_jira_links(str(f))
        assert keys == []


class TestBuildJiraPayloads:
    def test_builds_correct_structure(self):
        epics = [
            {
                "name": "My Epic",
                "description": "Epic desc",
                "labels": ["spike"],
                "tasks": [],
            }
        ]
        payloads = build_jira_payloads(epics, "MYPROJ")
        assert len(payloads) == 1
        fields = payloads[0]["fields"]
        assert fields["project"]["key"] == "MYPROJ"
        assert fields["issuetype"]["name"] == "Epic"
        assert fields["summary"] == "My Epic"
        assert fields["description"] == "Epic desc"
        assert fields["priority"] == {"name": "Normal"}

    def test_includes_spike_executor_labels(self):
        epics = [
            {
                "name": "My Epic",
                "description": "Epic desc",
                "labels": ["spike"],
                "tasks": [{"name": "T1", "description": "", "labels": []}],
            }
        ]
        payloads = build_jira_payloads(epics, "MYPROJ")
        for payload in payloads:
            labels = payload["fields"]["labels"]
            assert SPIKE_LABELS["auto_created"] in labels
            assert SPIKE_LABELS["spike"] in labels

    def test_custom_priority(self):
        epics = [{"name": "E", "description": "", "labels": [], "tasks": []}]
        payloads = build_jira_payloads(epics, "MYPROJ", priority="High")
        assert payloads[0]["fields"]["priority"] == {"name": "High"}

    def test_nested_tasks(self):
        epics = [
            {
                "name": "My Epic",
                "description": "Epic desc",
                "labels": ["spike"],
                "tasks": [
                    {
                        "name": "Task 1",
                        "description": "Task desc",
                        "labels": ["spike", "task"],
                    }
                ],
            }
        ]
        payloads = build_jira_payloads(epics, "MYPROJ")
        assert len(payloads) == 2
        epic_payload = payloads[0]
        task_payload = payloads[1]
        assert epic_payload["fields"]["issuetype"]["name"] == "Epic"
        assert task_payload["fields"]["issuetype"]["name"] == "Story"
        assert task_payload["fields"]["summary"] == "Task 1"

    def test_meta_tracks_epic_index(self):
        epics = [
            {"name": "E1", "description": "", "labels": [], "tasks": [
                {"name": "S1", "description": "", "labels": []},
            ]},
            {"name": "E2", "description": "", "labels": [], "tasks": [
                {"name": "S2", "description": "", "labels": []},
            ]},
        ]
        payloads = build_jira_payloads(epics, "MYPROJ")
        assert payloads[0]["_meta"] == {"type": "epic", "epic_index": 0}
        assert payloads[1]["_meta"] == {"type": "story", "epic_index": 0}
        assert payloads[2]["_meta"] == {"type": "epic", "epic_index": 1}
        assert payloads[3]["_meta"] == {"type": "story", "epic_index": 1}

    def test_no_duplicate_labels(self):
        epics = [
            {
                "name": "E",
                "description": "",
                "labels": [SPIKE_LABELS["auto_created"], "extra"],
                "tasks": [],
            }
        ]
        payloads = build_jira_payloads(epics, "MYPROJ")
        labels = payloads[0]["fields"]["labels"]
        assert labels.count(SPIKE_LABELS["auto_created"]) == 1


class TestCreateJiraEpics:
    @patch("spike_executor.jira_sync.requests.post")
    def test_success(self, mock_post):
        mock_response = MagicMock()
        mock_response.status_code = 201
        mock_response.json.return_value = {"key": "MYPROJ-1"}
        mock_response.raise_for_status = MagicMock()
        mock_post.return_value = mock_response

        payloads = [{"fields": {"summary": "Test Epic", "description": "Epic desc"}}]
        results = create_jira_epics(
            payloads, "https://jira.example.com", "user", "token",
        )
        assert len(results) == 1
        assert results[0]["key"] == "MYPROJ-1"
        mock_post.assert_called_once()
        posted = mock_post.call_args.kwargs["json"]
        assert posted["fields"]["description"]["type"] == "doc"
        assert posted["fields"]["description"]["version"] == 1

    @patch("spike_executor.jira_sync.requests.post")
    def test_stories_linked_to_parent_epic(self, mock_post):
        call_count = 0
        def make_response(*args, **kwargs):
            nonlocal call_count
            call_count += 1
            resp = MagicMock()
            resp.status_code = 201
            resp.json.return_value = {"key": f"PROJ-{call_count}"}
            resp.raise_for_status = MagicMock()
            return resp
        mock_post.side_effect = make_response

        payloads = [
            {"_meta": {"type": "epic", "epic_index": 0}, "fields": {"summary": "Epic 1"}},
            {"_meta": {"type": "story", "epic_index": 0}, "fields": {"summary": "Story 1"}},
            {"_meta": {"type": "story", "epic_index": 0}, "fields": {"summary": "Story 2"}},
        ]
        results = create_jira_epics(payloads, "https://jira.example.com", "user", "token")
        assert len(results) == 3
        story1_call = mock_post.call_args_list[1]
        story2_call = mock_post.call_args_list[2]
        assert story1_call.kwargs["json"]["fields"]["parent"] == {"key": "PROJ-1"}
        assert story2_call.kwargs["json"]["fields"]["parent"] == {"key": "PROJ-1"}

    def test_missing_env_raises(self):
        with pytest.raises(ValueError, match="jira_url"):
            create_jira_epics([{}], "", "user", "token")

    @patch("spike_executor.jira_sync.requests.post")
    def test_api_error(self, mock_post):
        mock_response = MagicMock()
        mock_response.status_code = 400
        mock_response.ok = False
        mock_response.text = '{"errors": {"summary": "required"}}'
        mock_response.raise_for_status.side_effect = Exception("Bad Request")
        mock_post.return_value = mock_response

        payloads = [{"fields": {"summary": "Test"}}]
        with pytest.raises(Exception, match="Bad Request"):
            create_jira_epics(
                payloads, "https://jira.example.com", "user", "token",
            )


class TestUpdateJiraIssue:
    @patch("spike_executor.jira_sync.requests.put")
    def test_success(self, mock_put):
        mock_response = MagicMock()
        mock_response.status_code = 204
        mock_response.raise_for_status = MagicMock()
        mock_put.return_value = mock_response

        result = update_jira_issue(
            "PROJ-1", {"description": "Updated"}, "https://jira.example.com", "user", "token",
        )
        assert result["key"] == "PROJ-1"
        assert result["status"] == "updated"
        mock_put.assert_called_once()
        posted_fields = mock_put.call_args.kwargs["json"]["fields"]
        assert posted_fields["description"]["type"] == "doc"
        assert posted_fields["description"]["version"] == 1

    def test_missing_url_raises(self):
        with pytest.raises(ValueError, match="jira_url"):
            update_jira_issue("PROJ-1", {}, "", "user", "token")

    def test_missing_key_raises(self):
        with pytest.raises(ValueError, match="issue_key"):
            update_jira_issue("", {}, "https://jira.example.com", "user", "token")


class TestApiCallWithRetry:
    @patch("spike_executor.jira_sync.time.sleep")
    @patch("spike_executor.jira_sync.requests.post")
    def test_retries_on_429(self, mock_post, mock_sleep):
        fail_resp = MagicMock()
        fail_resp.status_code = 429
        ok_resp = MagicMock()
        ok_resp.status_code = 200
        ok_resp.json.return_value = {"key": "PROJ-1"}
        mock_post.side_effect = [fail_resp, ok_resp]

        result = _api_call_with_retry(
            "post", "https://jira.example.com/rest/api/3/issue",
            json={"fields": {}}, auth=("u", "t"), headers={},
        )
        assert result.status_code == 200
        assert mock_post.call_count == 2
        mock_sleep.assert_called_once_with(1)

    @patch("spike_executor.jira_sync.time.sleep")
    @patch("spike_executor.jira_sync.requests.post")
    def test_retries_on_502(self, mock_post, mock_sleep):
        fail_resp = MagicMock()
        fail_resp.status_code = 502
        mock_post.return_value = fail_resp

        result = _api_call_with_retry(
            "post", "https://jira.example.com/rest/api/3/issue",
            json={"fields": {}}, auth=("u", "t"), headers={},
        )
        assert result.status_code == 502
        assert mock_post.call_count == MAX_RETRIES + 1

    @patch("spike_executor.jira_sync.time.sleep")
    @patch("spike_executor.jira_sync.requests.post")
    def test_no_retry_on_400(self, mock_post, mock_sleep):
        resp = MagicMock()
        resp.status_code = 400
        mock_post.return_value = resp

        result = _api_call_with_retry(
            "post", "https://jira.example.com/rest/api/3/issue",
            json={"fields": {}}, auth=("u", "t"), headers={},
        )
        assert result.status_code == 400
        assert mock_post.call_count == 1
        mock_sleep.assert_not_called()

    @patch("spike_executor.jira_sync.time.sleep")
    @patch("spike_executor.jira_sync.requests.put")
    def test_exponential_backoff(self, mock_put, mock_sleep):
        fail_resp = MagicMock()
        fail_resp.status_code = 503
        ok_resp = MagicMock()
        ok_resp.status_code = 204
        mock_put.side_effect = [fail_resp, fail_resp, ok_resp]

        _api_call_with_retry(
            "put", "https://jira.example.com/rest/api/3/issue/PROJ-1",
            json={}, auth=("u", "t"), headers={},
        )
        assert mock_sleep.call_args_list == [call(1), call(4)]

    @patch("spike_executor.jira_sync.requests.post")
    def test_uses_60s_timeout(self, mock_post):
        resp = MagicMock()
        resp.status_code = 201
        mock_post.return_value = resp

        _api_call_with_retry(
            "post", "https://jira.example.com/rest/api/3/issue",
            json={}, auth=("u", "t"), headers={},
        )
        _, kwargs = mock_post.call_args
        assert kwargs["timeout"] == REQUEST_TIMEOUT


class TestAddLabels:
    @patch("spike_executor.jira_sync.requests.put")
    def test_adds_labels(self, mock_put):
        resp = MagicMock()
        resp.status_code = 204
        resp.raise_for_status = MagicMock()
        mock_put.return_value = resp

        add_labels("PROJ-1", ["spike-executor-auto-created"], "https://jira.example.com", "user", "token")
        _, kwargs = mock_put.call_args
        payload = kwargs["json"]
        assert payload == {"update": {"labels": [{"add": "spike-executor-auto-created"}]}}

    @patch("spike_executor.jira_sync.requests.put")
    def test_multiple_labels(self, mock_put):
        resp = MagicMock()
        resp.status_code = 204
        resp.raise_for_status = MagicMock()
        mock_put.return_value = resp

        add_labels("PROJ-1", ["label-a", "label-b"], "https://jira.example.com", "user", "token")
        _, kwargs = mock_put.call_args
        ops = kwargs["json"]["update"]["labels"]
        assert len(ops) == 2
        assert {"add": "label-a"} in ops
        assert {"add": "label-b"} in ops

    def test_missing_url_raises(self):
        with pytest.raises(ValueError, match="jira_url"):
            add_labels("PROJ-1", ["x"], "", "user", "token")

    def test_missing_key_raises(self):
        with pytest.raises(ValueError, match="issue_key"):
            add_labels("", ["x"], "https://jira.example.com", "user", "token")


class TestRemoveLabels:
    @patch("spike_executor.jira_sync.requests.put")
    def test_removes_labels(self, mock_put):
        resp = MagicMock()
        resp.status_code = 204
        resp.raise_for_status = MagicMock()
        mock_put.return_value = resp

        remove_labels("PROJ-1", ["old-label"], "https://jira.example.com", "user", "token")
        _, kwargs = mock_put.call_args
        payload = kwargs["json"]
        assert payload == {"update": {"labels": [{"remove": "old-label"}]}}

    def test_missing_url_raises(self):
        with pytest.raises(ValueError, match="jira_url"):
            remove_labels("PROJ-1", ["x"], "", "user", "token")

    def test_missing_key_raises(self):
        with pytest.raises(ValueError, match="issue_key"):
            remove_labels("", ["x"], "https://jira.example.com", "user", "token")


class TestMarkdownToAdf:
    def test_empty_string(self):
        result = markdown_to_adf("")
        assert result == {"type": "doc", "version": 1, "content": [{"type": "paragraph", "content": []}]}

    def test_plain_paragraph(self):
        result = markdown_to_adf("Hello world")
        assert result["type"] == "doc"
        assert result["version"] == 1
        assert len(result["content"]) == 1
        para = result["content"][0]
        assert para["type"] == "paragraph"
        assert para["content"] == [{"type": "text", "text": "Hello world"}]

    def test_heading(self):
        result = markdown_to_adf("## Research Findings")
        block = result["content"][0]
        assert block["type"] == "heading"
        assert block["attrs"]["level"] == 2
        assert block["content"] == [{"type": "text", "text": "Research Findings"}]

    def test_heading_levels(self):
        result = markdown_to_adf("# H1\n### H3")
        assert result["content"][0]["attrs"]["level"] == 1
        assert result["content"][1]["attrs"]["level"] == 3

    def test_bold_text(self):
        result = markdown_to_adf("**Bold** normal")
        para = result["content"][0]
        assert para["type"] == "paragraph"
        assert len(para["content"]) == 2
        assert para["content"][0] == {"type": "text", "text": "Bold", "marks": [{"type": "strong"}]}
        assert para["content"][1] == {"type": "text", "text": " normal"}

    def test_bold_field_value(self):
        result = markdown_to_adf("**Community Health:** Healthy")
        para = result["content"][0]
        assert para["content"][0] == {"type": "text", "text": "Community Health:", "marks": [{"type": "strong"}]}
        assert para["content"][1] == {"type": "text", "text": " Healthy"}

    def test_bullet_list(self):
        result = markdown_to_adf("- Item one\n- Item two\n- Item three")
        assert len(result["content"]) == 1
        bl = result["content"][0]
        assert bl["type"] == "bulletList"
        assert len(bl["content"]) == 3
        for item in bl["content"]:
            assert item["type"] == "listItem"
            assert item["content"][0]["type"] == "paragraph"

    def test_checkbox_items(self):
        result = markdown_to_adf("- [ ] Check one\n- [x] Check two")
        bl = result["content"][0]
        assert bl["type"] == "bulletList"
        assert bl["content"][0]["content"][0]["content"][0]["text"] == "Check one"
        assert bl["content"][1]["content"][0]["content"][0]["text"] == "Check two"

    def test_numbered_items(self):
        result = markdown_to_adf("- 1. First\n- 2. Second")
        bl = result["content"][0]
        assert bl["type"] == "bulletList"
        assert bl["content"][0]["content"][0]["content"][0]["text"] == "First"
        assert bl["content"][1]["content"][0]["content"][0]["text"] == "Second"

    def test_horizontal_rule(self):
        result = markdown_to_adf("Text above\n\n---\n\nText below")
        types = [n["type"] for n in result["content"]]
        assert types == ["paragraph", "rule", "paragraph"]

    def test_mixed_story_description(self):
        md = (
            "## User Story\n\n"
            "**As a** engineer, **I need to** test **because** quality\n\n"
            "---\n\n"
            "## Acceptance Criteria\n\n"
            "- [ ] Criterion one\n"
            "- [ ] Criterion two"
        )
        result = markdown_to_adf(md)
        types = [n["type"] for n in result["content"]]
        assert types == ["heading", "paragraph", "rule", "heading", "bulletList"]

    def test_epic_description(self):
        md = (
            "## Problem Statement\n\n"
            "The problem is X\n\n"
            "---\n\n"
            "## Desired Outcome\n\n"
            "The outcome is Y\n\n"
            "---\n\n"
            "## User Stories\n\n"
            "- 1. Story one\n"
            "- 2. Story two"
        )
        result = markdown_to_adf(md)
        types = [n["type"] for n in result["content"]]
        assert types == [
            "heading", "paragraph", "rule",
            "heading", "paragraph", "rule",
            "heading", "bulletList",
        ]

    def test_research_update(self):
        md = (
            "## Research Findings: myproject\n\n"
            "---\n\n"
            "## Community Health\n\n"
            "- **Stars:** 10000\n"
            "- **Health Assessment:** Healthy"
        )
        result = markdown_to_adf(md)
        types = [n["type"] for n in result["content"]]
        assert types == ["heading", "rule", "heading", "bulletList"]
        bl = result["content"][3]
        first_item_text = bl["content"][0]["content"][0]["content"]
        assert first_item_text[0] == {"type": "text", "text": "Stars:", "marks": [{"type": "strong"}]}
        assert first_item_text[1] == {"type": "text", "text": " 10000"}


class TestAddComment:
    @patch("spike_executor.jira_sync.requests.post")
    def test_success(self, mock_post):
        mock_response = MagicMock()
        mock_response.status_code = 201
        mock_response.json.return_value = {"id": "12345", "self": "https://jira.example.com/rest/api/3/issue/PROJ-1/comment/12345"}
        mock_response.raise_for_status = MagicMock()
        mock_post.return_value = mock_response

        result = add_comment(
            "PROJ-1", "## Research\n\n- Finding 1", "https://jira.example.com", "user", "token",
        )
        assert result["id"] == "12345"
        mock_post.assert_called_once()
        url = mock_post.call_args.args[0]
        assert url == "https://jira.example.com/rest/api/3/issue/PROJ-1/comment"

    @patch("spike_executor.jira_sync.requests.post")
    def test_comment_body_is_adf(self, mock_post):
        mock_response = MagicMock()
        mock_response.status_code = 201
        mock_response.json.return_value = {"id": "1"}
        mock_response.raise_for_status = MagicMock()
        mock_post.return_value = mock_response

        add_comment("PROJ-1", "Hello world", "https://jira.example.com", "user", "token")
        posted = mock_post.call_args.kwargs["json"]
        assert posted["body"]["type"] == "doc"
        assert posted["body"]["version"] == 1

    def test_missing_url_raises(self):
        with pytest.raises(ValueError, match="jira_url"):
            add_comment("PROJ-1", "text", "", "user", "token")

    def test_missing_key_raises(self):
        with pytest.raises(ValueError, match="issue_key"):
            add_comment("", "text", "https://jira.example.com", "user", "token")

    def test_empty_comment_raises(self):
        with pytest.raises(ValueError, match="comment_markdown"):
            add_comment("PROJ-1", "", "https://jira.example.com", "user", "token")

    def test_whitespace_only_comment_raises(self):
        with pytest.raises(ValueError, match="comment_markdown"):
            add_comment("PROJ-1", "   \n\n  ", "https://jira.example.com", "user", "token")


class TestParseJiraLinksWithSummary:
    def test_extracts_keys_and_summaries(self, tmp_path):
        f = tmp_path / "links.md"
        f.write_text(SAMPLE_JIRA_LINKS)
        result = parse_jira_links_with_summary(str(f))
        assert len(result) == 3
        assert result[0]["key"] == "PROJ-1"
        assert result[0]["type"] == "Epic"
        assert result[0]["summary"] == "Community Assessment"
        assert result[1]["key"] == "PROJ-2"
        assert result[1]["summary"] == "Community health audit"
        assert result[2]["key"] == "PROJ-3"
        assert result[2]["summary"] == "Architecture review"

    def test_skips_dry_run(self, tmp_path):
        f = tmp_path / "links.md"
        f.write_text(SAMPLE_DRY_RUN_LINKS)
        result = parse_jira_links_with_summary(str(f))
        assert result == []

    def test_empty_file(self, tmp_path):
        f = tmp_path / "empty.md"
        f.write_text("")
        result = parse_jira_links_with_summary(str(f))
        assert result == []

    def test_mixed_keys_filters_dry_run(self, tmp_path):
        mixed = SAMPLE_JIRA_LINKS + (
            "| 4 | DRY-RUN-1 | Task | Dry run task | "
            "[DRY-RUN-1](https://jira.example.com/browse/DRY-RUN-1) |\n"
        )
        f = tmp_path / "links.md"
        f.write_text(mixed)
        result = parse_jira_links_with_summary(str(f))
        assert len(result) == 3
        assert all(r["key"].startswith("PROJ-") for r in result)


class TestGetTransitions:
    @patch("spike_executor.jira_sync.requests.get")
    def test_success(self, mock_get):
        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.json.return_value = {
            "transitions": [
                {"id": "11", "to": {"name": "In Progress"}},
                {"id": "21", "to": {"name": "Review"}},
                {"id": "31", "name": "Done"},
            ]
        }
        mock_response.raise_for_status = MagicMock()
        mock_get.return_value = mock_response

        result = get_transitions("PROJ-1", "https://jira.example.com", "user", "token")
        assert len(result) == 3
        assert result[0] == {"id": "11", "name": "In Progress"}
        assert result[1] == {"id": "21", "name": "Review"}
        assert result[2] == {"id": "31", "name": "Done"}

    def test_missing_url_raises(self):
        with pytest.raises(ValueError, match="jira_url"):
            get_transitions("PROJ-1", "", "user", "token")

    def test_missing_key_raises(self):
        with pytest.raises(ValueError, match="issue_key"):
            get_transitions("", "https://jira.example.com", "user", "token")


class TestTransitionIssue:
    @patch("spike_executor.jira_sync.requests.post")
    @patch("spike_executor.jira_sync.requests.get")
    def test_success(self, mock_get, mock_post):
        get_resp = MagicMock()
        get_resp.status_code = 200
        get_resp.json.return_value = {
            "transitions": [
                {"id": "11", "to": {"name": "In Progress"}},
                {"id": "21", "to": {"name": "Review"}},
            ]
        }
        get_resp.raise_for_status = MagicMock()
        mock_get.return_value = get_resp

        post_resp = MagicMock()
        post_resp.status_code = 204
        post_resp.raise_for_status = MagicMock()
        mock_post.return_value = post_resp

        result = transition_issue("PROJ-1", "In Progress", "https://jira.example.com", "user", "token")
        assert result is True
        posted = mock_post.call_args.kwargs["json"]
        assert posted == {"transition": {"id": "11"}}

    @patch("spike_executor.jira_sync.requests.post")
    @patch("spike_executor.jira_sync.requests.get")
    def test_case_insensitive(self, mock_get, mock_post):
        get_resp = MagicMock()
        get_resp.status_code = 200
        get_resp.json.return_value = {
            "transitions": [{"id": "21", "to": {"name": "Review"}}]
        }
        get_resp.raise_for_status = MagicMock()
        mock_get.return_value = get_resp

        post_resp = MagicMock()
        post_resp.status_code = 204
        post_resp.raise_for_status = MagicMock()
        mock_post.return_value = post_resp

        result = transition_issue("PROJ-1", "review", "https://jira.example.com", "user", "token")
        assert result is True

    @patch("spike_executor.jira_sync.requests.get")
    def test_no_matching_transition_returns_false(self, mock_get):
        get_resp = MagicMock()
        get_resp.status_code = 200
        get_resp.json.return_value = {
            "transitions": [{"id": "11", "to": {"name": "In Progress"}}]
        }
        get_resp.raise_for_status = MagicMock()
        mock_get.return_value = get_resp

        result = transition_issue("PROJ-1", "Review", "https://jira.example.com", "user", "token")
        assert result is False

    def test_missing_url_raises(self):
        with pytest.raises(ValueError, match="jira_url"):
            transition_issue("PROJ-1", "Review", "", "user", "token")

    def test_missing_key_raises(self):
        with pytest.raises(ValueError, match="issue_key"):
            transition_issue("", "Review", "https://jira.example.com", "user", "token")

    def test_missing_status_raises(self):
        with pytest.raises(ValueError, match="target_status"):
            transition_issue("PROJ-1", "", "https://jira.example.com", "user", "token")


class TestBuildJiraPayloadsReporterAssignee:
    def test_sets_reporter_and_assignee_when_username_provided(self):
        epics = [{"name": "E1", "description": "", "labels": [], "tasks": [
            {"name": "S1", "description": "", "labels": []},
        ]}]
        payloads = build_jira_payloads(epics, "MYPROJ", username="jdoe@example.com")
        for payload in payloads:
            fields = payload["fields"]
            assert fields["reporter"] == {"name": "jdoe@example.com"}
            assert fields["assignee"] == {"name": "jdoe@example.com"}

    def test_no_reporter_assignee_without_username(self):
        epics = [{"name": "E1", "description": "", "labels": [], "tasks": []}]
        payloads = build_jira_payloads(epics, "MYPROJ")
        fields = payloads[0]["fields"]
        assert "reporter" not in fields
        assert "assignee" not in fields

    def test_empty_username_no_reporter_assignee(self):
        epics = [{"name": "E1", "description": "", "labels": [], "tasks": []}]
        payloads = build_jira_payloads(epics, "MYPROJ", username="")
        fields = payloads[0]["fields"]
        assert "reporter" not in fields
        assert "assignee" not in fields
