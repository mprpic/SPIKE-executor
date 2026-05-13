# SPIKE Executor

CLI tool for executing RHOAI SPIKE investigations with human-in-the-loop approval gates.

## Overview

SPIKE (Solution Prototype Investigation & Knowledge Evaluation) investigations are multi-step technical evaluations of open-source projects being considered for integration into Red Hat OpenShift AI (RHOAI). Each investigation requires:

- Jira ticket tracking for the evaluation lifecycle
- Deep research into community health, licensing, architecture, security, and UBI feasibility
- Automated test suites run against OpenShift clusters
- Rubric-based scoring with domain-weighted feasibility assessment
- RFE (Request for Enhancement) document generation

SPIKE Executor automates the scaffolding and orchestration of this 9-step lifecycle while keeping humans in the loop at every decision point. It generates structured artifacts, syncs with Jira, produces AI-enrichable research briefs, generates pytest test suites, calculates feasibility scores, and produces RFE documents compatible with `rfe-creator`.

## Prerequisites

| Requirement | Notes |
|---|---|
| **Git** | Required to clone this repository |
| **Python 3.10+** | Runtime for the CLI tool |
| **Claude Code** | Install via `npm install -g @anthropic-ai/claude-code` |
| **Claude Pro / Max subscription** | Required to use the SPIKE-executor skill in Claude |

## Setup

### 1. Clone the repository

```bash
git clone https://github.com/IKRedHat/SPIKE-executor.git
cd SPIKE-executor
```

### 2. Install the Python package

```bash
python -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
```

Verify the CLI is available:

```bash
spike-executor --help
```

### 3. Install the Claude skill

Claude loads custom skills from `~/.claude/skills/`. You have two options:

**Option A — Symlink (recommended):** Changes you pull from this repo are instantly reflected without re-copying.

```bash
# Create the skills directory if it doesn't already exist
mkdir -p ~/.claude/skills/SPIKE-executor

# Symlink the SKILL.md into your global skills directory
ln -s "$(pwd)/SKILL.md" ~/.claude/skills/SPIKE-executor/SKILL.md
```

**Option B — Copy:** Use this if you want an independent local copy.

```bash
mkdir -p ~/.claude/skills/SPIKE-executor
cp SKILL.md ~/.claude/skills/SPIKE-executor/SKILL.md
```

### 4. Verify the installation

Confirm the skill is visible to Claude:

```bash
ls ~/.claude/skills/SPIKE-executor/
# Expected output:
# SKILL.md
```

### 5. Run a SPIKE investigation

Start Claude Code from the SPIKE-executor directory and invoke the skill with a project name:

```bash
claude
```

Then at the Claude prompt, run:

```
/SPIKE-executor vLLM
```

Claude will guide you through the full 9-step SPIKE lifecycle with approval gates at each phase.

**No argument? No problem.** If you invoke the skill without a project name:

```
/SPIKE-executor
```

Claude will ask you for the project name and any additional context before proceeding.

### 6. Updating the skill

If you used the symlink approach, simply `git pull` — no re-linking required:

```bash
git pull origin master
```

If you used the copy approach, re-run the `cp` command after pulling to overwrite the old copy.

---

## Environment Variables

### Jira Credentials (for Steps 3-5b)

| Variable | Description |
|----------|-------------|
| `JIRA_SERVER` | Jira instance URL (e.g., `https://issues.redhat.com`) |
| `JIRA_USER` | Jira username or email |
| `JIRA_TOKEN` | Jira API token |

Legacy names (`JIRA_URL`, `JIRA_USERNAME`, `JIRA_API_TOKEN`) are also supported.

Credentials are discovered in order: environment variables, `.env` file, `~/.config/jira/config`, `~/.netrc`. If none are found, the CLI prompts interactively.

Use `--skip-jira` to bypass Jira sync steps entirely.

### OpenShift CLI (for Steps 6-7)

```bash
oc login <cluster-url>
oc whoami  # verify login
```

Use `--skip-tests` to bypass test execution and scoring.

### Optional Tools

- **grype** or **trivy** — CVE scanning in security tests
- **podman** — building project-specific UBI container images

## Workflow

The SPIKE lifecycle has 9 steps with explicit approval gates between phases:

