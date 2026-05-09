import logging
import netrc
import os
from datetime import date
from pathlib import Path
from urllib.parse import urlparse

import requests
import typer
import yaml

logger = logging.getLogger(__name__)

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
    parse_jira_links_with_summary,
    build_jira_payloads,
    create_jira_epics,
    update_jira_issue,
    add_comment,
    add_labels,
    transition_issue,
    SPIKE_LABELS,
)

app = typer.Typer(
    name="spike-executor",
    help="SPIKE investigation executor with human-in-the-loop approval gates.",
)

ARTIFACTS = "artifacts"

STORY_SECTION_MAP = [
    ("community health", ["community_health"]),
    ("architecture review", ["architecture", "performance"]),
    ("license compliance", ["license"]),
    ("ubi feasibility", ["ubi_analysis"]),
    ("operator integration", ["operator_analysis"]),
    ("security hardening", ["security_analysis"]),
    ("hardware", ["hardware_analysis"]),
    ("model", ["model_ecosystem"]),
]


def _match_sections_for_summary(summary: str) -> list[str]:
    """Return the research section keys relevant to a ticket summary."""
    lowered = summary.lower()
    for keyword, sections in STORY_SECTION_MAP:
        if keyword in lowered:
            return sections
    return []


def _format_community_health(data: dict) -> list[str]:
    lines = [
        "## Community Health",
        "",
        f"- **Repository:** {data.get('repository_url', 'TBD')}",
        f"- **Stars:** {data.get('stars', 'TBD')}",
        f"- **Forks:** {data.get('forks', 'TBD')}",
        f"- **Watchers:** {data.get('watchers', 'TBD')}",
        f"- **Contributors:** {data.get('contributors', 'TBD')}",
        f"- **Open Issues:** {data.get('open_issues', 'TBD')}",
        f"- **Median Issue Close Time (days):** {data.get('median_issue_close_days', 'TBD')}",
        f"- **Health Assessment:** {data.get('health_assessment', 'TBD')}",
    ]
    governance = data.get("governance_model")
    if governance and governance != "TBD":
        lines.append(f"- **Governance Model:** {governance}")
    release = data.get("release_cadence", {})
    if release.get("latest_version", "TBD") != "TBD":
        lines.extend([
            "",
            "### Release Cadence",
            f"- **Latest Version:** {release.get('latest_version', 'TBD')}",
            f"- **Latest Release Date:** {release.get('latest_release_date', 'TBD')}",
            f"- **Total Releases:** {release.get('total_releases', 'TBD')}",
            f"- **Avg Days Between Releases:** {release.get('avg_days_between_releases', 'TBD')}",
            f"- **Assessment:** {release.get('release_cadence_assessment', 'TBD')}",
        ])
    test_infra = data.get("test_infrastructure", {})
    if test_infra.get("ci_system", "TBD") != "TBD":
        lines.extend([
            "",
            "### Test Infrastructure",
            f"- **CI System:** {test_infra.get('ci_system', 'TBD')}",
            f"- **Test Frameworks:** {', '.join(test_infra.get('test_frameworks', ['TBD']))}",
            f"- **Coverage:** {test_infra.get('test_coverage_percentage', 'TBD')}%",
            f"- **Test Types:** {', '.join(test_infra.get('test_types_present', ['TBD']))}",
            f"- **Test Gaps Assessment:** {test_infra.get('test_gaps_assessment', 'TBD')}",
        ])
        critical_areas = test_infra.get("critical_untested_areas", [])
        if critical_areas and critical_areas[0].get("function", "TBD") != "TBD":
            lines.append("")
            lines.append("### Critical Untested Areas")
            for area in critical_areas:
                lines.append(f"- **{area.get('function', '?')}** ({area.get('file_path', '?')}): {area.get('why_critical_for_rhoai', 'TBD')}")
    detail = data.get("health_detail", {})
    if detail.get("finding", "TBD") != "TBD":
        lines.extend([
            "",
            "### Analysis",
            f"- **Finding:** {detail.get('finding', 'TBD')}",
            f"- **Confidence:** {detail.get('confidence', 'TBD')}",
            f"- **Guidance:** {detail.get('guidance', 'TBD')}",
        ])
        for url in detail.get("evidence", []):
            lines.append(f"- **Source:** {url}")
    return lines


def _format_license(data: dict) -> list[str]:
    lines = [
        "## License",
        "",
        f"- **Type:** {data.get('type', 'TBD')}",
        f"- **SPDX Identifier:** {data.get('spdx_identifier', 'TBD')}",
        f"- **Compatible with Red Hat:** {data.get('compatible_with_redhat', data.get('compatible', 'TBD'))}",
        f"- **Transitive Risks:** {data.get('transitive_risks', 'TBD')}",
    ]
    if data.get("license_url", "TBD") != "TBD":
        lines.append(f"- **License URL:** {data['license_url']}")
    detail = data.get("license_detail", {})
    if detail.get("finding", "TBD") != "TBD":
        lines.extend([
            "",
            "### Analysis",
            f"- **Finding:** {detail.get('finding', 'TBD')}",
            f"- **Confidence:** {detail.get('confidence', 'TBD')}",
            f"- **Guidance:** {detail.get('guidance', 'TBD')}",
        ])
        for url in detail.get("evidence", []):
            lines.append(f"- **Source:** {url}")
    return lines


