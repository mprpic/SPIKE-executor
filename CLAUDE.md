# SPIKE Executor

Skills for executing RHOAI SPIKE investigations with human-in-the-loop approval gates on OpenShift.

## Artifact Conventions

All commands read from and write to the `artifacts/` directory. Files use the `<Type>-<project>` naming pattern.

```
artifacts/
  SPIKE-Plan-<project>.md              # 3-phase SPIKE investigation plan
  SPIKE-Jira-Preview-<project>.md      # SPIKE Jira structure preview (no tickets created)
  SPIKE-Jira-Tickets-<project>.md      # Detailed Jira ticket artifact with descriptions
  Jira-Links-<project>-spike.md        # Created SPIKE Jira ticket keys/URLs
  Research-Findings-<project>.yaml     # Structured research findings (AI enrichment)
  Research-Findings-<project>.md       # Human-readable research findings report
  Research-Prompt-<project>.md         # Structured LLM research prompt for AI enrichment
  Research-Validation-<project>.md     # Hallucination detection validation report
  Dockerfile.ubi-<project>             # Project-specific UBI Dockerfile (extracted from research)
  Test-Plan-<project>.md               # Human-readable test plan (4 suites, 14 checks)
  test_suite_<project>.py              # Generated pytest test suite
  Test-Results-<project>.yaml          # Per-check pass/fail results
  Feasibility-Report-<project>.md      # Rubric-based feasibility report with per-check breakdown
  Feasibility-Report-<project>.yaml    # Machine-readable score + domain breakdown
  RFE-Input-<project>.md               # RFE document (rfe-creator compatible format)
  SPIKE-Summary-<project>.md           # Final summary with artifact inventory + timeline
  .spike-state-<project>.json          # Workflow state persistence
```

## CLI Commands (9-Step Workflow)

```bash
spike-executor generate-plan <project>          # Step 2: 3-phase SPIKE plan
spike-executor preview-jira <project>           # Step 3: Jira structure preview
spike-executor sync-jira <project>              # Step 4: Create SPIKE Jira tickets + links
spike-executor research <project>               # Step 5a: Research findings scaffold (YAML + MD)
spike-executor validate-research <project>      # Step 5a-validate: Hallucination detection
spike-executor extract-ubi-dockerfile <project> # Step 5a-extract: Extract UBI Dockerfile for tests
spike-executor update-jira-tickets <project>    # Step 5b: Add targeted research comments to Jira
spike-executor generate-test-plan-cmd <project> # Step 6a: Human-readable test plan
spike-executor generate-test-suite <project>    # Step 6b: Pytest test suite
spike-executor run-tests <project>              # Step 7a: Execute pytest suite
spike-executor calculate-score <project>        # Step 7b: Rubric-based scoring
spike-executor generate-rfe <project>           # Step 8a: RFE input document
spike-executor approve-rfe <project>            # Step 8b: RFE approval gate (HITL)
spike-executor complete <project>               # Step 9: Finalize SPIKE + summary
spike-executor status <project>                 # Show workflow state
spike-executor resume <project>                 # Resume from last saved step
```

Each command prints a "Next step:" line to guide the human-in-the-loop workflow.

## Environment Variables

Required for Jira sync only (aligned with rfe-creator):

```
JIRA_SERVER=https://your-site.atlassian.net
JIRA_USER=your-email@example.com
JIRA_TOKEN=your-api-token
```

Legacy names (`JIRA_URL`, `JIRA_USERNAME`, `JIRA_API_TOKEN`) are also supported as fallback.

For test execution, `oc login` must be active on the target cluster.

## Scoring

Rubric-based scoring (0-3 scale) across 4 domains (14 total checks):

| Score | Level      | Meaning                              |
|-------|------------|--------------------------------------|
| 3     | Full Pass  | Meets all criteria, production-ready |
| 2     | Partial    | Works with minor gaps                |
| 1     | Minimal    | Significant gaps, feasible with effort |
| 0     | Fail       | Fundamental blocker                  |

| Domain              | Weight | Checks |
|---------------------|--------|--------|
| UBI Feasibility     | 25     | ubi_base_image, ubi_package_deps, ubi_multi_arch, ubi_dockerfile |
| Operator Integration| 20     | operator_dsc_cr, operator_rbac, operator_olm |
| Security & Hardening| 30     | sec_rootless, sec_cve_scan, sec_fips_crypto, sec_airgap |
| Hardware & MLOps    | 25     | hw_gpu_alloc, hw_prometheus, hw_s3_storage |

Domain score = (sum_of_check_scores / (num_checks * 3)) * weight.

Decision bands: GO (>= 80), PIVOT (55-79), NO-GO (< 55).

Security critical failure gate: if ANY security check scores 0, the decision cannot be GO.

## Modules

- `plan_generator.py`: Jinja2 template renderer
- `test_generator.py`: Phase 2 parser + pytest test suite generator
- `test_executor.py`: Runs pytest suites, parses JUnit XML results
- `scorer.py`: Rubric-based scoring (0-3) with security gate + GO/PIVOT/NO-GO bands
- `jira_sync.py`: Markdown parser + Jira REST API sync (retry, labels, comments, issue update)
- `state.py`: Workflow state persistence (.spike-state-<project>.json)
- `cli.py`: Typer CLI with 9-step workflow commands

## Templates

- `spike_plan.md.j2`: 3-phase SPIKE plan
- `spike_epic_template.md.j2`: EPIC/User Stories preview with acceptance criteria
- `jira_tickets.md.j2`: Detailed Jira ticket artifact
- `jira_links.md.j2`: Structured Jira ticket links table
- `jira_preview.md.j2`: Jira structure preview with counts
- `jira_breakdown.md.j2`: EPIC/TASK markdown for Jira sync
- `research_findings.yaml.j2`: Research findings YAML scaffold (comprehensive multi-layered structure)
- `research_findings.md.j2`: Human-readable research findings report (renders all detail fields)
- `research_prompt.md.j2`: Structured LLM research prompt (research brief for AI enrichment)
- `test_suites.md.j2`: Human-readable test plan
- `test_results.md.j2`: Test results report
- `feasibility_report.md.j2`: Rubric-based feasibility report with per-check breakdown
- `rfe_document.md.j2`: WHY/WHAT/OUTCOME RFE format (legacy)
- `rfe_input.md.j2`: rfe-creator compatible RFE input (YAML frontmatter + markdown)
- `spike_summary.md.j2`: Final SPIKE summary with artifact inventory