| Step | Command | Output Artifact | Gate |
|------|---------|----------------|------|
| 1 | *(interactive)* | Context gathering | — |
| 2 | `generate-plan <project>` | `SPIKE-Plan-<project>.md` | "Approve Plan" |
| 3 | `preview-jira <project>` | `SPIKE-Jira-Preview-<project>.md` | "Create SPIKE Jiras" |
| 4 | `sync-jira <project>` | `Jira-Links-<project>-spike.md` | — |
| 5a | `research <project>` | `Research-Findings-<project>.yaml/.md` | — |
| 5a-val | `validate-research <project>` | `Research-Validation-<project>.md` | — |
| 5a-ext | `extract-ubi-dockerfile <project>` | `Dockerfile.ubi-<project>` | — |
| 5b | `update-jira-tickets <project>` | *(Jira comments)* | "Approve Research" |
| 6a | `generate-test-plan-cmd <project>` | `Test-Plan-<project>.md` | "Approve Test Plan" |
| 6b | `generate-test-suite <project>` | `test_suite_<project>.py` | "Start Execution" |
| 7a | `run-tests <project>` | `Test-Results-<project>.yaml` | — |
| 7b | `calculate-score <project>` | `Feasibility-Report-<project>.md/.yaml` | GO/PIVOT/NO-GO |
| 8a | `generate-rfe <project>` | `RFE-Input-<project>.md` | "Approve RFE" |
| 8b | `approve-rfe <project>` | *(state update)* | — |
| 9 | `complete <project>` | `SPIKE-Summary-<project>.md` | — |

**Skip flags:**
- `--skip-jira` — Skip Steps 3, 4, and 5b (no Jira credentials needed)
- `--skip-tests` — Skip Steps 6-7 (no OpenShift cluster needed)

**Utility commands:**
- `spike-executor status <project>` — Show workflow progress
- `spike-executor resume <project>` — Resume from last saved step

## Scoring

Rubric-based scoring across 4 domains with 14 total checks:

### Score Scale

| Score | Level | Meaning |
|-------|-------|---------|
| 3 | Full Pass | Meets all criteria, production-ready |
| 2 | Partial | Works with minor gaps |
| 1 | Minimal | Significant gaps, feasible with effort |
| 0 | Fail | Fundamental blocker |

### Domain Weights

| Domain | Weight | Checks |
|--------|--------|--------|
| UBI Feasibility | 25 | `ubi_base_image`, `ubi_package_deps`, `ubi_multi_arch`, `ubi_dockerfile` |
| Operator Integration | 20 | `operator_dsc_cr`, `operator_rbac`, `operator_olm` |
| Security & Hardening | 30 | `sec_rootless`, `sec_cve_scan`, `sec_fips_crypto`, `sec_airgap` |
| Hardware & MLOps | 25 | `hw_gpu_alloc`, `hw_prometheus`, `hw_s3_storage` |

**Formula:** `domain_score = (sum_of_check_scores / (num_checks * 3)) * weight`

**Decision bands:**

| Score Range | Decision | Action |
|-------------|----------|--------|
| >= 80 | **GO** | Proceed to RFE |
| 55 - 79 | **PIVOT** | Proceed with caveats or re-evaluate |
| < 55 | **NO-GO** | Investigate failures before proceeding |

**Security gate:** If ANY security check scores 0, the decision cannot be GO regardless of total score.

## Artifacts

All artifacts are written to the `artifacts/` directory using the `<Type>-<project>` naming pattern:

```
artifacts/
  SPIKE-Plan-<project>.md              # 3-phase investigation plan
  SPIKE-Jira-Preview-<project>.md      # Jira structure preview
  SPIKE-Jira-Tickets-<project>.md      # Detailed Jira ticket descriptions
  Jira-Links-<project>-spike.md        # Created ticket keys and URLs
  Research-Findings-<project>.yaml     # Structured research data (9 sections)
  Research-Findings-<project>.md       # Human-readable research report
  Research-Prompt-<project>.md         # AI enrichment research brief
  Research-Validation-<project>.md     # Hallucination detection report
  Dockerfile.ubi-<project>             # Project-specific UBI Dockerfile
  Test-Plan-<project>.md               # Human-readable test plan (4 suites)
  test_suite_<project>.py              # Executable pytest test suite
  Test-Results-<project>.yaml          # Per-check pass/fail results
  Feasibility-Report-<project>.md      # Rubric-based feasibility report
  Feasibility-Report-<project>.yaml    # Machine-readable score breakdown
  RFE-Input-<project>.md               # rfe-creator compatible RFE document
  SPIKE-Summary-<project>.md           # Final summary with artifact inventory
  .spike-state-<project>.json          # Workflow state persistence
```