def _format_architecture(data: dict) -> list[str]:
    lines = [
        "## Architecture",
        "",
        f"- **Kubernetes Native:** {data.get('kubernetes_native', 'TBD')}",
        f"- **Deployment Model:** {data.get('deployment_model', 'TBD')}",
        f"- **API Compatibility:** {data.get('api_compatibility', 'TBD')}",
        f"- **Container Architecture:** {data.get('container_architecture', 'TBD')}",
        f"- **Multi-Tenancy:** {data.get('multi_tenancy', 'TBD')}",
    ]
    detail = data.get("architecture_detail", {})
    if detail.get("finding", "TBD") != "TBD":
        lines.extend([
            "",
            "### Analysis",
            f"- **Finding:** {detail.get('finding', 'TBD')}",
            f"- **Confidence:** {detail.get('confidence', 'TBD')}",
            f"- **Guidance:** {detail.get('guidance', 'TBD')}",
        ])
        for url in detail.get("evidence", []):
            lines.append(f"- **Source:** {url}")
    return lines


def _format_performance(data: dict) -> list[str]:
    lines = [
        "## Performance",
        "",
        f"- **GPU Required:** {data.get('gpu_required', 'TBD')}",
        f"- **Resource Profile:** {data.get('resource_profile', 'TBD')}",
        f"- **Benchmark Data:** {data.get('benchmark_data', 'TBD')}",
        f"- **Scalability Notes:** {data.get('scalability_notes', 'TBD')}",
    ]
    detail = data.get("performance_detail", {})
    if detail.get("finding", "TBD") != "TBD":
        lines.extend([
            "",
            "### Analysis",
            f"- **Finding:** {detail.get('finding', 'TBD')}",
            f"- **Confidence:** {detail.get('confidence', 'TBD')}",
            f"- **Guidance:** {detail.get('guidance', 'TBD')}",
        ])
        for url in detail.get("evidence", []):
            lines.append(f"- **Source:** {url}")
    return lines


def _format_ubi_analysis(data: dict) -> list[str]:
    lines = [
        "## UBI Feasibility",
        "",
        f"- **Target Tier:** {data.get('target_ubi_tier', 'TBD')}",
        f"- **Package Gaps:** {data.get('package_gaps', 'TBD')}",
        f"- **Multi-Arch Feasible:** {data.get('multi_arch_feasible', 'TBD')}",
        f"- **Dockerfile Complexity:** {data.get('dockerfile_complexity', 'TBD')}",
    ]

    migration_steps = data.get("dockerfile_migration_steps", [])
    if migration_steps and migration_steps[0].get("action", "TBD") != "TBD":
        lines.extend(["", "### Dockerfile Migration Steps", ""])
        for step in migration_steps:
            lines.append(f"**Step {step.get('step', '?')}:** {step.get('action', 'TBD')}")
            lines.append(f"{step.get('details', '')}")
            lines.append("")

    pkg_mapping = data.get("package_mapping", [])
    if pkg_mapping and pkg_mapping[0].get("apt_package", "TBD") != "TBD":
        lines.extend([
            "### Package Mapping",
            "",
            "| Upstream Package | RPM Equivalent | Available in UBI | Notes |",
            "|-----------------|----------------|------------------|-------|",
        ])
        for pkg in pkg_mapping:
            lines.append(
                f"| {pkg.get('apt_package', 'TBD')} | {pkg.get('rpm_equivalent', 'TBD')} "
                f"| {pkg.get('available_in_ubi', False)} | {pkg.get('notes', '')} |"
            )
        lines.append("")

    sample_df = data.get("sample_dockerfile", "")
    if sample_df and "TBD" not in sample_df[:30]:
        lines.extend(["### Sample UBI Dockerfile", "", "```dockerfile", sample_df.strip(), "```", ""])

    size_est = data.get("image_size_estimate", {})
    if size_est.get("final_estimate", "TBD") != "TBD":
        lines.extend([
            "### Image Size Estimates",
            "",
            "| Layer | Size |",
            "|-------|------|",
            f"| Base (ubi-minimal) | {size_est.get('base_ubi_minimal', 'TBD')} |",
            f"| + Python | {size_est.get('with_python', 'TBD')} |",
            f"| + Dependencies | {size_est.get('with_dependencies', 'TBD')} |",
            f"| **Final Estimate** | **{size_est['final_estimate']}** |",
            "",
        ])

    build_cmds = data.get("build_commands", [])
    if build_cmds and build_cmds[0] != "TBD":
        lines.extend(["### Build Commands", ""])
        for cmd in build_cmds:
            lines.extend([f"```bash", cmd, "```", ""])

    verify_cmds = data.get("verification_commands", [])
    if verify_cmds and verify_cmds[0] != "TBD":
        lines.extend(["### Verification Commands", ""])
        for cmd in verify_cmds:
            lines.extend([f"```bash", cmd, "```", ""])

    blockers = data.get("known_blockers", [])
    if blockers and blockers[0].get("blocker", "TBD") != "TBD":
        lines.extend(["### Known Blockers", ""])
        for b in blockers:
            lines.append(
                f"- **{b.get('blocker', 'TBD')}** ({b.get('severity', 'unknown')}): "
                f"{b.get('workaround', 'No workaround identified')}"
            )
        lines.append("")

    arch = data.get("arch_analysis", {})
    if arch:
        x86 = arch.get("x86_64", {})
        arm = arch.get("aarch64", {})
        if x86.get("notes", "TBD") != "TBD" or arm.get("notes", "TBD") != "TBD":
            lines.extend([
                "### Per-Architecture Analysis",
                "",
                "| Architecture | Feasible | Tested | Notes |",
                "|-------------|----------|--------|-------|",
                f"| x86_64 | {x86.get('feasible', False)} | {x86.get('tested', False)} | {x86.get('notes', 'TBD')} |",
                f"| aarch64 | {arm.get('feasible', False)} | {arm.get('tested', False)} | {arm.get('notes', 'TBD')} |",
                "",
            ])

    detail = data.get("ubi_detail", {})
    if detail.get("finding", "TBD") != "TBD":
        lines.extend([
            "",
            "### Analysis",
            f"- **Finding:** {detail.get('finding', 'TBD')}",
            f"- **Confidence:** {detail.get('confidence', 'TBD')}",
            f"- **Guidance:** {detail.get('guidance', 'TBD')}",
        ])
        for url in detail.get("evidence", []):
            lines.append(f"- **Source:** {url}")
    return lines


