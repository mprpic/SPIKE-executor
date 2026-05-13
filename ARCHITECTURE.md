# Architecture

## System Overview

SPIKE Executor is a Python CLI tool built on [Typer](https://typer.tiangolo.com/) that orchestrates 9-step SPIKE investigations. It uses Jinja2 for template-based artifact generation, communicates with Jira via REST API v3, generates executable pytest suites for OpenShift cluster validation, and applies rubric-based scoring to produce GO/PIVOT/NO-GO feasibility decisions.

### System Architecture

![System Architecture](docs/diagrams/architecture.png)

*D2 source: [docs/diagrams/architecture.d2](docs/diagrams/architecture.d2)*

### Workflow Flowchart

![9-Step Workflow](docs/diagrams/workflow.png)

*D2 source: [docs/diagrams/workflow.d2](docs/diagrams/workflow.d2)*

```mermaid
flowchart TD
    S1["1. Intake"] --> S2["2. Generate Plan"]
    S2 --> BP1{"Approve Plan?"}
    BP1 --> S3["3. Preview Jira"]
    S3 --> BP2{"Create Jiras?"}
    BP2 -->|"--skip-jira"| S5a
    BP2 --> S4["4. Sync Jira"]
    S4 --> S5a["5a. Research Scaffold"]
    S5a --> S5enrich["5a. AI Enrichment"]
    S5enrich --> S5val["5a-val. Validate Research"]
    S5val --> S5ext["5a-ext. Extract UBI Dockerfile"]
    S5ext --> S5b["5b. Update Jira Tickets"]
    S5b --> BP3{"Approve Research?"}
    BP3 --> S6a["6a. Generate Test Plan"]
    S6a --> BP4{"Approve Test Plan?"}
    BP4 --> S6b["6b. Generate Test Suite"]
    S6b -->|"--skip-tests"| S8a
    S6b --> BP5{"Start Execution?"}
    BP5 --> S7a["7a. Run Tests"]
    S7a --> S7b["7b. Calculate Score"]
    S7b --> D1{"GO / PIVOT / NO-GO"}
    D1 -->|"GO or PIVOT"| S8a["8a. Generate RFE"]
    D1 -->|"NO-GO"| STOP["Investigate Failures"]
    S8a --> BP6{"Approve RFE?"}
    BP6 --> S8b["8b. Approve RFE"]
    S8b --> S9["9. Complete"]

    style BP1 fill:#f9f,stroke:#333
    style BP2 fill:#f9f,stroke:#333
    style BP3 fill:#f9f,stroke:#333
    style BP4 fill:#f9f,stroke:#333
    style BP5 fill:#f9f,stroke:#333
    style BP6 fill:#f9f,stroke:#333
    style D1 fill:#ff9,stroke:#333
    style STOP fill:#f66,stroke:#333
```

Diamond shapes are human-in-the-loop approval gates. The workflow pauses at each gate and waits for explicit user approval before proceeding.

---

## Module Responsibilities

| Module | Lines | Responsibility | Key Functions |
|--------|-------|---------------|---------------|
| `cli.py` | ~1900 | Typer CLI app with 16 commands, credential discovery, section formatters for Jira comments | `generate_plan()`, `sync_jira()`, `research()`, `validate_research()`, `calculate_score()`, `generate_rfe()` |
| `jira_sync.py` | ~560 | Markdown-to-ADF conversion, Jira REST API with retry, issue parsing, transitions | `create_jira_epics()`, `add_comment()`, `transition_issue()`, `build_jira_payloads()` |
| `plan_generator.py` | ~30 | Jinja2 template loading and rendering | `render_template()` |
| `scorer.py` | ~240 | Rubric definitions, domain-weighted scoring, security gate enforcement | `calculate_final_score()`, `calculate_domain_scores()` |
| `state.py` | ~90 | JSON-based workflow state persistence | `load_state()`, `save_state()`, `mark_step_complete()` |
| `test_executor.py` | ~100 | Pytest subprocess execution, JUnit XML result parsing | `run_generated_tests()`, `run_cluster_tests()` |
| `test_generator.py` | ~310 | SPIKE plan Phase 2 parser, pytest suite code generation | `parse_plan_phase2()`, `generate_test_script()`, `generate_test_plan()` |

### Module Dependency Graph

![Module & Class Diagram](docs/diagrams/modules.png)

*D2 source: [docs/diagrams/modules.d2](docs/diagrams/modules.d2)*

`cli.py` is the orchestration hub — it imports from all 6 other modules. The only inter-module dependency outside the CLI is `test_generator.py` importing `render_template()` from `plan_generator.py`. All other modules are independent of each other.

---

## Template System

15 Jinja2 templates in `templates/` generate all structured artifacts:

| Template | Step | Output |
|----------|------|--------|
| `spike_plan.md.j2` | 2 | `SPIKE-Plan-<project>.md` |
| `spike_epic_template.md.j2` | 3 | `SPIKE-Jira-Preview-<project>.md` |
| `jira_preview.md.j2` | 3 | Jira structure with counts |
| `jira_breakdown.md.j2` | 4 | EPIC/TASK markdown for Jira sync |
| `jira_tickets.md.j2` | 4 | `SPIKE-Jira-Tickets-<project>.md` |
| `jira_links.md.j2` | 4 | `Jira-Links-<project>-spike.md` |
| `research_findings.yaml.j2` | 5a | `Research-Findings-<project>.yaml` |
| `research_findings.md.j2` | 5a | `Research-Findings-<project>.md` |
| `research_prompt.md.j2` | 5a | `Research-Prompt-<project>.md` |
| `test_suites.md.j2` | 6a | `Test-Plan-<project>.md` |
| `test_results.md.j2` | 7a | Test results report |
| `feasibility_report.md.j2` | 7b | `Feasibility-Report-<project>.md` |
| `rfe_input.md.j2` | 8a | `RFE-Input-<project>.md` |
| `rfe_document.md.j2` | — | Legacy RFE format |
| `spike_summary.md.j2` | 9 | `SPIKE-Summary-<project>.md` |

All templates are rendered by `plan_generator.render_template()`, which uses Jinja2's `StrictUndefined` mode — missing template variables cause errors rather than silent blanks.

---

## Data Flow

This diagram shows how artifacts produced by one step are consumed by later steps:

```mermaid
flowchart LR
    GP["generate-plan"] -->|"SPIKE-Plan"| PJ["preview-jira"]
    GP -->|"SPIKE-Plan"| GTS["generate-test-suite"]
    PJ -->|"epic context"| SJ["sync-jira"]
    SJ -->|"Jira-Links"| UJT["update-jira-tickets"]
    R["research"] -->|"Research YAML"| VR["validate-research"]
    R -->|"Research YAML"| EUD["extract-ubi-dockerfile"]
    R -->|"Research YAML"| UJT
    R -->|"Research YAML"| GRFE["generate-rfe"]
    EUD -->|"Dockerfile.ubi"| GTS
    GTS -->|"test_suite.py"| RT["run-tests"]
    RT -->|"Test-Results"| CS["calculate-score"]
    CS -->|"Feasibility-Report"| GRFE
    CS -->|"Feasibility-Report"| C["complete"]
```

### Data Flow Chains

1. **Plan chain:** `generate-plan` produces the SPIKE plan. `preview-jira` uses it for epic/story context. `generate-test-suite` parses Phase 2 sections from it.

2. **Jira chain:** `sync-jira` creates tickets and writes `Jira-Links`. `update-jira-tickets` reads that file to know which tickets to add research comments to.

3. **Research chain:** `research` produces the YAML/MD scaffold and AI enrichment prompt. After enrichment, `validate-research` checks for hallucinated data. `extract-ubi-dockerfile` pulls the sample Dockerfile from the YAML.

4. **Test chain:** `generate-test-suite` reads Phase 2 from the plan and optionally the extracted UBI Dockerfile. `run-tests` executes the pytest suite and produces JUnit XML, parsed to YAML results. `calculate-score` reads the test results.

5. **RFE chain:** `generate-rfe` reads both `Feasibility-Report.yaml` (score/decision) and `Research-Findings.yaml` (community data) to populate the RFE template.

---

## Jira Integration

### API and Protocols

- **API version:** Jira REST API v3
- **Authentication:** Basic auth (username + API token)
- **Content format:** Atlassian Document Format (ADF) — `markdown_to_adf()` converts headings, bold, bullet lists, horizontal rules, and paragraphs
- **Retry logic:** Exponential backoff (4^attempt seconds, up to 3 retries) for status codes 429, 502, 503, 504
- **Labels:** `spike-executor-auto-created`, `spike-executor-auto-updated`, `spike-executor-spike`

### Credential Discovery

```
1. Environment variables (JIRA_SERVER, JIRA_USER, JIRA_TOKEN)
2. .env file in project root
3. ~/.config/jira/config
4. ~/.netrc (matching Jira hostname)
5. Interactive prompt (with option to save to .env)
```

### Jira Ticket Lifecycle

```mermaid
flowchart TD
    subgraph Step4["Step 4: sync-jira"]
        CRED["Discover Credentials"]
        CRED --> PARSE["Parse SPIKE Plan<br/>(plan → epics/stories)"]
        PARSE --> BUILD["build_jira_payloads()<br/>Set reporter & assignee"]
        BUILD --> CREATE["create_jira_epics()<br/>Epics first, then Stories<br/>linked via parent field"]
        CREATE --> ADF1["markdown_to_adf()<br/>Convert descriptions"]
        ADF1 --> POST["POST /rest/api/3/issue<br/>with retry backoff"]
        POST --> LBL1["Add labels:<br/>auto-created, spike"]
        LBL1 --> TR1["transition_issue()<br/>→ In Progress"]
        TR1 --> LINKS["Write Jira-Links artifact"]
    end

    subgraph Step5b["Step 5b: update-jira-tickets"]
        READ["Read Jira-Links<br/>(parse ticket keys)"]
        READ --> MATCH["Match story summary<br/>→ research sections<br/>via STORY_SECTION_MAP"]
        MATCH --> FMT["_build_section_comment()<br/>Format with _SECTION_FORMATTERS"]
        FMT --> ADF2["markdown_to_adf()<br/>Convert comment"]
        ADF2 --> CMT["add_comment()<br/>POST comment to ticket"]
        CMT --> LBL2["Add labels:<br/>auto-updated"]
        LBL2 --> TR2["transition_issue()<br/>→ Review"]
    end

    Step4 --> Step5b

    style Step4 fill:#e6f3ff,stroke:#333
    style Step5b fill:#fff3e6,stroke:#333
```

### Section-to-Story Mapping

When updating Jira tickets with research comments, each story receives only its relevant research sections. The mapping uses keyword matching on story summaries:

| Story Keyword | Research Sections |
|--------------|-------------------|
| community health | `community_health` |
| architecture review | `architecture`, `performance` |
| license compliance | `license` |
| ubi feasibility | `ubi_analysis` |
| operator integration | `operator_analysis` |
| security hardening | `security_analysis` |
| hardware | `hardware_analysis` |
| model | `model_ecosystem` |

Epic tickets are skipped (they retain their original descriptions). Stories with no keyword match receive no comment.

---

## Scoring Pipeline

```mermaid
flowchart LR
    TR["Test Results<br/>YAML"] --> NR["Normalize<br/>bool→3/0<br/>int→clamp 0-3"]
    NR --> DS["Domain Scores<br/>4 domains"]
    DS --> WS["Weighted Sum<br/>0-100"]
    DS --> SG{"Security<br/>Gate"}
    WS --> DB["Decision<br/>Bands"]
    SG -->|"any sec=0"| DB
    DB --> GO["GO ≥ 80"]
    DB --> PIV["PIVOT 55-79"]
    DB --> NOGO["NO-GO < 55"]

    style SG fill:#ff9,stroke:#333
    style GO fill:#6f6,stroke:#333
    style PIV fill:#ff9,stroke:#333
    style NOGO fill:#f66,stroke:#333
```

### Domain Scoring Formula

```
domain_score = (sum_of_check_scores / (num_checks × 3)) × weight
total_score = sum(all domain scores)
```

### Security Gate

If any check in the Security & Hardening domain (`sec_rootless`, `sec_cve_scan`, `sec_fips_crypto`, `sec_airgap`) scores 0, the overall decision is capped at PIVOT — it cannot be GO regardless of the total score. This prevents a project with a fundamental security blocker from proceeding to RFE.

### Input Normalization

Test results can be boolean or integer:
- `true` → 3 (Full Pass)
- `false` → 0 (Fail)
- Integers are clamped to the 0-3 range

---

## State Management

Workflow progress is persisted in `.spike-state-<project>.json` inside the `artifacts/` directory.

### Schema

```json
{
  "project": "ProjectName",
  "current_step": "5a",
  "completed_steps": ["1", "2", "3", "4"],
  "rfe_status": null,
  "rfe_artifact": null,
  "score": null,
  "decision": null,
  "last_updated": "2026-05-09T17:30:00"
}
```

### Step IDs

```
1 → 2 → 3 → 4 → 5a → 5b → 6 → 7a → 7b → 8a → 8b → 9
```

`mark_step_complete()` appends the step ID to `completed_steps` and advances `current_step` to the next in sequence. The `resume` command maps step IDs to CLI command names so the user knows which command to run next.

---

## Hooks

Three shell scripts in `hooks/` run automatically during Claude Code sessions, configured in `.claude/settings.json`:

```mermaid
flowchart LR
    subgraph PreToolUse["PreToolUse (Write)"]
        BK["backup-artifact.sh<br/>Copy to .backups/"]
    end

    subgraph PostToolUse["PostToolUse (Write)"]
        VA["validate-artifact.sh<br/>YAML syntax / MD tables"]
        AV["auto-validate-research.sh<br/>Run validate-research"]
    end

    W["Write Tool<br/>(artifacts/*)"] --> BK
    BK --> WRITE["File Written"]
    WRITE --> VA
    WRITE --> AV

    style PreToolUse fill:#fff3e6,stroke:#333
    style PostToolUse fill:#e6f3ff,stroke:#333
```

| Hook | Event | Scope | Action |
|------|-------|-------|--------|
| `backup-artifact.sh` | PreToolUse (Write) | `artifacts/**` | Copies existing file to `artifacts/.backups/<name>.<timestamp>` |
| `validate-artifact.sh` | PostToolUse (Write) | `artifacts/**/*.yaml`, `*.md` | YAML: `yaml.safe_load()` validation. MD: pipe-count consistency in tables |
| `auto-validate-research.sh` | PostToolUse (Write) | `Research-Findings-*.yaml` | Auto-runs `spike-executor validate-research <project>` |

Hooks only trigger on files inside `artifacts/`. Writes to other directories pass through unchanged.

---

## MCP Server Integration

Three MCP servers configured in `.mcp.json` augment the SPIKE workflow:

```mermaid
flowchart TD
    CC["Claude Code"] --> AT["Atlassian MCP<br/>(Jira search/read)"]
    CC --> GH["GitHub MCP<br/>(repos, issues, PRs)"]
    CC --> FE["Fetch MCP<br/>(web content)"]
    CC --> K8S["Kubernetes MCP<br/>(pods, deployments, ns)"]

    AT -.->|"read"| JIRA["Jira REST API"]
    CLI["cli.py<br/>jira_sync.py"] -->|"create/comment/transition"| JIRA

    GH -.->|"read"| GHAPI["GitHub API"]
    FE -.->|"fetch"| WEB["Web URLs"]
    K8S -.->|"query"| OC["OpenShift / K8s API"]

    subgraph Step5a["Step 5a: AI Research"]
        GH
        FE
    end

    subgraph Step4_5b["Steps 4, 5b: Jira Sync"]
        AT
        CLI
    end

    subgraph Step6_7["Steps 6-7: Test & Score"]
        K8S
    end

    style AT fill:#4da6ff,stroke:#333,color:#fff
    style GH fill:#4da6ff,stroke:#333,color:#fff
    style FE fill:#4da6ff,stroke:#333,color:#fff
    style K8S fill:#4da6ff,stroke:#333,color:#fff
```

| Server | Package | Used In | Replaces/Augments |
|--------|---------|---------|-------------------|
| Atlassian | `@anthropic/atlassian-mcp-server` | Steps 3-5b | Augments `jira_sync.py` — MCP reads, Python writes |
| GitHub | `@modelcontextprotocol/server-github` | Step 5a | Augments web search with direct repo/issue/PR access |
| Fetch | `@anthropic/mcp-server-fetch` | Step 5a-validate | Augments URL validation with structured content fetching |
| Kubernetes | `kubernetes-mcp-server` | Steps 6-7 | Augments `oc` CLI with direct K8s API queries for pods, deployments, namespaces |