## Research Sections

The research phase (Step 5a) generates findings across 9 domains:

1. **Community Health** — Stars, governance, maintainers, release cadence, test infrastructure, documentation
2. **License** — SPDX identification, Red Hat compatibility, transitive dependency risks
3. **Architecture** — Kubernetes-native assessment, KServe V2 compatibility, deployment model
4. **Performance** — GPU requirements, resource profiles, benchmark data
5. **UBI Feasibility** — Dockerfile migration steps, package mapping, sample UBI Dockerfile, multi-arch analysis
6. **Operator Integration** — DSC CR mapping, RBAC requirements, OLM packaging
7. **Security** — CVE analysis, rootless execution, FIPS compliance, air-gap readiness
8. **Hardware & MLOps** — GPU Operator compatibility, Prometheus metrics, S3 storage
9. **Model Ecosystem** — Supported formats, model categories, compatible models, quantization, KServe serving runtime

## Architecture

The system is built on 7 Python modules orchestrated through a Typer CLI, using Jinja2 templates for artifact generation and Jira REST API v3 for ticket management.

See [ARCHITECTURE.md](ARCHITECTURE.md) for detailed diagrams covering the workflow, module dependencies, data flow, Jira ticket lifecycle, and scoring pipeline.

## Development

```bash
# Run the full test suite
python -m pytest tests/ -v

# Run a specific test file
python -m pytest tests/test_cli.py -v
```

The test suite has 218 tests across 8 test files, covering all 7 source modules. Tests use `tmp_path` fixtures and mock external dependencies (no real Jira server or OpenShift cluster needed).

### Project Structure

```
src/spike_executor/
  cli.py              # Typer CLI — all 16 commands, credential discovery, formatters
  jira_sync.py        # Jira REST API — markdown-to-ADF, retry, transitions
  plan_generator.py   # Jinja2 template renderer
  scorer.py           # Rubric scoring with security gate
  state.py            # JSON-based workflow persistence
  test_executor.py    # Pytest subprocess runner, JUnit XML parser
  test_generator.py   # Phase 2 parser, pytest suite codegen
templates/            # 15 Jinja2 templates for all artifact types
tests/                # 8 test files (218 tests)
```

## MCP Servers

SPIKE Executor ships with MCP (Model Context Protocol) server configurations in `.mcp.json` that enhance Claude Code's capabilities during SPIKE investigations:

| Server | Package | Purpose | Required Env Vars |
|--------|---------|---------|-------------------|
| **Atlassian** | `@anthropic/atlassian-mcp-server` | Search and read Jira tickets directly | `JIRA_SERVER`, `JIRA_USER`, `JIRA_TOKEN` |
| **GitHub** | `@modelcontextprotocol/server-github` | Access repos, issues, PRs for research | `GITHUB_TOKEN` |
| **Fetch** | `@anthropic/mcp-server-fetch` | Structured web content fetching | *(none)* |
| **Kubernetes** | `kubernetes-mcp-server` | Query pods, deployments, namespaces on OpenShift | `KUBECONFIG` (or active `oc login`) |

MCP servers start automatically when Claude Code detects `.mcp.json`. The Atlassian server reuses the same Jira credentials as the CLI. The Kubernetes server uses your active kubeconfig (from `oc login`) for cluster access during Steps 6-7.

## Hooks

Three hook scripts in `hooks/` run automatically during Claude Code sessions (configured in `.claude/settings.json`):

| Hook | Trigger | Purpose |
|------|---------|---------|
| `backup-artifact.sh` | **PreToolUse** (Write) | Backs up existing artifacts to `artifacts/.backups/` before overwrite |
| `validate-artifact.sh` | **PostToolUse** (Write) | Validates YAML syntax and Markdown table consistency |
| `auto-validate-research.sh` | **PostToolUse** (Write) | Auto-runs `spike-executor validate-research` when Research-Findings YAML is written |

## Contributing

1. Fork the repository
2. Create a feature branch
3. Run `python -m pytest tests/ -v` to ensure all tests pass
4. Submit a pull request

For Claude Code development, see `CLAUDE.md` for project-specific instructions and `SKILL.md` for the interactive SPIKE execution skill definition.

## License

Apache-2.0
