import os
from datetime import date

import typer
import yaml

from spike_executor.plan_generator import render_template
from spike_executor.scorer import (
    calculate_final_score,
    calculate_domain_scores,
    DOMAIN_CHECK_MAP,
    RUBRIC_LEVELS,
    _check_security_gate,
)
from spike_executor.state import load_state, save_state, mark_step_complete, get_next_step, format_status
from spike_executor.test_executor import run_generated_tests
from spike_executor.test_generator import (
    generate_test_script,
    generate_test_plan,
    parse_plan_phase2,
)
from spike_executor.jira_sync import (
    parse_breakdown,
    parse_jira_links,
    build_jira_payloads,
    create_jira_epics,
    update_jira_issue,
    add_labels,
    SPIKE_LABELS,
)

app = typer.Typer(
    name="spike-executor",
    help="SPIKE investigation executor with human-in-the-loop approval gates.",
)

ARTIFACTS = "artifacts"


def _jira_env() -> tuple[str, str, str]:
    """Read Jira credentials from environment.

    Prefers rfe-creator names (JIRA_SERVER, JIRA_USER, JIRA_TOKEN),
    falls back to legacy names (JIRA_URL, JIRA_USERNAME, JIRA_API_TOKEN).
    """
    url = os.environ.get("JIRA_SERVER") or os.environ.get("JIRA_URL", "")
    user = os.environ.get("JIRA_USER") or os.environ.get("JIRA_USERNAME", "")
    token = os.environ.get("JIRA_TOKEN") or os.environ.get("JIRA_API_TOKEN", "")
    return url, user, token


def _epics_for_jira(rich_epics: list[dict]) -> list[dict]:
    """Convert rich epic context (with user_stories) to flat Jira-compatible format."""
    result = []
    for epic in rich_epics:
        tasks = []
        for story in epic.get("user_stories", []):
            desc_parts = [
                "## User Story",
                "",
                f"**As a** {story['role']}, **I need to** {story['action']} **because** {story['reason']}",
                "",
                "---",
                "",
                "## Acceptance Criteria",
                "",
            ]
            desc_parts.extend(f"- [ ] {ac}" for ac in story.get("acceptance_criteria", []))
            if story.get("functional_requirements"):
                desc_parts.extend(["", "---", "", "## Functional Requirements", ""])
                desc_parts.extend(f"- {fr}" for fr in story["functional_requirements"])
            if story.get("non_functional_requirements"):
                desc_parts.extend(["", "## Non-Functional Requirements", ""])
                desc_parts.extend(f"- {nfr}" for nfr in story["non_functional_requirements"])
            tasks.append({
                "name": story["title"],
                "description": "\n".join(desc_parts),
                "labels": epic.get("labels", []),
            })
        desc_parts = []
        if epic.get("problem_statement"):
            desc_parts.append("## Problem Statement")
            desc_parts.append("")
            desc_parts.append(epic["problem_statement"])
        if epic.get("desired_outcome"):
            desc_parts.append("")
            desc_parts.append("---")
            desc_parts.append("")
            desc_parts.append("## Desired Outcome")
            desc_parts.append("")
            desc_parts.append(epic["desired_outcome"])
        if tasks:
            desc_parts.append("")
            desc_parts.append("---")
            desc_parts.append("")
            desc_parts.append("## User Stories")
            desc_parts.append("")
            for i, t in enumerate(tasks, 1):
                action = ""
                for s in epic.get("user_stories", []):
                    if s["title"] == t["name"]:
                        action = f" — {s['action']}"
                        break
                desc_parts.append(f"- {i}. {t['name']}{action}")

        result.append({
            "name": epic["name"],
            "description": "\n".join(desc_parts),
            "labels": epic.get("labels", []),
            "tasks": tasks,
        })
    return result


def _ensure_artifacts():
    os.makedirs(ARTIFACTS, exist_ok=True)