def _format_operator_analysis(data: dict) -> list[str]:
    lines = [
        "## Operator Analysis",
        "",
        f"- **Has Own Operator:** {data.get('has_own_operator', 'TBD')}",
        f"- **DSC Mapping Strategy:** {data.get('dsc_mapping_strategy', 'TBD')}",
        f"- **RBAC Requirements:** {data.get('rbac_requirements', 'TBD')}",
        f"- **OLM Packaging:** {data.get('olm_packaging', 'TBD')}",
    ]
    detail = data.get("operator_detail", {})
    if detail.get("finding", "TBD") != "TBD":
        lines.extend([
            "",
            "### Analysis",
            f"- **Finding:** {detail.get('finding', 'TBD')}",
            f"- **Confidence:** {detail.get('confidence', 'TBD')}",
            f"- **Guidance:** {detail.get('guidance', 'TBD')}",
        ])
        for url in detail.get("evidence", []):
            lines.append(f"- **Source:** {url}")
    return lines


def _format_security_analysis(data: dict) -> list[str]:
    lines = [
        "## Security",
        "",
        f"- **Rootless Feasible:** {data.get('rootless_feasible', 'TBD')}",
        f"- **Known CVEs:** {data.get('known_cves', 'TBD')}",
        f"- **FIPS Compatible:** {data.get('fips_compatible', 'TBD')}",
        f"- **Air-Gap Ready:** {data.get('airgap_ready', 'TBD')}",
        f"- **Security Policy Present:** {data.get('security_policy_present', 'TBD')}",
        f"- **SBOM Available:** {data.get('sbom_available', 'TBD')}",
        f"- **Signed Releases:** {data.get('signed_releases', 'TBD')}",
    ]
    for sub_key, label in [
        ("rootless_detail", "Rootless Execution"),
        ("cve_detail", "CVE Analysis"),
        ("fips_detail", "FIPS Compliance"),
        ("airgap_detail", "Air-Gap Readiness"),
    ]:
        detail = data.get(sub_key, {})
        if detail.get("finding", "TBD") != "TBD":
            lines.extend([
                "",
                f"### {label}",
                f"- **Finding:** {detail.get('finding', 'TBD')}",
                f"- **Confidence:** {detail.get('confidence', 'TBD')}",
                f"- **Guidance:** {detail.get('guidance', 'TBD')}",
            ])
            for url in detail.get("evidence", []):
                lines.append(f"- **Source:** {url}")
    return lines


def _format_hardware_analysis(data: dict) -> list[str]:
    lines = [
        "## Hardware & MLOps",
        "",
        f"- **GPU Operator Compatible:** {data.get('gpu_operator_compatible', 'TBD')}",
        f"- **Prometheus Metrics:** {data.get('prometheus_metrics', 'TBD')}",
        f"- **S3 Storage Support:** {data.get('s3_storage_support', 'TBD')}",
    ]
    detail = data.get("hardware_detail", {})
    if detail.get("finding", "TBD") != "TBD":
        lines.extend([
            "",
            "### Analysis",
            f"- **Finding:** {detail.get('finding', 'TBD')}",
            f"- **Confidence:** {detail.get('confidence', 'TBD')}",
            f"- **Guidance:** {detail.get('guidance', 'TBD')}",
        ])
        for url in detail.get("evidence", []):
            lines.append(f"- **Source:** {url}")
    return lines


def _format_model_ecosystem(data: dict) -> list[str]:
    lines = ["## Model Ecosystem", ""]

    # Supported formats
    formats = data.get("supported_formats", [])
    if formats and formats[0].get("format", "TBD") != "TBD":
        lines.extend(["### Supported Model Formats", "",
                       "| Format | Native Support | Notes |",
                       "|--------|---------------|-------|"])
        for fmt in formats:
            lines.append(f"| {fmt.get('format', 'TBD')} | {fmt.get('native_support', False)} | {fmt.get('notes', '')} |")
        lines.append("")

    # Model categories
    categories = data.get("model_categories", [])
    if categories and categories[0].get("category", "TBD") != "TBD":
        lines.extend(["### Model Categories", "",
                       "| Category | Supported | Notes |",
                       "|----------|-----------|-------|"])
        for cat in categories:
            lines.append(f"| {cat.get('category', 'TBD')} | {cat.get('supported', False)} | {cat.get('notes', '')} |")
        lines.append("")

    # Compatible models
    models = data.get("compatible_models", [])
    if models and models[0].get("name", "TBD") != "TBD":
        lines.extend(["### Compatible Open-Source Models", "",
                       "| Model | Format | Verified | Notes |",
                       "|-------|--------|----------|-------|"])
        for m in models:
            lines.append(f"| {m.get('name', 'TBD')} | {m.get('format', 'TBD')} | {m.get('verified', False)} | {m.get('notes', '')} |")
        lines.append("")

    # Model registries
    registries = data.get("model_registries", [])
    if registries and registries[0].get("registry", "TBD") != "TBD":
        lines.extend(["### Model Registry Integration", "",
                       "| Registry | Integration Type | Notes |",
                       "|----------|-----------------|-------|"])
        for reg in registries:
            lines.append(f"| {reg.get('registry', 'TBD')} | {reg.get('integration_type', 'TBD')} | {reg.get('notes', '')} |")
        lines.append("")

    # Model loading
    loading = data.get("model_loading", {})
    if loading.get("mechanism", "TBD") != "TBD":
        lines.extend([
            "### Model Loading", "",
            f"- **Mechanism:** {loading.get('mechanism', 'TBD')}",
            f"- **S3 Support:** {loading.get('supports_s3', False)}",
            f"- **PVC Support:** {loading.get('supports_pvc', False)}",
            f"- **HTTP Download:** {loading.get('supports_http', False)}",
            f"- **Startup Download:** {loading.get('startup_download', False)}",
            f"- **Preload Capable:** {loading.get('preload_capable', False)}",
        ])
        if loading.get("notes", "TBD") != "TBD":
            lines.append(f"- **Notes:** {loading['notes']}")
        lines.append("")

    # Quantization
    quant = data.get("quantization", {})
    if quant.get("supported", False):
        lines.extend(["### Quantization Support", "",
                       "| Method | Supported | Notes |",
                       "|--------|-----------|-------|"])
        for q in quant.get("methods", []):
            lines.append(f"| {q.get('method', 'TBD')} | {q.get('supported', False)} | {q.get('notes', '')} |")
        lines.append("")

    # RHOAI serving
    serving = data.get("rhoai_serving", {})
    if serving.get("kserve_model_format", "TBD") != "TBD":
        lines.extend([
            "### RHOAI Serving Compatibility", "",
            f"- **KServe Model Format:** {serving.get('kserve_model_format', 'TBD')}",
            f"- **Serving Runtime Type:** {serving.get('serving_runtime_type', 'TBD')}",
            f"- **Multi-Model Serving:** {serving.get('multi_model_serving', False)}",
            f"- **ModelMesh Compatible:** {serving.get('model_mesh_compatible', False)}",
        ])
        if serving.get("notes", "TBD") != "TBD":
            lines.append(f"- **Notes:** {serving['notes']}")
        lines.append("")

    # Detail
    detail = data.get("model_ecosystem_detail", {})
    if detail.get("finding", "TBD") != "TBD":
        lines.extend([
            "### Analysis",
            f"- **Finding:** {detail.get('finding', 'TBD')}",
            f"- **Confidence:** {detail.get('confidence', 'TBD')}",
            f"- **Guidance:** {detail.get('guidance', 'TBD')}",
        ])
        for url in detail.get("evidence", []):
            lines.append(f"- **Source:** {url}")
    return lines


