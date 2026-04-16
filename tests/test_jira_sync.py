import json
from unittest.mock import patch, MagicMock

import pytest

from spike_executor.jira_sync import (
    parse_breakdown,
    build_jira_payloads,
    create_jira_epics,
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
        assert fields["labels"] == ["spike"]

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
        assert task_payload["fields"]["issuetype"]["name"] == "Task"
        assert task_payload["fields"]["summary"] == "Task 1"


class TestCreateJiraEpics:
    @patch("spike_executor.jira_sync.requests.post")
    def test_success(self, mock_post):
        mock_response = MagicMock()
        mock_response.status_code = 201
        mock_response.json.return_value = {"key": "MYPROJ-1"}
        mock_response.raise_for_status = MagicMock()
        mock_post.return_value = mock_response

        payloads = [{"fields": {"summary": "Test Epic"}}]
        results = create_jira_epics(
            payloads, "https://jira.example.com", "user", "token",
        )
        assert len(results) == 1
        assert results[0]["key"] == "MYPROJ-1"
        mock_post.assert_called_once()

    def test_missing_env_raises(self):
        with pytest.raises(ValueError, match="jira_url"):
            create_jira_epics([{}], "", "user", "token")

    @patch("spike_executor.jira_sync.requests.post")
    def test_api_error(self, mock_post):
        mock_response = MagicMock()
        mock_response.status_code = 400
        mock_response.raise_for_status.side_effect = Exception("Bad Request")
        mock_post.return_value = mock_response

        payloads = [{"fields": {"summary": "Test"}}]
        with pytest.raises(Exception, match="Bad Request"):
            create_jira_epics(
                payloads, "https://jira.example.com", "user", "token",
            )