def _build_epic_context(project: str) -> list[dict]:
    """Build the default SPIKE epic/task structure with rich user stories."""
    return [
        {
            "name": f"{project} Community Assessment",
            "problem_statement": (
                f"Red Hat cannot confidently integrate {project} into RHOAI without "
                f"first validating community health, license compatibility, and architectural fit."
            ),
            "desired_outcome": (
                f"A clear understanding of {project}'s community viability, license risks, "
                f"and Kubernetes-native architecture alignment for RHOAI integration."
            ),
            "labels": ["spike", project],
            "user_stories": [
                {
                    "title": "Community health audit",
                    "role": "RHOAI product manager",
                    "action": f"assess {project}'s community health metrics (stars, forks, contributors, issue resolution time)",
                    "reason": "I need to evaluate the long-term viability and support risk of depending on this upstream project",
                    "acceptance_criteria": [
                        "GitHub metrics (stars, forks, contributors) are documented",
                        "Issue resolution cadence is measured (median close time)",
                        "Community health assessment (Healthy/At Risk/Declining) is recorded",
                    ],
                    "functional_requirements": [
                        f"Collect {project} GitHub repository metrics",
                        "Analyze contributor diversity and bus-factor risk",
                    ],
                    "non_functional_requirements": [
                        "Data must be from the upstream canonical repository",
                    ],
                },
                {
                    "title": "Architecture review",
                    "role": "RHOAI platform engineer",
                    "action": f"evaluate {project}'s Kubernetes-native patterns and API compatibility",
                    "reason": "I need to determine if the runtime can integrate with KServe and the RHOAI operator framework",
                    "acceptance_criteria": [
                        "Kubernetes deployment model is documented (Deployment, StatefulSet, Operator)",
                        "API compatibility with KServe V2 protocol is assessed",
                        "Container runtime requirements are identified",
                    ],
                    "functional_requirements": [
                        f"Map {project} deployment architecture to OpenShift patterns",
                        "Identify required CRDs and API surfaces",
                    ],
                    "non_functional_requirements": [
                        "Architecture assessment must cover multi-tenancy implications",
                    ],
                },
                {
                    "title": "License compliance check",
                    "role": "RHOAI legal/compliance reviewer",
                    "action": f"verify {project}'s license is compatible with Red Hat distribution",
                    "reason": "Red Hat cannot ship components with incompatible licenses",
                    "acceptance_criteria": [
                        "License type is identified and documented",
                        "Compatibility with Red Hat distribution is confirmed or flagged",
                        "Transitive dependency licenses are reviewed",
                    ],
                    "functional_requirements": [
                        f"Identify {project}'s primary license",
                        "Scan for license conflicts in dependency tree",
                    ],
                    "non_functional_requirements": [
                        "Must comply with Red Hat legal requirements for OOTB runtimes",
                    ],
                },
            ],
        },
        {
            "name": f"{project} RHOAI Integration",
            "problem_statement": (
                f"There is no validated evidence that {project} can run securely on "
                f"OpenShift with UBI base images, RHOAI operator management, and enterprise hardening."
            ),
            "desired_outcome": (
                f"Verified feasibility of running {project} on RHOAI with UBI images, "
                f"restricted-v2 SCC, FIPS compliance, GPU support, and operator lifecycle management."
            ),
            "labels": ["spike", project],
            "user_stories": [
                {
                    "title": "UBI feasibility analysis",
                    "role": "RHOAI build engineer",
                    "action": f"determine if {project} can be rebuilt on UBI base images",
                    "reason": "all RHOAI components must ship on UBI for support and security compliance",
                    "acceptance_criteria": [
                        "UBI base image tier (ubi-minimal/ubi-micro) is selected",
                        "Package dependency gaps on UBI are identified",
                        "Multi-architecture feasibility (x86_64, aarch64) is assessed",
                        "Dockerfile builds successfully from UBI base",
                    ],
                    "functional_requirements": [
                        f"Analyze {project}'s Dockerfile for UBI compatibility",
                        "Identify missing system packages in UBI repositories",
                    ],
                    "non_functional_requirements": [
                        "Must target UBI 9 (ubi9/ubi-minimal or ubi9/ubi-micro)",
                    ],
                },
                {
                    "title": "Operator integration design",
                    "role": "RHOAI operator developer",
                    "action": f"design {project}'s integration with the RHOAI operator and OLM",
                    "reason": "RHOAI components must be managed through the DataScienceCluster CR and operator lifecycle",
                    "acceptance_criteria": [
                        "DSC component mapping is defined",
                        "RBAC requirements (ServiceAccount, Role, RoleBinding) are documented",
                        "OLM subscription and CatalogSource readiness is verified",
                    ],
                    "functional_requirements": [
                        "Define DSC CR integration point for the new component",
                        "Document required RBAC permissions",
                    ],
                    "non_functional_requirements": [
                        "Must follow namespace-scoped RBAC (no cluster-admin)",
                    ],
                },
                {
                    "title": "Security hardening review",
                    "role": "RHOAI security engineer",
                    "action": f"validate {project} can run under enterprise security constraints",
                    "reason": "RHOAI components must meet restricted-v2 SCC, FIPS, CVE, and air-gap requirements",
                    "acceptance_criteria": [
                        "Runs as non-root under restricted-v2 SCC",
                        "No critical/high CVEs in container image",
                        "FIPS-compatible crypto provider available",
                        "No hardcoded external URLs (air-gap safe)",
                    ],
                    "functional_requirements": [
                        "Run rootless execution test under restricted-v2 SCC",
                        "Scan container image for CVEs",
                        "Verify FIPS OpenSSL provider in container",
                    ],
                    "non_functional_requirements": [
                        "Must pass Red Hat security hardening checklist for OOTB runtimes",
                    ],
                },
                {
                    "title": "Hardware & MLOps synergy",
                    "role": "RHOAI ML platform engineer",
                    "action": f"verify {project}'s GPU support, observability, and storage integration",
                    "reason": "enterprise ML workloads require GPU scheduling, Prometheus metrics, and S3-compatible model storage",
                    "acceptance_criteria": [
                        "GPU allocation via nvidia.com/gpu resource requests works",
                        "Prometheus metrics endpoint is exposed and scrapeable",
                        "S3/MinIO model storage connectivity is validated",
                    ],
                    "functional_requirements": [
                        "Test GPU pod scheduling with NVIDIA GPU Operator",
                        "Verify Prometheus exposition format on metrics endpoint",
                        "Test model loading from S3-compatible storage",
                    ],
                    "non_functional_requirements": [
                        "Metrics must integrate with OpenShift monitoring stack",
                    ],
                },
            ],
        },
    ]