_SECTION_FORMATTERS = {
    "community_health": _format_community_health,
    "license": _format_license,
    "architecture": _format_architecture,
    "performance": _format_performance,
    "ubi_analysis": _format_ubi_analysis,
    "operator_analysis": _format_operator_analysis,
    "security_analysis": _format_security_analysis,
    "hardware_analysis": _format_hardware_analysis,
    "model_ecosystem": _format_model_ecosystem,
}


def _build_section_comment(project: str, findings: dict, section_keys: list[str]) -> str:
    """Build a markdown comment from specific research sections."""
    lines = [f"## SPIKE Research Findings: {project}", "", "---"]
    for key in section_keys:
        data = findings.get(key, {})
        formatter = _SECTION_FORMATTERS.get(key)
        if formatter:
            lines.append("")
            lines.extend(formatter(data))
    lines.extend(["", "---", "", f"*Auto-generated by SPIKE-executor for {project}*"])
    return "\n".join(lines)


def _load_dotenv_file() -> tuple[str, str, str]:
    """Parse JIRA_ variables from a .env file in the project root."""
    dotenv_path = Path(".env")
    if not dotenv_path.exists():
        return "", "", ""
    url = user = token = ""
    for line in dotenv_path.read_text().splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        if "=" not in line:
            continue
        key, _, value = line.partition("=")
        key = key.strip()
        value = value.strip().strip("\"'")
        if key in ("JIRA_SERVER", "JIRA_URL"):
            url = url or value
        elif key in ("JIRA_USER", "JIRA_USERNAME"):
            user = user or value
        elif key in ("JIRA_TOKEN", "JIRA_API_TOKEN"):
            token = token or value
    return url, user, token


def _load_jira_config() -> tuple[str, str, str]:
    """Check ~/.config/jira/config and ~/.jira/credentials for Jira settings."""
    for config_path in [
        Path.home() / ".config" / "jira" / "config",
        Path.home() / ".jira" / "credentials",
    ]:
        if not config_path.exists():
            continue
        url = user = token = ""
        for line in config_path.read_text().splitlines():
            line = line.strip()
            if not line or line.startswith("#") or line.startswith("["):
                continue
            if "=" not in line:
                continue
            key, _, value = line.partition("=")
            key = key.strip().lower()
            value = value.strip().strip("\"'")
            if key in ("server", "url"):
                url = url or value
            elif key in ("user", "username", "email"):
                user = user or value
            elif key in ("token", "api_token", "password"):
                token = token or value
        if url and user and token:
            return url, user, token
    return "", "", ""


def _load_netrc_jira(jira_host: str = "") -> tuple[str, str, str]:
    """Check ~/.netrc for Jira credentials matching the host."""
    try:
        nrc = netrc.netrc()
    except (FileNotFoundError, netrc.NetrcParseError):
        return "", "", ""
    hosts_to_try = []
    if jira_host:
        hosts_to_try.append(jira_host)
    hosts_to_try.extend(["issues.redhat.com", "jira.atlassian.com"])
    for host in hosts_to_try:
        auth = nrc.authenticators(host)
        if auth:
            login, _, password = auth
            return f"https://{host}", login or "", password or ""
    return "", "", ""


def _save_to_dotenv(url: str, user: str, token: str) -> None:
    """Write or update JIRA_ variables in a .env file."""
    dotenv_path = Path(".env")
    existing: dict[str, str] = {}
    if dotenv_path.exists():
        for line in dotenv_path.read_text().splitlines():
            stripped = line.strip()
            if not stripped or stripped.startswith("#") or "=" not in stripped:
                continue
            k, _, v = stripped.partition("=")
            existing[k.strip()] = v.strip()
    existing["JIRA_SERVER"] = url
    existing["JIRA_USER"] = user
    existing["JIRA_TOKEN"] = token
    lines = [f"{k}={v}" for k, v in existing.items()]
    dotenv_path.write_text("\n".join(lines) + "\n")
    typer.echo(f"Jira credentials saved to {dotenv_path}")


