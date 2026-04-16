import os
from datetime import date

import typer
import yaml

from spike_executor.plan_generator import render_template
from spike_executor.scorer import calculate_final_score
from spike_executor.test_executor import run_cluster_tests
from spike_executor.jira_sync import parse_breakdown, build_jira_payloads, create_jira_epics

app = typer.Typer(
    name="spike-executor",
    help="SPIKE investigation executor with human-in-the-loop approval gates.",
)


@app.command()
def generate_plan(project: str = typer.Argument(..., help="Project name")):
    """Generate the SPIKE investigation plan from template."""
    context = {
        "project": project,
        "date": str(date.today()),
        "hypothesis": f"The {project} workloads can run under restricted-v2 SCC on OpenShift",
        "objectives": [
            "Validate rootless execution under restricted-v2 SCC",
            "Confirm UBI base image compatibility",
            "Test GPU device plugin allocation",
            "Verify license compliance",
        ],
        "risks": [
            "Cluster access may be unavailable during SPIKE window",
            "SCC policy may change between OpenShift versions",
            "GPU node availability is limited",
        ],
        "timeline_days": 10,
    }
    output_path = f"artifacts/spike_plan.md"
    result = render_template("spike_plan.md.j2", output_path, context)
    typer.echo(f"[{project}] SPIKE plan generated: {result}")
    typer.echo("Next step: Review and edit artifacts/spike_plan.md, then run 'spike-executor run-tests'")


@app.command()
def generate_breakdown(project: str = typer.Argument(..., help="Project name")):
    """Generate the Jira epic/task breakdown from template."""
    context = {
        "project": project,
        "date": str(date.today()),
        "epics": [
            {
                "name": f"{project} SCC Migration",
                "description": f"Migrate {project} workloads to restricted-v2 SCC",
                "labels": ["spike", project],
                "tasks": [
                    {"name": "Audit current SCC usage", "description": "Scan deployments for SCC annotations", "labels": ["spike", "audit"]},
                    {"name": "Update deployment manifests", "description": "Enforce restricted-v2 in all manifests", "labels": ["spike", "manifest"]},
                ],
            },
            {
                "name": f"{project} UBI Migration",
                "description": f"Replace community images with UBI for {project}",
                "labels": ["spike", project],
                "tasks": [
                    {"name": "Inventory container images", "description": "List all images across namespaces", "labels": ["spike", "inventory"]},
                ],
            },
        ],
    }
    output_path = f"artifacts/jira_breakdown.md"
    result = render_template("jira_breakdown.md.j2", output_path, context)
    typer.echo(f"[{project}] Jira breakdown generated: {result}")
    typer.echo("Next step: Review artifacts/jira_breakdown.md, then run 'spike-executor generate-rfe'")


@app.command()
def run_tests(project: str = typer.Argument(..., help="Project name")):
    """Execute OpenShift cluster tests (SCC, UBI checks)."""
    typer.echo(f"[{project}] Running cluster tests...")
    try:
        results = run_cluster_tests(project)
    except RuntimeError as exc:
        typer.echo(f"Error: {exc}", err=True)
        raise typer.Exit(code=1)

    os.makedirs("artifacts", exist_ok=True)
    with open("artifacts/test_results.yaml", "w") as f:
        yaml.dump(results, f, default_flow_style=False)

    for check, passed in results.items():
        status = "PASS" if passed else "FAIL"
        typer.echo(f"  {check}: [{status}]")

    typer.echo(f"Results saved to artifacts/test_results.yaml")
    typer.echo("Next step: Run 'spike-executor calculate-score' to evaluate feasibility")


@app.command()
def calculate_score(project: str = typer.Argument(..., help="Project name")):
    """Calculate feasibility score from test results."""
    results_path = "artifacts/test_results.yaml"
    if not os.path.exists(results_path):
        typer.echo("Error: artifacts/test_results.yaml not found. Run 'spike-executor run-tests' first.", err=True)
        raise typer.Exit(code=1)

    with open(results_path) as f:
        results = yaml.safe_load(f) or {}

    score, decision = calculate_final_score(results)

    os.makedirs("artifacts", exist_ok=True)
    with open("artifacts/score_report.yaml", "w") as f:
        yaml.dump({"score": score, "decision": decision, "results": results}, f)

    typer.echo(f"[{project}] Feasibility Score: {score}/100")
    typer.echo(f"[{project}] Decision: {decision}")

    if decision == "GO":
        typer.echo("Next step: Run 'spike-executor generate-breakdown' to create Jira work items")
    elif decision == "PIVOT":
        typer.echo("Next step: Review score, adjust approach, then re-run tests or proceed with caution")
    else:
        typer.echo("Next step: SPIKE does not meet feasibility threshold. Reassess approach or close investigation.")


@app.command()
def generate_rfe(project: str = typer.Argument(..., help="Project name")):
    """Generate the RFE document from template."""
    context = {
        "project": project,
        "date": str(date.today()),
        "title": f"{project} OpenShift Platform Enablement",
        "summary": f"Enable {project} to run on OpenShift with full platform compliance.",
        "business_need": f"The {project} workloads must operate under OpenShift security and compliance constraints to enable production deployment.",
        "customer_impact": f"Customers deploying {project} on OpenShift require UBI-based images, restricted SCC compliance, and FIPS-mode support.",
        "acceptance_criteria": [
            "All containers run under restricted-v2 SCC",
            "All images based on UBI 9 minimal",
            "FIPS mode validated on target cluster",
            "GPU workloads allocate via device plugin (no host access)",
        ],
    }
    output_path = f"artifacts/rfe_document.md"
    result = render_template("rfe_document.md.j2", output_path, context)
    typer.echo(f"[{project}] RFE document generated: {result}")
    typer.echo("Next step: Review artifacts/rfe_document.md, then run 'spike-executor sync-jira'")


@app.command()
def sync_jira(
    project: str = typer.Argument(..., help="Project name"),
    type: str = typer.Option("spike", help="Sync type: spike or impl"),
):
    """Parse breakdown and sync epics/tasks to Jira."""
    breakdown_path = f"artifacts/jira_breakdown.md"
    if not os.path.exists(breakdown_path):
        typer.echo("Error: artifacts/jira_breakdown.md not found. Run 'spike-executor generate-breakdown' first.", err=True)
        raise typer.Exit(code=1)

    jira_url = os.environ.get("JIRA_URL", "")
    jira_user = os.environ.get("JIRA_USERNAME", "")
    jira_token = os.environ.get("JIRA_API_TOKEN", "")

    epics = parse_breakdown(breakdown_path)
    payloads = build_jira_payloads(epics, project.upper())

    typer.echo(f"[{project}] Syncing {len(payloads)} issues to Jira ({type} mode)...")

    if not jira_url:
        typer.echo("Warning: JIRA_URL not set. Payloads built but not submitted.", err=True)
        for p in payloads:
            typer.echo(f"  [DRY-RUN] {p['fields'].get('issuetype', {}).get('name', '?')}: {p['fields'].get('summary', '?')}")
        typer.echo("Next step: Set JIRA_URL, JIRA_USERNAME, JIRA_API_TOKEN and re-run")
        return

    results = create_jira_epics(payloads, jira_url, jira_user, jira_token)
    for r in results:
        typer.echo(f"  Created: {r.get('key', 'unknown')}")

    typer.echo(f"Next step: Complete. {len(results)} issues synced to Jira.")