# ── Step 2 ─────────────────────────────────────────────────────────

@app.command()
def generate_plan(project: str = typer.Argument(..., help="Project name")):
    """Step 2: Generate the 3-phase SPIKE investigation plan."""
    context = {
        "project": project,
        "date": str(date.today()),
        "community_url": f"https://github.com/{project}",
        "license_type": "TBD",
        "target_ubi_tier": "ubi9/ubi-minimal",
        "base_images": ["TBD"],
        "operator_name": "TBD",
        "gpu_required": "true",
        "capabilities": [
            "Model serving",
            "Inference optimization",
        ],
        "risks": [
            "Cluster access unavailable during SPIKE window",
            "Dependency version conflicts with UBI packages",
            "GPU node availability limited",
        ],
        "timeline_days": 10,
    }
    output_path = f"{ARTIFACTS}/SPIKE-Plan-{project}.md"
    result = render_template("spike_plan.md.j2", output_path, context)
    typer.echo(f"[{project}] SPIKE plan generated: {result}")
    typer.echo(f"Next step: Review {ARTIFACTS}/SPIKE-Plan-{project}.md, then say 'Approve Plan'")


# ── Step 3 ─────────────────────────────────────────────────────────

@app.command()
def preview_jira(
    project: str = typer.Argument(..., help="Project name"),
    type: str = typer.Option("spike", help="Preview type: spike"),
):
    """Step 3: Generate Jira structure preview without creating tickets."""
    epics = _build_epic_context(project)
    approval_phrase = "Create SPIKE Jiras"
    story_count = sum(len(e.get("user_stories", [])) for e in epics)
    total_issues = len(epics) + story_count
    template_name = "spike_epic_template.md.j2"
    context = {
        "project": project,
        "date": str(date.today()),
        "preview_type": type.upper(),
        "epics": epics,
        "story_count": story_count,
        "total_issues": total_issues,
        "approval_phrase": approval_phrase,
    }
    output_path = f"{ARTIFACTS}/SPIKE-Jira-Preview-{project}.md"

    _ensure_artifacts()
    result = render_template(template_name, output_path, context)
    typer.echo(f"[{project}] Jira structure preview generated: {result}")
    typer.echo(f"[{project}] {len(epics)} epics, {story_count} stories ({total_issues} total)")
    typer.echo(f"Next step: Review {output_path}, then say '{approval_phrase}'")


# ── Step 4 ─────────────────────────────────────────────────────────

@app.command()
def sync_jira(
    project: str = typer.Argument(..., help="Project name"),
    jira_project: str = typer.Option("RHOAIENG", help="Jira project key"),
):
    """Step 4: Create Jira tickets and output structured artifact."""
    jira_url, jira_user, jira_token = _jira_env()

    epics = _epics_for_jira(_build_epic_context(project))
    payloads = build_jira_payloads(epics, jira_project)
    typer.echo(f"[{project}] Syncing {len(payloads)} issues to Jira...")

    if not jira_url:
        typer.echo("Warning: JIRA_SERVER not set. Payloads built but not submitted.", err=True)
        for p in payloads:
            typer.echo(f"  [DRY-RUN] {p['fields'].get('issuetype', {}).get('name', '?')}: {p['fields'].get('summary', '?')}")

        _write_jira_artifact(project, payloads, "https://jira.example.com", dry_run=True)
        typer.echo(f"Next step: Set JIRA_SERVER env vars and re-run, or say 'Start Research'")
        return

    results = create_jira_epics(payloads, jira_url, jira_user, jira_token)

    tickets = []
    for r, p in zip(results, payloads):
        tickets.append({
            "key": r.get("key", "unknown"),
            "type": p["fields"].get("issuetype", {}).get("name", "?"),
            "summary": p["fields"].get("summary", "?"),
            "description": p["fields"].get("description", ""),
            "labels": p["fields"].get("labels", []),
        })

    _write_jira_artifact(project, None, jira_url, tickets=tickets)

    for t in tickets:
        typer.echo(f"  Created: {t['key']} — {t['summary']}")

    typer.echo(f"[{project}] {len(results)} SPIKE issues synced. Say 'Start Research' to proceed")