def _jira_env() -> tuple[str, str, str]:
    """Discover Jira credentials from multiple sources.

    Search order: environment variables → .env file → config files → netrc.
    Prefers rfe-creator names (JIRA_SERVER, JIRA_USER, JIRA_TOKEN),
    falls back to legacy names (JIRA_URL, JIRA_USERNAME, JIRA_API_TOKEN).
    """
    url = os.environ.get("JIRA_SERVER") or os.environ.get("JIRA_URL", "")
    user = os.environ.get("JIRA_USER") or os.environ.get("JIRA_USERNAME", "")
    token = os.environ.get("JIRA_TOKEN") or os.environ.get("JIRA_API_TOKEN", "")
    if url and user and token:
        return url, user, token

    dotenv_url, dotenv_user, dotenv_token = _load_dotenv_file()
    url = url or dotenv_url
    user = user or dotenv_user
    token = token or dotenv_token
    if url and user and token:
        return url, user, token

    config_url, config_user, config_token = _load_jira_config()
    url = url or config_url
    user = user or config_user
    token = token or config_token
    if url and user and token:
        return url, user, token

    parsed_host = urlparse(url).hostname if url else ""
    netrc_url, netrc_user, netrc_token = _load_netrc_jira(parsed_host)
    url = url or netrc_url
    user = user or netrc_user
    token = token or netrc_token

    return url, user, token


