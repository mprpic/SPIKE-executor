# SPIKE Executor

Skills for executing SPIKE investigations with human-in-the-loop approval gates on OpenShift.

## Artifact Conventions

All commands read from and write to the `artifacts/` directory in the working directory.

```
artifacts/
  spike_plan.md              # Generated SPIKE investigation plan
  jira_breakdown.md          # Epic/Task breakdown for Jira sync
  rfe_document.md            # RFE document for submission
  implementation_plan.md     # Phased implementation plan
  test_results.yaml          # Cluster test results (SCC, UBI checks)
  score_report.yaml          # Feasibility score and GO/PIVOT/NO-GO decision
```

## CLI Commands

```bash
spike-executor generate-plan <project>        # Render SPIKE plan from template
spike-executor generate-breakdown <project>   # Render Jira epic/task breakdown
spike-executor run-tests <project>            # Execute OpenShift cluster tests
spike-executor calculate-score <project>      # Score test results, output decision
spike-executor generate-rfe <project>         # Render RFE document
spike-executor sync-jira <project> --type spike  # Parse breakdown, POST to Jira
```

Each command prints a "Next step:" line to guide the human-in-the-loop workflow.

## Environment Variables

Required for Jira sync only:

```
JIRA_URL=https://your-site.atlassian.net
JIRA_USERNAME=your-email@example.com
JIRA_API_TOKEN=your-api-token
```

## Template Variables

Templates live in `templates/` and use Jinja2 with `StrictUndefined`. Common variables:

- `project` (str): Project name
- `date` (str): ISO date string
- `hypothesis` (str): SPIKE hypothesis
- `objectives` (list[str]): Investigation objectives
- `risks` (list[str]): Identified risks
- `epics` (list[dict]): Epic/task structure for Jira breakdown
- `phases` (list[dict]): Implementation phases
- `acceptance_criteria` (list[str]): RFE acceptance criteria

## Scoring Weights

| Check              | Points |
|--------------------|--------|
| rootless_execution | 30     |
| ubi_compatible     | 25     |
| gpu_allocation     | 25     |
| license            | 20     |

Decision bands: GO (>=85), PIVOT (65-84), NO-GO (<65).

## State Persistence

Long-running sessions write config to `tmp/` files to survive context compression.
Each skill invocation uses distinct file prefixes to avoid collisions.