def _write_jira_artifact(
    project: str,
    payloads: list[dict] | None,
    jira_url: str,
    *,
    tickets: list[dict] | None = None,
    dry_run: bool = False,
):
    """Write a Jira tickets artifact (.md) with ticket details."""
    _ensure_artifacts()

    if dry_run and payloads:
        tickets = []
        for i, p in enumerate(payloads, 1):
            tickets.append({
                "key": f"DRY-RUN-{i}",
                "type": p["fields"].get("issuetype", {}).get("name", "?"),
                "summary": p["fields"].get("summary", "?"),
                "description": p["fields"].get("description", ""),
                "labels": p["fields"].get("labels", []),
            })

    context = {
        "project": project,
        "date": str(date.today()),
        "jira_url": jira_url.rstrip("/"),
        "tickets": tickets or [],
    }

    # Write detailed artifact
    tickets_path = f"{ARTIFACTS}/SPIKE-Jira-Tickets-{project}.md"
    render_template("jira_tickets.md.j2", tickets_path, context)
    typer.echo(f"[{project}] Jira ticket artifact saved: {tickets_path}")

    # Also write the links file (consumed by update_jira_tickets)
    links_context = {
        "project": project,
        "date": str(date.today()),
        "sync_type": "SPIKE (DRY-RUN)" if dry_run else "SPIKE",
        "jira_url": jira_url.rstrip("/"),
        "tickets": tickets or [],
    }
    links_path = f"{ARTIFACTS}/Jira-Links-{project}-spike.md"
    render_template("jira_links.md.j2", links_path, links_context)


# ── Step 5a ────────────────────────────────────────────────────────

@app.command()
def research(project: str = typer.Argument(..., help="Project name")):
    """Step 5a: Generate Research Findings scaffold (YAML + human-readable MD)."""
    context = {
        "project": project,
        "date": str(date.today()),
        "community_url": f"https://github.com/{project}",
        "license_type": "TBD",
        "target_ubi_tier": "ubi9/ubi-minimal",
        "base_images": ["TBD"],
        "gpu_required": "true",
        "capabilities": ["Model serving", "Inference optimization"],
    }

    _ensure_artifacts()
    yaml_path = f"{ARTIFACTS}/Research-Findings-{project}.yaml"
    result = render_template("research_findings.yaml.j2", yaml_path, context)
    typer.echo(f"[{project}] Research findings YAML scaffold generated: {result}")

    md_context = {
        "project": project,
        "date": str(date.today()),
        "community_url": f"https://github.com/{project}",
        "community_health": {
            "stars": "TBD", "forks": "TBD", "contributors": "TBD",
            "open_issues": "TBD", "median_close_time": "TBD",
            "health_assessment": "TBD",
        },
        "license": {"type": "TBD", "compatible": "TBD", "transitive_risks": "None identified"},
        "architecture": {
            "deployment_model": "TBD", "kserve_compatible": "TBD",
            "container_requirements": "TBD", "notes": "TBD",
        },
        "ubi_analysis": {
            "target_ubi_tier": "ubi9/ubi-minimal", "package_gaps": "TBD",
            "multi_arch": "TBD", "dockerfile_status": "TBD",
        },
        "security_analysis": {
            "rootless_feasible": "TBD", "cve_result": "TBD",
            "fips_compatible": "TBD", "airgap_safe": "TBD",
        },
        "hardware": {
            "gpu_support": "TBD", "prometheus_metrics": "TBD",
            "s3_storage": "TBD",
        },
    }
    md_path = f"{ARTIFACTS}/Research-Findings-{project}.md"
    render_template("research_findings.md.j2", md_path, md_context)
    typer.echo(f"[{project}] Research findings MD generated: {md_path}")

    typer.echo(f"Next step: AI or user fills in findings, then say 'Approve Research'")


# ── Step 5b ────────────────────────────────────────────────────────