def _prompt_jira_credentials() -> tuple[str, str, str]:
    """Interactively prompt for Jira credentials when none are found."""
    typer.echo("\nJira credentials not found in environment, .env, config files, or netrc.")
    if not typer.confirm("Would you like to enter Jira credentials now?", default=True):
        return "", "", ""
    url = typer.prompt("Jira server URL (e.g. https://issues.redhat.com)")
    user = typer.prompt("Jira username (email)")
    token = typer.prompt("Jira API token", hide_input=True)
    if typer.confirm("Save credentials to .env for future use?", default=True):
        _save_to_dotenv(url, user, token)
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

    if not (jira_url and jira_user and jira_token):
        jira_url, jira_user, jira_token = _prompt_jira_credentials()

    epics = _epics_for_jira(_build_epic_context(project))
    payloads = build_jira_payloads(epics, jira_project, username=jira_user)
    typer.echo(f"[{project}] Syncing {len(payloads)} issues to Jira...")

    if not jira_url:
        typer.echo("Running in dry-run mode (no Jira credentials provided).", err=True)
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

    for t in tickets:
        key = t["key"]
        if transition_issue(key, "In Progress", jira_url, jira_user, jira_token):
            typer.echo(f"  Transitioned: {key} → In Progress")
        else:
            typer.echo(f"  Warning: Could not transition {key} to In Progress")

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
    """Step 5a: Generate Research Findings scaffold (YAML + human-readable MD + research prompt)."""
    community_url = f"https://github.com/{project}"
    context = {
        "project": project,
        "date": str(date.today()),
        "community_url": community_url,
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

    _detail_default = {"finding": "TBD", "evidence": [], "guidance": "TBD", "confidence": "low"}
    md_context = {
        "project": project,
        "date": str(date.today()),
        "community_url": community_url,
        "community_health": {
            "stars": "TBD", "forks": "TBD", "watchers": "TBD",
            "contributors": "TBD", "open_issues": "TBD", "closed_issues": "TBD",
            "median_issue_close_days": "TBD", "health_assessment": "TBD",
            "governance_model": "TBD",
            "steering_committee": {"exists": False, "members": [], "charter_url": "TBD"},
            "maintainers": [{"name": "TBD", "github_handle": "TBD", "organization": "TBD", "role": "TBD"}],
            "major_organizations": [{"name": "TBD", "contribution_type": "TBD", "evidence_url": "TBD"}],
            "communication_channels": [{"platform": "TBD", "url": "TBD", "activity_level": "TBD"}],
            "meeting_cadence": {"has_regular_meetings": False, "frequency": "TBD", "meeting_notes_url": "TBD", "calendar_url": "TBD"},
            "release_cadence": {
                "total_releases": "TBD", "latest_version": "TBD", "latest_release_date": "TBD",
                "previous_version": "TBD", "previous_release_date": "TBD",
                "avg_days_between_releases": "TBD", "release_cadence_assessment": "TBD",
                "release_process": "TBD", "changelog_quality": "TBD",
            },
            "pr_review_practices": {
                "required_reviewers": "TBD", "ci_checks_on_pr": [],
                "merge_policy": "TBD", "avg_pr_review_time": "TBD", "pr_quality_assessment": "TBD",
            },
            "dependency_management": {"tool": "TBD", "auto_update_enabled": False, "pinned_versions": False},
            "test_infrastructure": {
                "ci_system": "TBD", "ci_config_url": "TBD", "test_frameworks": [],
                "test_coverage_percentage": "TBD", "coverage_tool": "TBD", "coverage_report_url": "TBD",
                "test_types_present": [], "test_execution_time": "TBD", "flaky_test_assessment": "TBD",
                "critical_untested_areas": [{"function": "TBD", "file_path": "TBD", "why_critical_for_rhoai": "TBD"}],
                "test_gaps_assessment": "TBD",
            },
            "documentation": {
                "readme_quality": "TBD", "api_docs_present": False, "api_docs_url": "TBD",
                "contributing_guide": False, "contributing_url": "TBD",
                "architecture_docs": False, "architecture_docs_url": "TBD",
            },
            "health_detail": dict(_detail_default),
        },
        "license": {
            "type": "TBD", "spdx_identifier": "TBD", "license_url": "TBD",
            "compatible_with_redhat": "TBD", "transitive_risks": "None identified",
            "export_control_risk": False,
            "license_detail": dict(_detail_default),
        },
        "architecture": {
            "kubernetes_native": "TBD", "deployment_model": "TBD",
            "api_compatibility": "TBD", "container_architecture": "TBD",
            "state_management": "TBD", "multi_tenancy": "TBD", "extension_points": "TBD",
            "architecture_detail": dict(_detail_default),
        },
        "performance": {
            "gpu_required": "TBD", "resource_profile": "TBD",
            "benchmark_data": "TBD", "scalability_notes": "TBD",
            "performance_detail": dict(_detail_default),
        },
        "ubi_analysis": {
            "target_ubi_tier": "ubi9/ubi-minimal", "package_gaps": "TBD",
            "multi_arch_feasible": "TBD", "dockerfile_complexity": "TBD",
            "dockerfile_migration_steps": [{"step": 1, "action": "TBD", "details": "TBD"}],
            "package_mapping": [{"apt_package": "TBD", "rpm_equivalent": "TBD", "available_in_ubi": False, "notes": "TBD"}],
            "sample_dockerfile": "# TBD",
            "image_size_estimate": {"base_ubi_minimal": "TBD", "with_python": "TBD", "with_dependencies": "TBD", "final_estimate": "TBD"},
            "build_commands": ["TBD"],
            "verification_commands": ["TBD"],
            "known_blockers": [{"blocker": "TBD", "severity": "TBD", "workaround": "TBD"}],
            "arch_analysis": {
                "x86_64": {"feasible": False, "notes": "TBD", "tested": False},
                "aarch64": {"feasible": False, "notes": "TBD", "tested": False},
            },
            "ubi_detail": dict(_detail_default),
        },
        "operator_analysis": {
            "has_own_operator": "TBD", "dsc_mapping_strategy": "TBD",
            "rbac_requirements": "TBD", "olm_packaging": "TBD",
            "operator_detail": dict(_detail_default),
        },
        "security_analysis": {
            "rootless_feasible": "TBD", "known_cves": [], "fips_compatible": "TBD",
            "airgap_ready": "TBD", "security_policy_present": "TBD",
            "security_policy_url": "TBD", "sbom_available": "TBD",
            "signed_releases": "TBD", "vulnerability_disclosure": "TBD",
            "rootless_detail": dict(_detail_default), "cve_detail": dict(_detail_default),
            "fips_detail": dict(_detail_default), "airgap_detail": dict(_detail_default),
        },
        "hardware_analysis": {
            "gpu_operator_compatible": "TBD", "prometheus_metrics": "TBD",
            "s3_storage_support": "TBD",
            "hardware_detail": dict(_detail_default),
        },
        "model_ecosystem": {
            "supported_formats": [{"format": "TBD", "native_support": False, "notes": "TBD"}],
            "model_categories": [{"category": "TBD", "supported": False, "notes": "TBD"}],
            "compatible_models": [{"name": "TBD", "format": "TBD", "verified": False, "notes": "TBD"}],
            "model_registries": [{"registry": "TBD", "integration_type": "TBD", "notes": "TBD"}],
            "model_loading": {
                "mechanism": "TBD", "supports_s3": False, "supports_pvc": False,
                "supports_http": False, "startup_download": False, "preload_capable": False,
                "notes": "TBD",
            },
            "quantization": {"supported": False, "methods": [{"method": "TBD", "supported": False, "notes": "TBD"}]},
            "rhoai_serving": {
                "kserve_model_format": "TBD", "serving_runtime_type": "TBD",
                "multi_model_serving": False, "model_mesh_compatible": False, "notes": "TBD",
            },
            "model_ecosystem_detail": dict(_detail_default),
        },
    }
    md_path = f"{ARTIFACTS}/Research-Findings-{project}.md"
    render_template("research_findings.md.j2", md_path, md_context)
    typer.echo(f"[{project}] Research findings MD generated: {md_path}")

    prompt_context = {"project": project, "community_url": community_url}
    prompt_path = f"{ARTIFACTS}/Research-Prompt-{project}.md"
    render_template("research_prompt.md.j2", prompt_path, prompt_context)
    typer.echo(f"[{project}] Research prompt generated: {prompt_path}")

    typer.echo(f"Next step: AI or user fills in findings, then say 'Approve Research'")


# ── Step 5b ────────────────────────────────────────────────────────

@app.command()
def update_jira_tickets(project: str = typer.Argument(..., help="Project name")):
    """Step 5b: Push research findings as targeted comments to Jira tickets."""
    findings_path = f"{ARTIFACTS}/Research-Findings-{project}.yaml"
    links_path = f"{ARTIFACTS}/Jira-Links-{project}-spike.md"

    if not os.path.exists(findings_path):
        typer.echo(f"Error: {findings_path} not found. Run 'spike-executor research' first.", err=True)
        raise typer.Exit(code=1)

    with open(findings_path) as f:
        findings = yaml.safe_load(f) or {}

    jira_url, jira_user, jira_token = _jira_env()

    if not (jira_url and jira_user and jira_token):
        jira_url, jira_user, jira_token = _prompt_jira_credentials()

    if not jira_url:
        typer.echo("No Jira credentials provided. Research findings prepared but Jira tickets not updated.", err=True)
        typer.echo(f"Next step: Say 'Approve Research' to continue without Jira update")
        return

    if not os.path.exists(links_path):
        typer.echo(f"Warning: {links_path} not found. Cannot determine ticket keys for update.", err=True)
        typer.echo(f"Next step: Say 'Approve Research' to continue without Jira update")
        return

    ticket_info = parse_jira_links_with_summary(links_path)

    if not ticket_info:
        typer.echo(f"[{project}] No real Jira ticket keys found in {links_path} (may be dry-run).")
        typer.echo(f"Next step: Set JIRA_SERVER env vars, re-run sync-jira, then re-run update-jira-tickets")
        return

    typer.echo(f"[{project}] Updating Jira tickets with targeted research findings...")

    updated_count = 0
    for ticket in ticket_info:
        key = ticket["key"]
        summary = ticket["summary"]
        section_keys = _match_sections_for_summary(summary)

        if not section_keys:
            typer.echo(f"  Skipped: {key} ({summary}) — no matching research section")
            continue

        comment_md = _build_section_comment(project, findings, section_keys)
        add_comment(key, comment_md, jira_url, jira_user, jira_token)
        add_labels(key, [SPIKE_LABELS["auto_updated"]], jira_url, jira_user, jira_token)
        typer.echo(f"  Commented: {key} ({summary}) <- {', '.join(section_keys)}")
        updated_count += 1

    transitioned_count = 0
    for ticket in ticket_info:
        key = ticket["key"]
        if transition_issue(key, "Review", jira_url, jira_user, jira_token):
            typer.echo(f"  Transitioned: {key} → Review")
            transitioned_count += 1

    typer.echo(f"[{project}] {updated_count} tickets updated, {transitioned_count} transitioned to Review")
    typer.echo(f"Next step: Say 'Approve Research' to continue")


# ── Step 5c: Validate Research ────────────────────────────────────

def _collect_urls_from_dict(d: dict | list, urls: list[str] | None = None) -> list[str]:
    """Recursively collect all URL strings from a nested dict/list."""
    if urls is None:
        urls = []
    if isinstance(d, dict):
        for k, v in d.items():
            if k == "evidence" and isinstance(v, list):
                urls.extend(u for u in v if isinstance(u, str) and u.startswith("http"))
            elif isinstance(v, str) and v.startswith("http"):
                urls.append(v)
            elif isinstance(v, (dict, list)):
                _collect_urls_from_dict(v, urls)
    elif isinstance(d, list):
        for item in d:
            if isinstance(item, str) and item.startswith("http"):
                urls.append(item)
            elif isinstance(item, (dict, list)):
                _collect_urls_from_dict(item, urls)
    return urls


def _count_tbd(d: dict | list, total: int = 0, tbd: int = 0) -> tuple[int, int]:
    """Count total string values and how many are 'TBD'."""
    if isinstance(d, dict):
        for v in d.values():
            if isinstance(v, str):
                total += 1
                if v == "TBD":
                    tbd += 1
            elif isinstance(v, (dict, list)):
                total, tbd = _count_tbd(v, total, tbd)
    elif isinstance(d, list):
        for item in d:
            if isinstance(item, str):
                total += 1
                if item == "TBD":
                    tbd += 1
            elif isinstance(item, (dict, list)):
                total, tbd = _count_tbd(item, total, tbd)
    return total, tbd


@app.command()
def validate_research(project: str = typer.Argument(..., help="Project name")):
    """Validate research findings for hallucination indicators."""
    findings_path = f"{ARTIFACTS}/Research-Findings-{project}.yaml"
    if not os.path.exists(findings_path):
        typer.echo(f"Error: {findings_path} not found.", err=True)
        raise typer.Exit(code=1)

    with open(findings_path) as f:
        findings = yaml.safe_load(f) or {}

    report_lines = [
        f"# Research Validation Report: {project}",
        f"**Date:** {date.today()}",
        "",
        "---",
        "",
    ]
    issues_found = 0

    # 1. URL reachability
    report_lines.append("## 1. URL Reachability")
    report_lines.append("")
    urls = list(set(_collect_urls_from_dict(findings)))
    unreachable = []
    for url in urls:
        try:
            resp = requests.head(url, timeout=10, allow_redirects=True)
            if resp.status_code >= 400:
                unreachable.append((url, f"HTTP {resp.status_code}"))
        except requests.RequestException as e:
            unreachable.append((url, str(e)[:80]))
    if unreachable:
        report_lines.append(f"**WARN:** {len(unreachable)} of {len(urls)} URLs unreachable:")
        for url, reason in unreachable:
            report_lines.append(f"- {url} — {reason}")
        issues_found += len(unreachable)
    else:
        report_lines.append(f"**PASS:** All {len(urls)} URLs reachable.")
    report_lines.append("")

    # 2. Evidence-backed claims
    report_lines.append("## 2. Evidence-Backed Claims")
    report_lines.append("")
    detail_keys = [k for k in findings if k.endswith("_detail")] + [
        f"{section}.{k}"
        for section in findings
        if isinstance(findings.get(section), dict)
        for k in findings[section]
        if k.endswith("_detail")
    ]
    missing_evidence = []
    for section_name, section_data in findings.items():
        if not isinstance(section_data, dict):
            continue
        for key, value in section_data.items():
            if not key.endswith("_detail") or not isinstance(value, dict):
                continue
            if value.get("confidence") == "high" and not value.get("evidence"):
                missing_evidence.append(f"{section_name}.{key}")
    if missing_evidence:
        report_lines.append(f"**WARN:** {len(missing_evidence)} high-confidence claims with no evidence:")
        for item in missing_evidence:
            report_lines.append(f"- {item}")
        issues_found += len(missing_evidence)
    else:
        report_lines.append("**PASS:** All high-confidence claims have evidence URLs.")
    report_lines.append("")

    # 3. TBD audit
    report_lines.append("## 3. TBD Audit")
    report_lines.append("")
    total_fields, tbd_count = _count_tbd(findings)
    if total_fields > 0:
        pct = (tbd_count / total_fields) * 100
        status = "WARN" if pct > 10 else "PASS"
        report_lines.append(f"**{status}:** {tbd_count} of {total_fields} string fields ({pct:.1f}%) still 'TBD'.")
        if pct > 10:
            issues_found += 1
    else:
        report_lines.append("**PASS:** No string fields found.")
    report_lines.append("")

    # 4. GitHub metrics cross-reference
    report_lines.append("## 4. GitHub Metrics Cross-Reference")
    report_lines.append("")
    community = findings.get("community_health", {})
    repo_url = community.get("repository_url", "")
    if repo_url and "github.com" in repo_url:
        parts = repo_url.rstrip("/").split("/")
        if len(parts) >= 2:
            owner_repo = f"{parts[-2]}/{parts[-1]}"
            try:
                api_resp = requests.get(
                    f"https://api.github.com/repos/{owner_repo}",
                    timeout=10,
                    headers={"Accept": "application/vnd.github.v3+json"},
                )
                if api_resp.status_code == 200:
                    gh_data = api_resp.json()
                    checks = [
                        ("stars", community.get("stars", 0), gh_data.get("stargazers_count", 0)),
                        ("forks", community.get("forks", 0), gh_data.get("forks_count", 0)),
                        ("open_issues", community.get("open_issues", 0), gh_data.get("open_issues_count", 0)),
                    ]
                    discrepancies = []
                    for metric, research_val, gh_val in checks:
                        try:
                            r_val = int(str(research_val).replace(",", "").replace("~", ""))
                            if gh_val > 0 and abs(r_val - gh_val) / gh_val > 0.2:
                                discrepancies.append(f"{metric}: research={r_val}, GitHub={gh_val}")
                        except (ValueError, TypeError):
                            pass
                    if discrepancies:
                        report_lines.append(f"**WARN:** {len(discrepancies)} metric discrepancies (>20% deviation):")
                        for d in discrepancies:
                            report_lines.append(f"- {d}")
                        issues_found += len(discrepancies)
                    else:
                        report_lines.append("**PASS:** GitHub metrics within 20% tolerance.")
                else:
                    report_lines.append(f"**SKIP:** GitHub API returned {api_resp.status_code}.")
            except requests.RequestException as e:
                report_lines.append(f"**SKIP:** Could not reach GitHub API: {e}")
        else:
            report_lines.append("**SKIP:** Could not parse owner/repo from URL.")
    else:
        report_lines.append("**SKIP:** No GitHub repository URL found in findings.")
    report_lines.append("")

    # 5. SPDX license validation
    report_lines.append("## 5. Format Validation")
    report_lines.append("")
    license_data = findings.get("license", {})
    spdx = license_data.get("spdx_identifier", "TBD")
    known_spdx = {
        "Apache-2.0", "MIT", "BSD-2-Clause", "BSD-3-Clause",
        "GPL-2.0-only", "GPL-3.0-only", "LGPL-2.1-only", "LGPL-3.0-only",
        "AGPL-3.0-only", "MPL-2.0", "ISC", "Unlicense", "SSPL-1.0",
    }
    if spdx != "TBD" and spdx not in known_spdx:
        report_lines.append(f"**WARN:** SPDX identifier '{spdx}' not in common SPDX list.")
        issues_found += 1
    elif spdx == "TBD":
        report_lines.append("**WARN:** SPDX identifier still TBD.")
        issues_found += 1
    else:
        report_lines.append(f"**PASS:** SPDX identifier '{spdx}' is valid.")
    report_lines.append("")

    # Summary
    report_lines.extend([
        "---",
        "",
        "## Summary",
        "",
        f"**Total issues found:** {issues_found}",
        f"**Verdict:** {'PASS — no significant issues' if issues_found == 0 else 'REVIEW NEEDED — see issues above'}",
    ])

    _ensure_artifacts()
    report_path = f"{ARTIFACTS}/Research-Validation-{project}.md"
    Path(report_path).write_text("\n".join(report_lines) + "\n")
    typer.echo(f"[{project}] Validation report: {report_path}")
    typer.echo(f"[{project}] Issues found: {issues_found}")
    if issues_found > 0:
        typer.echo("Review and fix flagged issues before proceeding.")
    else:
        typer.echo("All validation checks passed.")


# ── Step 5d: Extract UBI Dockerfile ──────────────────────────────

@app.command()
def extract_ubi_dockerfile(project: str = typer.Argument(..., help="Project name")):
    """Extract sample UBI Dockerfile from research findings for test suite use."""
    findings_path = f"{ARTIFACTS}/Research-Findings-{project}.yaml"
    if not os.path.exists(findings_path):
        typer.echo(f"Error: {findings_path} not found.", err=True)
        raise typer.Exit(code=1)

    with open(findings_path) as f:
        findings = yaml.safe_load(f) or {}

    ubi = findings.get("ubi_analysis", {})
    sample_df = ubi.get("sample_dockerfile", "")

    if not sample_df or "TBD" in sample_df[:30]:
        typer.echo(f"[{project}] No sample Dockerfile found in research findings. Skipping extraction.")
        return

    _ensure_artifacts()
    dockerfile_path = f"{ARTIFACTS}/Dockerfile.ubi-{project}"
    Path(dockerfile_path).write_text(sample_df)
    typer.echo(f"[{project}] UBI Dockerfile extracted: {dockerfile_path}")
    typer.echo(f"This Dockerfile will be used by the test suite for project-specific image builds.")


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

    ubi_dockerfile = f"{ARTIFACTS}/Dockerfile.ubi-{project}"
    dockerfile_path = ubi_dockerfile if os.path.exists(ubi_dockerfile) else None
    if dockerfile_path:
        typer.echo(f"[{project}] Using project-specific UBI Dockerfile: {dockerfile_path}")
    else:
        typer.echo(f"[{project}] No project UBI Dockerfile found, using default ubi9/ubi-minimal")

    script_path = generate_test_script(phase2, project, ARTIFACTS, ubi_dockerfile_path=dockerfile_path)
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