@app.command()
def update_jira_tickets(project: str = typer.Argument(..., help="Project name")):
    """Step 5b: Push research findings to Jira ticket descriptions."""
    findings_path = f"{ARTIFACTS}/Research-Findings-{project}.yaml"
    links_path = f"{ARTIFACTS}/Jira-Links-{project}-spike.md"

    if not os.path.exists(findings_path):
        typer.echo(f"Error: {findings_path} not found. Run 'spike-executor research' first.", err=True)
        raise typer.Exit(code=1)

    with open(findings_path) as f:
        findings = yaml.safe_load(f) or {}

    jira_url, jira_user, jira_token = _jira_env()

    if not jira_url:
        typer.echo("Warning: JIRA_SERVER not set. Research findings prepared but Jira tickets not updated.", err=True)
        typer.echo(f"Next step: Set JIRA_SERVER env vars and re-run, or say 'Approve Research' to continue")
        return

    if not os.path.exists(links_path):
        typer.echo(f"Warning: {links_path} not found. Cannot determine ticket keys for update.", err=True)
        typer.echo(f"Next step: Say 'Approve Research' to continue without Jira update")
        return

    community = findings.get("community_health", {})
    license_info = findings.get("license", {})
    arch = findings.get("architecture", {})
    perf = findings.get("performance", {})
    ubi = findings.get("ubi_analysis", {})
    operator = findings.get("operator_analysis", {})
    sec = findings.get("security_analysis", {})
    hw = findings.get("hardware_analysis", {})

    summary_lines = [
        f"## Research Findings: {project}",
        "",
        "---",
        "",
        "## Community Health",
        "",
        f"- **Repository:** {community.get('repository_url', 'TBD')}",
        f"- **Stars:** {community.get('stars', 'TBD')}",
        f"- **Forks:** {community.get('forks', 'TBD')}",
        f"- **Contributors:** {community.get('contributors', 'TBD')}",
        f"- **Monthly Commits:** {community.get('monthly_commits', 'TBD')}",
        f"- **Open Issues:** {community.get('open_issues', 'TBD')}",
        f"- **Issue Close Time (days):** {community.get('issue_close_time_days', 'TBD')}",
        f"- **Last Release:** {community.get('last_release', 'TBD')}",
        f"- **Health Assessment:** {community.get('health_assessment', 'TBD')}",
        "",
        "---",
        "",
        "## License",
        "",
        f"- **Type:** {license_info.get('type', 'TBD')}",
        f"- **Compatible:** {license_info.get('compatible', 'TBD')}",
        f"- **Notes:** {license_info.get('notes', 'TBD')}",
        "",
        "---",
        "",
        "## Architecture",
        "",
        f"- **Kubernetes Native:** {arch.get('kubernetes_native', 'TBD')}",
        f"- **API Compatibility:** {arch.get('api_compatibility', 'TBD')}",
        f"- **Deployment Model:** {arch.get('deployment_model', 'TBD')}",
        f"- **Notes:** {arch.get('notes', 'TBD')}",
        "",
        "---",
        "",
        "## Performance",
        "",
        f"- **GPU Required:** {perf.get('gpu_required', 'TBD')}",
        f"- **Resource Profile:** {perf.get('resource_profile', 'TBD')}",
        f"- **Scalability Notes:** {perf.get('scalability_notes', 'TBD')}",
        "",
        "---",
        "",
        "## UBI Feasibility",
        "",
        f"- **Target Tier:** {ubi.get('target_ubi_tier', 'TBD')}",
        f"- **Package Gaps:** {ubi.get('package_gaps', 'TBD')}",
        f"- **Multi-Arch Feasible:** {ubi.get('multi_arch_feasible', 'TBD')}",
        f"- **Dockerfile Complexity:** {ubi.get('dockerfile_complexity', 'TBD')}",
        "",
        "---",
        "",
        "## Operator Analysis",
        "",
        f"- **Has Own Operator:** {operator.get('has_own_operator', 'TBD')}",
        f"- **DSC Mapping Strategy:** {operator.get('dsc_mapping_strategy', 'TBD')}",
        f"- **RBAC Requirements:** {operator.get('rbac_requirements', 'TBD')}",
        f"- **OLM Packaging:** {operator.get('olm_packaging', 'TBD')}",
        "",
        "---",
        "",
        "## Security",
        "",
        f"- **Rootless Feasible:** {sec.get('rootless_feasible', 'TBD')}",
        f"- **Known CVEs:** {sec.get('known_cves', 'TBD')}",
        f"- **FIPS Compatible:** {sec.get('fips_compatible', 'TBD')}",
        f"- **Air-Gap Ready:** {sec.get('airgap_ready', 'TBD')}",
        "",
        "---",
        "",
        "## Hardware & MLOps",
        "",
        f"- **GPU Operator Compatible:** {hw.get('gpu_operator_compatible', 'TBD')}",
        f"- **Prometheus Metrics:** {hw.get('prometheus_metrics', 'TBD')}",
        f"- **S3 Storage Support:** {hw.get('s3_storage_support', 'TBD')}",
    ]
    description_update = "\n".join(summary_lines)

    ticket_keys = parse_jira_links(links_path)

    if not ticket_keys:
        typer.echo(f"[{project}] No real Jira ticket keys found in {links_path} (may be dry-run).")
        typer.echo(f"Next step: Set JIRA_SERVER env vars, re-run sync-jira, then re-run update-jira-tickets")
        return

    typer.echo(f"[{project}] Updating {len(ticket_keys)} Jira tickets with research findings...")

    for key in ticket_keys:
        update_jira_issue(key, {"description": description_update}, jira_url, jira_user, jira_token)
        add_labels(key, [SPIKE_LABELS["auto_updated"]], jira_url, jira_user, jira_token)
        typer.echo(f"  Updated: {key}")

    typer.echo(f"[{project}] {len(ticket_keys)} tickets updated with research findings")
    typer.echo(f"Next step: Say 'Approve Research' to continue")


# ── Step 6 ─────────────────────────────────────────────────────────

@app.command()
def generate_test_plan_cmd(project: str = typer.Argument(..., help="Project name")):
    """Step 6a: Generate the human-readable test plan from enriched Phase 2."""
    plan_path = f"{ARTIFACTS}/SPIKE-Plan-{project}.md"
    if not os.path.exists(plan_path):
        typer.echo(f"Error: {plan_path} not found. Run 'spike-executor generate-plan' first.", err=True)
        raise typer.Exit(code=1)

    _ensure_artifacts()
    plan_result = generate_test_plan(project, ARTIFACTS)
    typer.echo(f"[{project}] Test plan generated: {plan_result}")
    typer.echo(f"Next step: Review {ARTIFACTS}/Test-Plan-{project}.md, then say 'Approve Test Plan'")


@app.command()
def generate_test_suite(project: str = typer.Argument(..., help="Project name")):
    """Step 6b: Generate executable test script from approved test plan."""
    plan_path = f"{ARTIFACTS}/SPIKE-Plan-{project}.md"
    test_plan_path = f"{ARTIFACTS}/Test-Plan-{project}.md"

    if not os.path.exists(plan_path):
        typer.echo(f"Error: {plan_path} not found. Run 'spike-executor generate-plan' first.", err=True)
        raise typer.Exit(code=1)

    if not os.path.exists(test_plan_path):
        typer.echo(f"Error: {test_plan_path} not found. Run 'spike-executor generate-test-plan' first.", err=True)
        raise typer.Exit(code=1)

    phase2 = parse_plan_phase2(plan_path)
    script_path = generate_test_script(phase2, project, ARTIFACTS)
    typer.echo(f"[{project}] Test suite generated: {script_path}")
    typer.echo(f"Next step: Ensure 'oc login' is active, then say 'Start Execution'")


# ── Step 7a ────────────────────────────────────────────────────────

@app.command()
def run_tests(project: str = typer.Argument(..., help="Project name")):
    """Step 7a: Execute generated pytest test suite against OpenShift cluster."""
    script_path = f"{ARTIFACTS}/test_suite_{project}.py"
    if not os.path.exists(script_path):
        typer.echo(f"Error: {script_path} not found. Run 'spike-executor generate-test-suite' first.", err=True)
        raise typer.Exit(code=1)

    typer.echo(f"[{project}] Running cluster tests...")
    try:
        results = run_generated_tests(script_path, project)
    except RuntimeError as exc:
        typer.echo(f"Error: {exc}", err=True)
        raise typer.Exit(code=1)

    _ensure_artifacts()
    results_path = f"{ARTIFACTS}/Test-Results-{project}.yaml"
    with open(results_path, "w") as f:
        yaml.dump(results, f, default_flow_style=False)

    for check, passed in results.items():
        status = "PASS" if passed else "FAIL"
        typer.echo(f"  {check}: [{status}]")

    typer.echo(f"Results saved to {results_path}")
    typer.echo(f"Next step: Run 'spike-executor calculate-score {project}'")


# ── Step 7b ────────────────────────────────────────────────────────

@app.command()
def calculate_score(project: str = typer.Argument(..., help="Project name")):
    """Step 7b: Calculate rubric-based feasibility score from test results."""
    results_path = f"{ARTIFACTS}/Test-Results-{project}.yaml"
    if not os.path.exists(results_path):
        typer.echo(f"Error: {results_path} not found. Run 'spike-executor run-tests' first.", err=True)
        raise typer.Exit(code=1)

    with open(results_path) as f:
        results = yaml.safe_load(f) or {}

    score, decision = calculate_final_score(results)
    domain_scores = calculate_domain_scores(results)

    security_gate = _check_security_gate(domain_scores)

    _ensure_artifacts()

    # Build feasibility report context
    domains_for_report = []
    recommendations = []
    for domain_name, ds in domain_scores.items():
        domain_display = domain_name.replace("_", " ").title()
        domains_for_report.append({
            "name": domain_display,
            "weight": ds["weight"],
            "raw_score": ds["raw_score"],
            "max_score": ds["max_score"],
            "weighted_score": ds["weighted_score"],
            "level": ds["level"],
            "checks": ds["checks"],
        })
        for check in ds["checks"]:
            if check["score"] < 2:
                recommendations.append(
                    f"[{domain_display}] {check['name']}: {check['description']} (score: {check['score']}/3)"
                )

    report_context = {
        "project": project,
        "date": str(date.today()),
        "score": score,
        "decision": decision,
        "domains": domains_for_report,
        "security_gate_triggered": security_gate,
        "recommendations": recommendations,
    }
    report_path = f"{ARTIFACTS}/Feasibility-Report-{project}.md"
    render_template("feasibility_report.md.j2", report_path, report_context)

    # Also save machine-readable YAML
    yaml_report_path = f"{ARTIFACTS}/Feasibility-Report-{project}.yaml"
    yaml_data = {
        "score": score,
        "decision": decision,
        "security_gate_triggered": security_gate,
        "domain_scores": {
            k: {
                "raw_score": v["raw_score"],
                "max_score": v["max_score"],
                "weight": v["weight"],
                "weighted_score": v["weighted_score"],
                "level": v["level"],
            }
            for k, v in domain_scores.items()
        },
        "results": results,
    }
    with open(yaml_report_path, "w") as f:
        yaml.dump(yaml_data, f, default_flow_style=False)

    typer.echo(f"[{project}] Feasibility Score: {score}/100")
    typer.echo(f"[{project}] Decision: {decision}")
    if security_gate:
        typer.echo(f"[{project}] WARNING: Security gate triggered — GO blocked due to critical security failures")

    for d in domains_for_report:
        typer.echo(f"  {d['name']}: {d['weighted_score']}/{d['weight']} pts ({d['level']})")

    typer.echo(f"[{project}] Feasibility report: {report_path}")

    if decision == "GO":
        typer.echo(f"Next step: Say 'Generate RFE' to produce the RFE document")
    elif decision == "PIVOT":
        typer.echo(f"Next step: Review score. Adjust approach and re-run tests, or say 'Generate RFE' to proceed with caveats")
    else:
        typer.echo(f"Next step: SPIKE does not meet feasibility threshold. Investigate failures before proceeding.")


# ── Step 8a ────────────────────────────────────────────────────────

@app.command()
def generate_rfe(project: str = typer.Argument(..., help="Project name")):
    """Step 8a: Generate RFE input document (rfe-creator compatible format)."""
    report_path = f"{ARTIFACTS}/Feasibility-Report-{project}.yaml"
    findings_path = f"{ARTIFACTS}/Research-Findings-{project}.yaml"

    score_data = {}
    if os.path.exists(report_path):
        with open(report_path) as f:
            score_data = yaml.safe_load(f) or {}

    findings = {}
    if os.path.exists(findings_path):
        with open(findings_path) as f:
            findings = yaml.safe_load(f) or {}

    community = findings.get("community_health", {})

    context = {
        "project": project,
        "title": f"{project} RHOAI Platform Enablement",
        "priority": "Normal",
        "size": "L",
        "summary": (
            f"Enable {project} as a fully supported out-of-the-box runtime in Red Hat OpenShift AI, "
            f"allowing users to deploy and manage {project} workloads from the RHOAI dashboard."
        ),
        "problem_statement": (
            f"RHOAI users cannot deploy {project} workloads through the managed platform experience. "
            f"Users must manually configure ServingRuntimes, which is error-prone and unsupported. "
            f"Current workaround requires direct Kubernetes manifests with no lifecycle management."
        ),
        "affected_customers": (
            f"Data scientists and ML engineers using {project} for model serving. "
            f"Platform engineers managing RHOAI deployments who need standardized runtime support."
        ),
        "business_justification": (
            f"SPIKE investigation validated feasibility with a score of "
            f"{score_data.get('score', 'N/A')}/100 ({score_data.get('decision', 'N/A')}). "
            f"Community health: {community.get('health_assessment', 'TBD')}. "
            f"Adding {project} as a fully supported OOTB runtime reduces customer onboarding friction "
            f"and positions RHOAI competitively in the model serving space."
        ),
        "user_scenarios": [
            {
                "role": "data scientist",
                "action": f"deploy {project} models via the RHOAI dashboard",
                "reason": "manually configuring ServingRuntimes is error-prone and unsupported",
            },
            {
                "role": "platform engineer",
                "action": f"manage {project} lifecycle through the RHOAI operator",
                "reason": "manual OLM management creates operational risk",
            },
            {
                "role": "ML engineer",
                "action": f"monitor {project} inference workloads",
                "reason": "I cannot correlate model performance with infrastructure metrics",
            },
        ],
        "acceptance_criteria": [
            f"User can deploy {project} workloads from the RHOAI dashboard",
            f"{project} runs under restricted-v2 SCC (non-root)",
            "All images based on UBI 9",
            "Prometheus metrics exposed to OpenShift monitoring",
            "FIPS compliance validated",
            "Air-gap/disconnected deployment supported",
        ],
        "success_criteria": (
            f"Successful deployment and inference serving of {project} on RHOAI "
            f"with all acceptance criteria met in both connected and disconnected environments."
        ),
        "in_scope": [
            f"{project} as a fully supported OOTB runtime in RHOAI",
            "Dashboard tile and KServe integration",
            "Operator lifecycle management",
        ],
        "out_of_scope": [
            "Custom model compilation backends",
            "Upstream bug fixes or CVE patching",
            f"{project} internal performance optimization",
        ],
        "open_questions": [
            f"Which {project} version to pin for initial OOTB qualification?",
            "GPU node pool requirements for QE testing?",
        ],
    }
    output_path = f"{ARTIFACTS}/RFE-Input-{project}.md"
    result = render_template("rfe_input.md.j2", output_path, context)
    typer.echo(f"[{project}] RFE input document generated: {result}")
    typer.echo(f"Next step: Review {output_path}, then say 'Approve RFE' or 'Revise RFE'")

    mark_step_complete(project, "8a")


# ── Step 8b ────────────────────────────────────────────────────────

@app.command()
def approve_rfe(
    project: str = typer.Argument(..., help="Project name"),
    action: str = typer.Option("save", help="Action: submit (invoke rfe-creator) or save (for later)"),
):
    """Step 8b: RFE approval gate — review, approve, and optionally submit."""
    rfe_path = f"{ARTIFACTS}/RFE-Input-{project}.md"
    if not os.path.exists(rfe_path):
        typer.echo(f"Error: {rfe_path} not found. Run 'spike-executor generate-rfe' first.", err=True)
        raise typer.Exit(code=1)

    report_path = f"{ARTIFACTS}/Feasibility-Report-{project}.yaml"
    score_data = {}
    if os.path.exists(report_path):
        with open(report_path) as f:
            score_data = yaml.safe_load(f) or {}

    state = load_state(project)
    state["rfe_artifact"] = rfe_path
    state["score"] = score_data.get("score")
    state["decision"] = score_data.get("decision")

    if action == "submit":
        typer.echo(f"[{project}] RFE approved for submission.")
        typer.echo(f"RFE artifact: {rfe_path}")
        typer.echo(f"To submit via rfe-creator:")
        typer.echo(f"  1. Copy {rfe_path} to rfe-creator/artifacts/rfe-tasks/")
        typer.echo(f"  2. Run /rfe.create to validate/enhance the RFE")
        typer.echo(f"  3. Run /rfe.review for rubric assessment")
        typer.echo(f"  4. Run /rfe.submit to push to Jira")
        state["rfe_status"] = "approved"
        mark_step_complete(project, "8b")
    else:
        typer.echo(f"[{project}] RFE saved for later review.")
        typer.echo(f"RFE artifact: {rfe_path}")
        typer.echo(f"Resume later: spike-executor resume {project}")
        state["rfe_status"] = "pending_approval"

    save_state(project, state)
    typer.echo(f"Next step: Run 'spike-executor complete {project}' to finalize the SPIKE")


# ── Step 9 ─────────────────────────────────────────────────────────

@app.command()
def complete(project: str = typer.Argument(..., help="Project name")):
    """Step 9: Finalize the SPIKE and generate summary artifact."""
    report_path = f"{ARTIFACTS}/Feasibility-Report-{project}.yaml"
    score_data = {}
    if os.path.exists(report_path):
        with open(report_path) as f:
            score_data = yaml.safe_load(f) or {}

    state = load_state(project)
    score = score_data.get("score", state.get("score", 0))
    decision = score_data.get("decision", state.get("decision", "N/A"))

    domain_scores_raw = score_data.get("domain_scores", {})
    domain_scores_display = {}
    for k, v in domain_scores_raw.items():
        domain_scores_display[k] = {
            "weight": v.get("weight", 0),
            "weighted_score": v.get("weighted_score", 0),
        }

    artifact_checks = [
        ("2", "SPIKE-Plan", f"{ARTIFACTS}/SPIKE-Plan-{project}.md"),
        ("3", "SPIKE-Jira-Preview", f"{ARTIFACTS}/SPIKE-Jira-Preview-{project}.md"),
        ("4", "SPIKE-Jira-Tickets", f"{ARTIFACTS}/SPIKE-Jira-Tickets-{project}.md"),
        ("5a", "Research-Findings (YAML)", f"{ARTIFACTS}/Research-Findings-{project}.yaml"),
        ("5a", "Research-Findings (MD)", f"{ARTIFACTS}/Research-Findings-{project}.md"),
        ("6", "Test-Plan", f"{ARTIFACTS}/Test-Plan-{project}.md"),
        ("7a", "Test-Results", f"{ARTIFACTS}/Test-Results-{project}.yaml"),
        ("7b", "Feasibility-Report", f"{ARTIFACTS}/Feasibility-Report-{project}.md"),
        ("8a", "RFE-Input", f"{ARTIFACTS}/RFE-Input-{project}.md"),
    ]

    artifacts_list = []
    for step, name, path in artifact_checks:
        status = "Present" if os.path.exists(path) else "Missing"
        artifacts_list.append({"step": step, "name": name, "status": status})

    completed_steps_info = []
    for step_id in state.get("completed_steps", []):
        completed_steps_info.append({
            "id": step_id,
            "name": f"Step {step_id}",
            "date": state.get("last_updated", str(date.today())),
        })

    summary_context = {
        "project": project,
        "date": str(date.today()),
        "decision": decision,
        "score": score,
        "domain_scores": domain_scores_display,
        "artifacts": artifacts_list,
        "rfe_status": state.get("rfe_status", "not_started"),
        "rfe_artifact": state.get("rfe_artifact", ""),
        "completed_steps": completed_steps_info,
    }
    summary_path = f"{ARTIFACTS}/SPIKE-Summary-{project}.md"
    render_template("spike_summary.md.j2", summary_path, summary_context)

    mark_step_complete(project, "9")

    typer.echo(f"[{project}] SPIKE investigation complete.")
    typer.echo(f"[{project}] Decision: {decision} (Score: {score}/100)")
    typer.echo(f"[{project}] Summary: {summary_path}")
    typer.echo(f"[{project}] RFE status: {state.get('rfe_status', 'not_started')}")


# ── Workflow state commands ──────────────────────────────────────

@app.command()
def status(project: str = typer.Argument(..., help="Project name")):
    """Show current workflow state and completed steps."""
    state = load_state(project)
    typer.echo(format_status(state))


@app.command()
def resume(project: str = typer.Argument(..., help="Project name")):
    """Resume workflow from the last saved step."""
    next_step = get_next_step(project)
    if next_step is None:
        typer.echo(f"[{project}] All steps completed.")
        return

    state = load_state(project)
    typer.echo(f"[{project}] Resuming from step {next_step}")
    typer.echo(format_status(state))

    step_commands = {
        "2": "generate-plan",
        "3": "preview-jira",
        "4": "sync-jira",
        "5a": "research",
        "5b": "update-jira-tickets",
        "6": "generate-test-suite",
        "7a": "run-tests",
        "7b": "calculate-score",
        "8a": "generate-rfe",
        "8b": "approve-rfe",
        "9": "complete",
    }
    cmd = step_commands.get(next_step)
    if cmd:
        typer.echo(f"Next command: spike-executor {cmd} {project}")
    else:
        typer.echo(f"Next step: Step {next_step} (manual)")
