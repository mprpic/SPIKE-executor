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
    estimate_from_research,
    DOMAIN_CHECK_MAP,
    DOMAIN_WEIGHTS,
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
    resolve_user_field,
    SPIKE_LABELS,
)

app = typer.Typer(
    name="spike-executor",
    help="SPIKE investigation executor with human-in-the-loop approval gates.",
)

ARTIFACTS = "artifacts"
_KB_PATH = Path(__file__).resolve().parent.parent.parent / "knowledge" / "rhoai_knowledge_base.yaml"


def _load_rhoai_kb(path: Path | None = None) -> dict:
    """Load the RHOAI knowledge base YAML. Returns empty dict on missing file."""
    p = path or _KB_PATH
    if not p.exists():
        logger.warning("RHOAI knowledge base not found at %s", p)
        return {}
    with open(p) as f:
        return yaml.safe_load(f) or {}


STORY_SECTION_MAP = [
    ("community health", ["community_health"]),
    ("architecture review", ["architecture", "performance"]),
    ("license compliance", ["license"]),
    ("ubi feasibility", ["ubi_analysis"]),
    ("operator integration", ["operator_analysis"]),
    ("security hardening", ["security_analysis"]),
    ("hardware", ["hardware_analysis"]),
    ("model", ["model_ecosystem"]),
    ("ecosystem", ["ecosystem_intelligence"]),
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
        f"- **Closed Issues:** {data.get('closed_issues', 'TBD')}",
        f"- **Median Issue Close Time (days):** {data.get('median_issue_close_days', 'TBD')}",
        f"- **Health Assessment:** {data.get('health_assessment', 'TBD')}",
    ]
    governance = data.get("governance_model")
    if governance and governance != "TBD":
        lines.append(f"- **Governance Model:** {governance}")

    steering = data.get("steering_committee", {})
    if steering.get("exists"):
        lines.extend(["", "### Steering Committee"])
        charter = steering.get("charter_url", "TBD")
        if charter and charter != "TBD":
            lines.append(f"- **Charter:** {charter}")
        for member in steering.get("members", []):
            lines.append(
                f"- {member.get('name', '?')} ({member.get('org', '?')}) — {member.get('role', '?')}"
            )

    maintainers = data.get("maintainers", [])
    if maintainers and maintainers[0].get("name", "TBD") != "TBD":
        lines.extend([
            "", "### Maintainers", "",
            "| Name | GitHub | Organization | Role |",
            "|------|--------|-------------|------|",
        ])
        for m in maintainers:
            lines.append(
                f"| {m.get('name', 'TBD')} | {m.get('github_handle', 'TBD')} "
                f"| {m.get('organization', 'TBD')} | {m.get('role', 'TBD')} |"
            )

    orgs = data.get("major_organizations", [])
    if orgs and orgs[0].get("name", "TBD") != "TBD":
        lines.extend([
            "", "### Major Contributing Organizations", "",
            "| Organization | Contribution Type | Evidence |",
            "|-------------|-------------------|----------|",
        ])
        for org in orgs:
            lines.append(
                f"| {org.get('name', 'TBD')} | {org.get('contribution_type', 'TBD')} "
                f"| {org.get('evidence_url', 'TBD')} |"
            )

    channels = data.get("communication_channels", [])
    if channels and channels[0].get("platform", "TBD") != "TBD":
        lines.extend([
            "", "### Communication Channels", "",
            "| Platform | URL | Activity Level |",
            "|----------|-----|---------------|",
        ])
        for ch in channels:
            lines.append(
                f"| {ch.get('platform', 'TBD')} | {ch.get('url', 'TBD')} "
                f"| {ch.get('activity_level', 'TBD')} |"
            )

    meeting = data.get("meeting_cadence", {})
    if meeting.get("has_regular_meetings"):
        lines.extend([
            "", "### Meeting Cadence",
            f"- **Frequency:** {meeting.get('frequency', 'TBD')}",
        ])
        if meeting.get("meeting_notes_url", "TBD") != "TBD":
            lines.append(f"- **Meeting Notes:** {meeting['meeting_notes_url']}")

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
        if release.get("previous_version", "TBD") != "TBD":
            lines.append(f"- **Previous Version:** {release['previous_version']}")
            lines.append(f"- **Previous Release Date:** {release.get('previous_release_date', 'TBD')}")
        if release.get("release_process", "TBD") != "TBD":
            lines.append(f"- **Release Process:** {release['release_process']}")
        if release.get("changelog_quality", "TBD") != "TBD":
            lines.append(f"- **Changelog Quality:** {release['changelog_quality']}")

    pr = data.get("pr_review_practices", {})
    if pr.get("pr_quality_assessment", "TBD") != "TBD":
        lines.extend([
            "", "### PR & Code Quality",
            f"- **Required Reviewers:** {pr.get('required_reviewers', 'TBD')}",
            f"- **Merge Policy:** {pr.get('merge_policy', 'TBD')}",
            f"- **Avg Review Time:** {pr.get('avg_pr_review_time', 'TBD')}",
            f"- **PR Quality:** {pr.get('pr_quality_assessment', 'TBD')}",
        ])
        ci_checks = pr.get("ci_checks_on_pr", [])
        if ci_checks:
            lines.append(f"- **CI Checks on PR:** {', '.join(ci_checks)}")

    dep = data.get("dependency_management", {})
    if dep.get("tool", "TBD") != "TBD":
        lines.extend([
            "", "### Dependency Management",
            f"- **Tool:** {dep['tool']}",
            f"- **Auto-Update:** {dep.get('auto_update_enabled', False)}",
            f"- **Pinned Versions:** {dep.get('pinned_versions', False)}",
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
        if test_infra.get("ci_config_url", "TBD") != "TBD":
            lines.append(f"- **CI Config:** {test_infra['ci_config_url']}")
        if test_infra.get("test_execution_time", "TBD") != "TBD":
            lines.append(f"- **Test Execution Time:** {test_infra['test_execution_time']}")
        if test_infra.get("flaky_test_assessment", "TBD") != "TBD":
            lines.append(f"- **Flaky Tests:** {test_infra['flaky_test_assessment']}")
        critical_areas = test_infra.get("critical_untested_areas", [])
        if critical_areas and critical_areas[0].get("function", "TBD") != "TBD":
            lines.append("")
            lines.append("### Critical Untested Areas")
            for area in critical_areas:
                lines.append(f"- **{area.get('function', '?')}** ({area.get('file_path', '?')}): {area.get('why_critical_for_rhoai', 'TBD')}")

    derived = test_infra.get("derived_coverage", {}) if test_infra else {}
    if derived.get("test_to_source_ratio", "TBD") != "TBD":
        lines.extend([
            "", "### LLM-Derived Coverage Analysis",
            f"- **Test-to-Source Ratio:** {derived.get('test_to_source_ratio', 'TBD')}",
            f"- **Total Test Files:** {derived.get('total_test_files', 0)}",
            f"- **Total Source Files:** {derived.get('total_source_files', 0)}",
            f"- **Total Test Functions:** {derived.get('total_test_functions', 0)}",
            f"- **Estimated Coverage:** {derived.get('estimated_coverage', 'TBD')}",
        ])
        per_mod = derived.get("per_module_coverage", [])
        if per_mod and per_mod[0].get("module", "TBD") != "TBD":
            lines.extend([
                "", "#### Per-Module Coverage", "",
                "| Module | Source Files | Test Files | Assessment |",
                "|--------|-------------|------------|------------|",
            ])
            for mod in per_mod:
                lines.append(
                    f"| {mod.get('module', 'TBD')} | {mod.get('source_files', 0)} "
                    f"| {mod.get('test_files', 0)} | {mod.get('assessment', 'TBD')} |"
                )
        untested = derived.get("untested_modules", [])
        if untested and untested[0].get("module", "TBD") != "TBD":
            lines.extend([
                "", "#### Untested Modules", "",
                "| Module | Why Risky |",
                "|--------|-----------|",
            ])
            for mod in untested:
                lines.append(f"| {mod.get('module', 'TBD')} | {mod.get('why_risky', 'TBD')} |")
        quality = derived.get("test_quality_indicators", {})
        if quality.get("mocking_strategy", "TBD") != "TBD":
            lines.extend([
                "", "#### Test Quality Indicators",
                f"- **Mocking Strategy:** {quality.get('mocking_strategy', 'TBD')}",
                f"- **Fixture Patterns:** {quality.get('fixture_patterns', 'TBD')}",
                f"- **Assertion Quality:** {quality.get('assertion_quality', 'TBD')}",
                f"- **Edge Case Coverage:** {quality.get('edge_case_coverage', 'TBD')}",
            ])

    cq = data.get("code_quality", {})
    if cq.get("code_style", {}).get("linter", "TBD") != "TBD":
        lines.extend(["", "### Code Quality (LLM-Derived)"])
        langs = cq.get("language_breakdown", [])
        if langs and langs[0].get("language", "TBD") != "TBD":
            lines.extend([
                "", "#### Language Breakdown", "",
                "| Language | Percentage |",
                "|----------|------------|",
            ])
            for lang in langs:
                lines.append(f"| {lang.get('language', 'TBD')} | {lang.get('percentage', 0)}% |")
        ts = cq.get("type_safety", {})
        if ts.get("type_hints_usage", "TBD") != "TBD":
            lines.extend([
                "", "#### Type Safety",
                f"- **Type Hints:** {ts.get('type_hints_usage', 'TBD')}",
                f"- **Type Checker:** {ts.get('type_checker', 'TBD')}",
                f"- **Strict Mode:** {ts.get('strict_mode', False)}",
            ])
        cs = cq.get("code_style", {})
        lines.extend([
            "", "#### Code Style",
            f"- **Linter:** {cs.get('linter', 'TBD')}",
            f"- **Formatter:** {cs.get('formatter', 'TBD')}",
            f"- **Consistency:** {cs.get('style_consistency', 'TBD')}",
        ])
        eh = cq.get("error_handling", {})
        if eh.get("strategy", "TBD") != "TBD":
            lines.extend([
                "", "#### Error Handling",
                f"- **Strategy:** {eh.get('strategy', 'TBD')}",
                f"- **Graceful Degradation:** {eh.get('graceful_degradation', False)}",
                f"- **Error Message Quality:** {eh.get('error_message_quality', 'TBD')}",
            ])
        dc = cq.get("documentation_coverage", {})
        if dc.get("docstring_coverage", "TBD") != "TBD":
            lines.extend([
                "", "#### Documentation Coverage",
                f"- **Docstrings:** {dc.get('docstring_coverage', 'TBD')}",
                f"- **Inline Comments:** {dc.get('inline_comments', 'TBD')}",
                f"- **API Docs Generated:** {dc.get('api_documentation_generated', False)}",
            ])
        cx = cq.get("complexity", {})
        if cx.get("overall_assessment", "TBD") != "TBD":
            lines.extend([
                "", "#### Complexity",
                f"- **Overall:** {cx.get('overall_assessment', 'TBD')}",
            ])
            nested = cx.get("deeply_nested_modules", [])
            if nested:
                lines.append(f"- **Complex Modules:** {', '.join(nested)}")
        cq_detail = cq.get("code_quality_detail", {})
        if cq_detail.get("finding", "TBD") != "TBD":
            lines.extend([
                "", "#### Code Quality Analysis",
                f"- **Finding:** {cq_detail.get('finding', 'TBD')}",
                f"- **Confidence:** {cq_detail.get('confidence', 'TBD')}",
                f"- **Guidance:** {cq_detail.get('guidance', 'TBD')}",
            ])
            for url in cq_detail.get("evidence", []):
                lines.append(f"- **Source:** {url}")

    dh = data.get("dependency_health", {})
    if dh.get("total_direct_dependencies", 0) > 0:
        lines.extend([
            "", "### Dependency Health (LLM-Derived)",
            f"- **Direct Dependencies:** {dh.get('total_direct_dependencies', 0)}",
            f"- **Transitive Dependencies:** {dh.get('total_transitive_dependencies', 0)}",
            f"- **Tree Depth:** {dh.get('dependency_tree_depth', 0)}",
            f"- **Pinning Strategy:** {dh.get('pinning_strategy', 'TBD')}",
            f"- **Lock File Present:** {dh.get('lock_file_present', False)}",
        ])
        heavy = dh.get("notable_heavy_deps", [])
        if heavy and heavy[0].get("package", "TBD") != "TBD":
            lines.extend([
                "", "#### Notable Heavy Dependencies", "",
                "| Package | Size Impact | Alternatives |",
                "|---------|-------------|-------------|",
            ])
            for dep in heavy:
                lines.append(
                    f"| {dep.get('package', 'TBD')} | {dep.get('size_impact', 'TBD')} "
                    f"| {dep.get('alternatives', 'TBD')} |"
                )
        outdated = dh.get("outdated_deps", [])
        if outdated and outdated[0].get("package", "TBD") != "TBD":
            lines.extend([
                "", "#### Outdated Dependencies", "",
                "| Package | Current | Latest | Versions Behind |",
                "|---------|---------|--------|----------------|",
            ])
            for dep in outdated:
                lines.append(
                    f"| {dep.get('package', 'TBD')} | {dep.get('current_version', 'TBD')} "
                    f"| {dep.get('latest_version', 'TBD')} | {dep.get('versions_behind', 0)} |"
                )
        dh_detail = dh.get("dependency_health_detail", {})
        if dh_detail.get("finding", "TBD") != "TBD":
            lines.extend([
                "", "#### Dependency Health Analysis",
                f"- **Finding:** {dh_detail.get('finding', 'TBD')}",
                f"- **Confidence:** {dh_detail.get('confidence', 'TBD')}",
                f"- **Guidance:** {dh_detail.get('guidance', 'TBD')}",
            ])
            for url in dh_detail.get("evidence", []):
                lines.append(f"- **Source:** {url}")

    docs = data.get("documentation", {})
    if docs.get("readme_quality", "TBD") != "TBD":
        lines.extend([
            "", "### Documentation",
            f"- **README Quality:** {docs['readme_quality']}",
            f"- **API Docs:** {docs.get('api_docs_present', False)}",
        ])
        if docs.get("api_docs_url", "TBD") != "TBD":
            lines.append(f"  - URL: {docs['api_docs_url']}")
        lines.append(f"- **Contributing Guide:** {docs.get('contributing_guide', False)}")
        if docs.get("contributing_url", "TBD") != "TBD":
            lines.append(f"  - URL: {docs['contributing_url']}")
        lines.append(f"- **Architecture Docs:** {docs.get('architecture_docs', False)}")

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
    export_risk = data.get("export_control_risk")
    if export_risk is not None and str(export_risk) != "TBD":
        lines.append(f"- **Export Control Risk:** {export_risk}")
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
        f"- **State Management:** {data.get('state_management', 'TBD')}",
        f"- **Multi-Tenancy:** {data.get('multi_tenancy', 'TBD')}",
        f"- **Extension Points:** {data.get('extension_points', 'TBD')}",
    ]
    notes = data.get("notes", "TBD")
    if notes and notes != "TBD":
        lines.extend(["", f"**Notes:** {notes}"])

    api = data.get("api_surface", {})
    if api.get("public_api_type", "TBD") != "TBD":
        lines.extend([
            "", "### API & Integration Surface (LLM-Derived)",
            f"- **Public API Type:** {api.get('public_api_type', 'TBD')}",
            f"- **API Stability:** {api.get('api_stability', 'TBD')}",
            f"- **Breaking Change Frequency:** {api.get('breaking_change_frequency', 'TBD')}",
            f"- **Versioning Strategy:** {api.get('versioning_strategy', 'TBD')}",
        ])
        cfg = api.get("configuration_methods", [])
        if cfg and cfg[0].get("method", "TBD") != "TBD":
            lines.extend([
                "", "#### Configuration Methods", "",
                "| Method | Documented |",
                "|--------|-----------|",
            ])
            for c in cfg:
                lines.append(f"| {c.get('method', 'TBD')} | {c.get('documented', False)} |")
        health = api.get("health_endpoints", {})
        lines.extend([
            "", "#### Health Endpoints",
            f"- **Readiness Probe:** {health.get('readiness_probe', False)}",
            f"- **Liveness Probe:** {health.get('liveness_probe', False)}",
            f"- **Startup Probe:** {health.get('startup_probe', False)}",
            f"- **Metrics Endpoint:** {health.get('metrics_endpoint', False)}",
        ])
        obs = api.get("observability", {})
        lines.extend([
            "", "#### Observability",
            f"- **Structured Logging:** {obs.get('structured_logging', False)}",
            f"- **Tracing Support:** {obs.get('tracing_support', False)}",
            f"- **Log Levels Configurable:** {obs.get('log_levels_configurable', False)}",
        ])
        api_detail = api.get("api_surface_detail", {})
        if api_detail.get("finding", "TBD") != "TBD":
            lines.extend([
                "", "#### API Surface Analysis",
                f"- **Finding:** {api_detail.get('finding', 'TBD')}",
                f"- **Confidence:** {api_detail.get('confidence', 'TBD')}",
                f"- **Guidance:** {api_detail.get('guidance', 'TBD')}",
            ])
            for url in api_detail.get("evidence", []):
                lines.append(f"- **Source:** {url}")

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

    base_images = data.get("current_base_images", [])
    if base_images and base_images[0] != "TBD":
        lines.extend(["", "### Current Base Images", ""])
        for img in base_images:
            lines.append(f"- {img}")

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
    if data.get("security_policy_url", "TBD") != "TBD":
        lines.append(f"- **Security Policy URL:** {data['security_policy_url']}")
    if data.get("vulnerability_disclosure", "TBD") != "TBD":
        lines.append(f"- **Vulnerability Disclosure:** {data['vulnerability_disclosure']}")
    sec_notes = data.get("notes", "TBD")
    if sec_notes and sec_notes != "TBD":
        lines.extend(["", f"**Notes:** {sec_notes}"])

    scan = data.get("code_security_scan", {})
    patterns = scan.get("dangerous_patterns", [])
    if patterns and patterns[0].get("pattern", "TBD") != "TBD":
        lines.extend([
            "", "### Code Security Scan (LLM-Derived)", "",
            "#### Dangerous Patterns", "",
            "| Pattern | Severity | Locations | RHOAI Impact | Remediation |",
            "|---------|----------|-----------|-------------|-------------|",
        ])
        for p in patterns:
            locs = ", ".join(p.get("locations", []))
            lines.append(
                f"| {p.get('pattern', 'TBD')} | {p.get('severity', 'TBD')} "
                f"| {locs} | {p.get('rhoai_impact', 'TBD')} | {p.get('remediation', 'TBD')} |"
            )
        urls_list = scan.get("hardcoded_urls", [])
        if urls_list and urls_list[0].get("url", "TBD") != "TBD":
            lines.extend([
                "", "#### Hardcoded URLs (Air-Gap Risk)", "",
                "| URL | File | Purpose | Overridable |",
                "|-----|------|---------|-------------|",
            ])
            for u in urls_list:
                lines.append(
                    f"| {u.get('url', 'TBD')} | {u.get('file_path', 'TBD')} "
                    f"| {u.get('purpose', 'TBD')} | {u.get('overridable', False)} |"
                )
        iv = scan.get("input_validation", {})
        if iv.get("assessment", "TBD") != "TBD":
            lines.extend([
                "", "#### Input Validation",
                f"- **Assessment:** {iv.get('assessment', 'TBD')}",
            ])
            entry_pts = iv.get("unvalidated_entry_points", [])
            if entry_pts and entry_pts[0].get("function", "TBD") != "TBD":
                lines.extend([
                    "", "| Function | File | Risk |",
                    "|----------|------|------|",
                ])
                for ep in entry_pts:
                    lines.append(
                        f"| {ep.get('function', 'TBD')} | {ep.get('file_path', 'TBD')} "
                        f"| {ep.get('risk', 'TBD')} |"
                    )
        crypto = scan.get("crypto_assessment", {})
        if crypto.get("tls_verification", "TBD") != "TBD":
            lines.extend([
                "", "#### Crypto Assessment",
                f"- **TLS Verification:** {crypto.get('tls_verification', 'TBD')}",
            ])
            deprecated = crypto.get("deprecated_algorithms", [])
            if deprecated:
                lines.append(f"- **Deprecated Algorithms:** {', '.join(deprecated)}")
            if crypto.get("notes", "TBD") != "TBD":
                lines.append(f"- **Notes:** {crypto['notes']}")
        dep_risk = scan.get("dependency_risk", {})
        if dep_risk.get("total_direct_deps", 0) > 0:
            lines.extend([
                "", "#### Dependency Risk",
                f"- **Direct Deps:** {dep_risk.get('total_direct_deps', 0)}",
                f"- **Transitive Deps:** {dep_risk.get('total_transitive_deps', 0)}",
                f"- **Supply Chain Assessment:** {dep_risk.get('supply_chain_assessment', 'TBD')}",
            ])
            vuln_deps = dep_risk.get("known_vulnerable_deps", [])
            if vuln_deps and vuln_deps[0].get("package", "TBD") != "TBD":
                lines.extend([
                    "", "| Package | Vulnerability | Severity |",
                    "|---------|--------------|----------|",
                ])
                for d in vuln_deps:
                    lines.append(
                        f"| {d.get('package', 'TBD')} | {d.get('vulnerability', 'TBD')} "
                        f"| {d.get('severity', 'TBD')} |"
                    )
            abandoned = dep_risk.get("abandoned_deps", [])
            if abandoned and abandoned[0].get("package", "TBD") != "TBD":
                lines.extend([
                    "", "#### Abandoned Dependencies", "",
                    "| Package | Last Update |",
                    "|---------|------------|",
                ])
                for d in abandoned:
                    lines.append(f"| {d.get('package', 'TBD')} | {d.get('last_update', 'TBD')} |")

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
    hw_notes = data.get("notes", "TBD")
    if hw_notes and hw_notes != "TBD":
        lines.extend(["", f"**Notes:** {hw_notes}"])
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


def _format_ecosystem_intelligence(data: dict) -> list[str]:
    lines = ["## Ecosystem Intelligence", ""]

    forks = data.get("fork_analysis", [])
    if forks and forks[0].get("fork_owner", "TBD") != "TBD":
        lines.extend([
            "### Notable Forks", "",
            "| Owner | Organization | Purpose | Activity | Divergences |",
            "|-------|-------------|---------|----------|-------------|",
        ])
        for f in forks:
            lines.append(
                f"| {f.get('fork_owner', 'TBD')} | {f.get('org_affiliation', 'TBD')} "
                f"| {f.get('fork_purpose', 'TBD')} | {f.get('activity_level', 'TBD')} "
                f"| {f.get('notable_divergences', 'TBD')} |"
            )
        lines.append("")

    collab = data.get("upstream_collaboration", [])
    if collab and collab[0].get("url", "TBD") != "TBD":
        lines.extend([
            "### Upstream Collaboration Signals", "",
            "| Type | Repo | Title | Status | Opportunity |",
            "|------|------|-------|--------|-------------|",
        ])
        for c in collab:
            lines.append(
                f"| {c.get('type', 'TBD')} | {c.get('repo', 'TBD')} "
                f"| {c.get('title', 'TBD')} | {c.get('status', 'TBD')} "
                f"| {c.get('opportunity_type', 'TBD')} |"
            )
        lines.append("")

    demand = data.get("issue_demand_analysis", {})
    if demand.get("total_open_issues", 0) > 0:
        lines.extend([
            "### Issue Demand Analysis", "",
            f"- **Open Issues:** {demand.get('total_open_issues', 0)}",
            f"- **Closed Issues:** {demand.get('total_closed_issues', 0)}",
            f"- **Feature Requests:** {demand.get('feature_requests_count', 0)}",
            f"- **Bugs:** {demand.get('bugs_count', 0)}",
            f"- **Feature vs Bug Ratio:** {demand.get('feature_vs_bug_ratio', 'TBD')}",
            f"- **Code Quality:** {demand.get('code_quality_assessment', 'TBD')}",
        ])
        if demand.get("code_quality_detail", "TBD") != "TBD":
            lines.append(f"- **Code Quality Detail:** {demand['code_quality_detail']}")

        top_features = demand.get("top_requested_features", [])
        if top_features and top_features[0].get("title", "TBD") != "TBD":
            lines.extend([
                "", "#### Top Requested Features", "",
                "| Title | Thumbs Up | RHOAI Relevance |",
                "|-------|-----------|-----------------|",
            ])
            for feat in top_features:
                lines.append(
                    f"| {feat.get('title', 'TBD')} | {feat.get('thumbs_up', 0)} "
                    f"| {feat.get('relevance_to_rhoai', 'TBD')} |"
                )

        severity = demand.get("bug_severity_breakdown", {})
        if any(severity.get(k, 0) > 0 for k in ("critical", "high", "medium", "low")):
            lines.extend([
                "", "#### Bug Severity Breakdown", "",
                "| Severity | Count |",
                "|----------|-------|",
                f"| Critical | {severity.get('critical', 0)} |",
                f"| High | {severity.get('high', 0)} |",
                f"| Medium | {severity.get('medium', 0)} |",
                f"| Low | {severity.get('low', 0)} |",
            ])
        lines.append("")

    fruits = data.get("low_hanging_fruits", [])
    if fruits and fruits[0].get("title", "TBD") != "TBD":
        lines.extend([
            "### Low-Hanging Fruits", "",
            "| Title | Labels | RHOAI Relevance | Effort |",
            "|-------|--------|-----------------|--------|",
        ])
        for f in fruits:
            labels = ", ".join(f.get("labels", []))
            lines.append(
                f"| {f.get('title', 'TBD')} | {labels} "
                f"| {f.get('relevance_to_rhoai', 'TBD')} | {f.get('estimated_effort', 'TBD')} |"
            )
        lines.append("")

    detail = data.get("ecosystem_intelligence_detail", {})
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
    "ecosystem_intelligence": _format_ecosystem_intelligence,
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


def _build_epic_summary(project: str, findings: dict) -> str:
    """Build a roll-up summary comment for an epic ticket."""
    lines = [f"## SPIKE Research Summary: {project}", ""]

    community = findings.get("community_health", {})
    stars = community.get("stars", "?")
    contributors = community.get("contributors", "?")
    health = community.get("health_assessment", "TBD")
    lines.append("### Key Findings")

    lines.append(f"- **Health:** {health} ({stars} stars, {contributors} contributors)")

    lic = findings.get("license", {})
    lic_type = lic.get("type", "TBD")
    compat = lic.get("compatible_with_redhat", "TBD")
    compat_str = "Compatible" if compat is True else ("Incompatible" if compat is False else str(compat))
    lines.append(f"- **License:** {lic_type} — {compat_str}")

    arch = findings.get("architecture", {})
    k8s = arch.get("kubernetes_native", "TBD")
    deploy = arch.get("deployment_model", "TBD")
    lines.append(f"- **Architecture:** K8s-native={k8s}, deployment={deploy}")

    security = findings.get("security_analysis", {})
    scan = security.get("code_security_scan", {})
    dangerous = scan.get("dangerous_patterns", [])
    real_patterns = [p for p in dangerous if isinstance(p, dict) and p.get("pattern", "TBD") != "TBD"]
    fips = security.get("fips_compatible", "TBD")
    rootless = security.get("rootless_feasible", "TBD")
    sec_parts = []
    if real_patterns:
        sec_parts.append(f"{len(real_patterns)} dangerous pattern(s)")
    sec_parts.append(f"FIPS={fips}")
    sec_parts.append(f"rootless={rootless}")
    lines.append(f"- **Security:** {', '.join(sec_parts)}")

    ubi = findings.get("ubi_analysis", {})
    complexity = ubi.get("dockerfile_complexity", "TBD")
    lines.append(f"- **UBI:** Dockerfile complexity={complexity}")
    lines.append("")

    # Risk flags
    risk_flags = []
    for p in real_patterns:
        sev = p.get("severity", "?")
        locs = p.get("locations", [])
        risk_flags.append(f"{p['pattern']} ({sev}) in {len(locs)} location(s)")

    dep_health = community.get("dependency_health", {})
    derived = community.get("test_infrastructure", {}).get("derived_coverage", {})
    untested = derived.get("untested_modules", [])
    real_untested = [m for m in untested if isinstance(m, dict) and m.get("module", "TBD") != "TBD"]
    if real_untested:
        risk_flags.append(f"{len(real_untested)} untested module(s)")

    health_eps = arch.get("api_surface", {}).get("health_endpoints", {})
    if isinstance(health_eps, dict) and not health_eps.get("readiness_probe") and not health_eps.get("metrics_endpoint"):
        risk_flags.append("No health/metrics endpoints detected")

    if risk_flags:
        lines.append("### Risk Flags")
        for flag in risk_flags:
            lines.append(f"- {flag}")
        lines.append("")

    # Pre-score estimate
    estimates = estimate_from_research(findings)
    results_dict = {k: v["score"] for k, v in estimates.items()}
    domain_scores = calculate_domain_scores(results_dict)
    total = sum(d["weighted_score"] for d in domain_scores.values())
    score = round(total)
    lines.append("### Pre-Score Estimate")
    lines.append("")
    for domain, d in domain_scores.items():
        lines.append(f"- **{domain.upper()}:** {d['weighted_score']}/{d['weight']} ({d['level']})")
    lines.append(f"- **Total: {score}/100**")
    lines.append("")

    lines.extend(["---", "", f"*Auto-generated by SPIKE-executor for {project}*"])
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
                {
                    "title": "Ecosystem intelligence analysis",
                    "role": "RHOAI platform engineer",
                    "action": f"analyze {project}'s ecosystem signals including forks, collaboration opportunities, and user demand",
                    "reason": "I need to understand the broader ecosystem landscape and identify strategic collaboration or contribution opportunities",
                    "acceptance_criteria": [
                        "Notable forks with active development are identified",
                        "Upstream collaboration opportunities (issues/PRs) relevant to RHOAI are cataloged",
                        "Issue demand analysis (feature requests vs bugs) is documented",
                        "Good-first-issue opportunities relevant to Red Hat are listed",
                    ],
                    "functional_requirements": [
                        f"Analyze {project} fork landscape for major players",
                        "Search for collaboration signals in related projects (KServe, Kubernetes)",
                    ],
                    "non_functional_requirements": [
                        "Focus on forks and issues relevant to Kubernetes, containers, and model serving",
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
    user_field = resolve_user_field(jira_url, jira_user, jira_token) if jira_url else {}
    payloads = build_jira_payloads(epics, jira_project, username=jira_user, user_field=user_field)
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
                "derived_coverage": {
                    "test_to_source_ratio": "TBD", "total_test_files": 0,
                    "total_source_files": 0, "total_test_functions": 0,
                    "per_module_coverage": [{"module": "TBD", "source_files": 0, "test_files": 0, "assessment": "TBD"}],
                    "untested_modules": [{"module": "TBD", "why_risky": "TBD"}],
                    "test_quality_indicators": {
                        "mocking_strategy": "TBD", "fixture_patterns": "TBD",
                        "assertion_quality": "TBD", "edge_case_coverage": "TBD",
                    },
                    "estimated_coverage": "TBD",
                },
            },
            "documentation": {
                "readme_quality": "TBD", "api_docs_present": False, "api_docs_url": "TBD",
                "contributing_guide": False, "contributing_url": "TBD",
                "architecture_docs": False, "architecture_docs_url": "TBD",
            },
            "code_quality": {
                "language_breakdown": [{"language": "TBD", "percentage": 0}],
                "type_safety": {"type_hints_usage": "TBD", "type_checker": "TBD", "strict_mode": False},
                "code_style": {"linter": "TBD", "formatter": "TBD", "style_consistency": "TBD"},
                "error_handling": {"strategy": "TBD", "graceful_degradation": False, "error_message_quality": "TBD"},
                "documentation_coverage": {"docstring_coverage": "TBD", "inline_comments": "TBD", "api_documentation_generated": False},
                "complexity": {"overall_assessment": "TBD", "deeply_nested_modules": [], "notes": "TBD"},
                "code_quality_detail": dict(_detail_default),
            },
            "dependency_health": {
                "total_direct_dependencies": 0, "total_transitive_dependencies": 0,
                "dependency_tree_depth": 0, "pinning_strategy": "TBD", "lock_file_present": False,
                "notable_heavy_deps": [{"package": "TBD", "size_impact": "TBD", "alternatives": "TBD"}],
                "outdated_deps": [{"package": "TBD", "current_version": "TBD", "latest_version": "TBD", "versions_behind": 0}],
                "dependency_health_detail": dict(_detail_default),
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
            "api_surface": {
                "public_api_type": "TBD", "api_stability": "TBD",
                "breaking_change_frequency": "TBD", "versioning_strategy": "TBD",
                "configuration_methods": [{"method": "TBD", "documented": False}],
                "health_endpoints": {
                    "readiness_probe": False, "liveness_probe": False,
                    "startup_probe": False, "metrics_endpoint": False,
                },
                "observability": {
                    "structured_logging": False, "tracing_support": False,
                    "log_levels_configurable": False,
                },
                "api_surface_detail": dict(_detail_default),
            },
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
            "code_security_scan": {
                "dangerous_patterns": [{"pattern": "TBD", "severity": "TBD", "locations": ["TBD"],
                                        "rhoai_impact": "TBD", "remediation": "TBD"}],
                "hardcoded_urls": [{"url": "TBD", "file_path": "TBD", "purpose": "TBD", "overridable": False}],
                "input_validation": {
                    "assessment": "TBD",
                    "unvalidated_entry_points": [{"function": "TBD", "file_path": "TBD", "risk": "TBD"}],
                },
                "crypto_assessment": {"tls_verification": "TBD", "deprecated_algorithms": [], "notes": "TBD"},
                "dependency_risk": {
                    "total_direct_deps": 0, "total_transitive_deps": 0,
                    "known_vulnerable_deps": [{"package": "TBD", "vulnerability": "TBD", "severity": "TBD"}],
                    "abandoned_deps": [{"package": "TBD", "last_update": "TBD"}],
                    "supply_chain_assessment": "TBD",
                },
            },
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
                "multi_model_serving": False, "notes": "TBD",
            },
            "model_ecosystem_detail": dict(_detail_default),
        },
        "ecosystem_intelligence": {
            "fork_analysis": [{"fork_owner": "TBD", "org_affiliation": "TBD", "fork_url": "TBD",
                               "fork_purpose": "TBD", "activity_level": "TBD",
                               "notable_divergences": "TBD", "last_commit_date": "TBD"}],
            "upstream_collaboration": [{"url": "TBD", "title": "TBD", "type": "TBD",
                                        "status": "TBD", "repo": "TBD",
                                        "relevance_to_rhoai": "TBD", "opportunity_type": "TBD"}],
            "issue_demand_analysis": {
                "total_open_issues": 0, "total_closed_issues": 0,
                "feature_requests_count": 0, "bugs_count": 0,
                "feature_vs_bug_ratio": "TBD",
                "top_requested_features": [{"title": "TBD", "issue_url": "TBD",
                                            "thumbs_up": 0, "relevance_to_rhoai": "TBD"}],
                "bug_severity_breakdown": {"critical": 0, "high": 0, "medium": 0, "low": 0},
                "code_quality_assessment": "TBD", "code_quality_detail": "TBD",
            },
            "low_hanging_fruits": [{"issue_url": "TBD", "title": "TBD", "labels": [],
                                    "relevance_to_rhoai": "TBD", "estimated_effort": "TBD"}],
            "ecosystem_intelligence_detail": dict(_detail_default),
        },
    }
    md_path = f"{ARTIFACTS}/Research-Findings-{project}.md"
    render_template("research_findings.md.j2", md_path, md_context)
    typer.echo(f"[{project}] Research findings MD generated: {md_path}")

    rhoai_kb = _load_rhoai_kb()
    prompt_context = {"project": project, "community_url": community_url, "rhoai_kb": rhoai_kb}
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

    epic_count = 0
    for ticket in ticket_info:
        if ticket.get("type", "").lower() == "epic":
            key = ticket["key"]
            summary_md = _build_epic_summary(project, findings)
            add_comment(key, summary_md, jira_url, jira_user, jira_token)
            add_labels(key, [SPIKE_LABELS["auto_updated"]], jira_url, jira_user, jira_token)
            typer.echo(f"  Epic summary: {key} ({ticket.get('summary', '')})")
            epic_count += 1

    transitioned_count = 0
    for ticket in ticket_info:
        key = ticket["key"]
        if transition_issue(key, "Review", jira_url, jira_user, jira_token):
            typer.echo(f"  Transitioned: {key} → Review")
            transitioned_count += 1

    typer.echo(f"[{project}] {updated_count} stories updated, {epic_count} epic(s) summarized, {transitioned_count} transitioned to Review")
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

    # 6. Derived coverage consistency
    report_lines.append("## 6. Derived Coverage Consistency")
    report_lines.append("")
    test_infra = community.get("test_infrastructure", {})
    derived = test_infra.get("derived_coverage", {})
    cov_pct = test_infra.get("test_coverage_percentage", 0)
    total_test_files = derived.get("total_test_files", 0)
    if isinstance(total_test_files, int) and total_test_files > 0:
        try:
            cov_val = int(str(cov_pct).replace("%", "").strip()) if cov_pct and str(cov_pct) != "TBD" else 0
        except (ValueError, TypeError):
            cov_val = 0
        if cov_val == 0:
            report_lines.append(
                f"**WARN:** derived_coverage reports {total_test_files} test files but test_coverage_percentage is 0/TBD."
            )
            issues_found += 1
        else:
            report_lines.append("**PASS:** Derived coverage and published coverage are consistent.")
    else:
        report_lines.append("**SKIP:** No derived coverage data to validate.")
    report_lines.append("")

    # 7. Security scan vs assessment contradiction
    report_lines.append("## 7. Security Scan vs Assessment")
    report_lines.append("")
    security = findings.get("security_analysis", {})
    scan = security.get("code_security_scan", {})
    dangerous = scan.get("dangerous_patterns", [])
    has_real_patterns = any(
        isinstance(p, dict) and p.get("pattern", "TBD") != "TBD"
        for p in dangerous
    )
    rootless = security.get("rootless_feasible")
    fips = security.get("fips_compatible")
    sec_notes = security.get("notes", "TBD")
    scan_contradictions = []
    if has_real_patterns and sec_notes and str(sec_notes).lower() in ("no issues", "none", "n/a", "clean"):
        scan_contradictions.append(
            "code_security_scan found dangerous patterns but security_analysis.notes says no issues"
        )
    if has_real_patterns:
        high_sev = [p for p in dangerous if isinstance(p, dict) and p.get("severity") in ("critical", "high")]
        if high_sev and rootless is True:
            pass
    if scan_contradictions:
        report_lines.append(f"**WARN:** {len(scan_contradictions)} contradiction(s):")
        for c in scan_contradictions:
            report_lines.append(f"- {c}")
        issues_found += len(scan_contradictions)
    else:
        report_lines.append("**PASS:** No contradictions between security scan and assessment.")
    report_lines.append("")

    # 8. Air-gap validation
    report_lines.append("## 8. Air-Gap Validation")
    report_lines.append("")
    airgap_ready = security.get("airgap_ready")
    hardcoded_urls = scan.get("hardcoded_urls", [])
    non_overridable = [
        u for u in hardcoded_urls
        if isinstance(u, dict) and u.get("url", "TBD") != "TBD" and not u.get("overridable", False)
    ]
    if airgap_ready is True and non_overridable:
        report_lines.append(
            f"**WARN:** airgap_ready is true but {len(non_overridable)} non-overridable hardcoded URL(s) found:"
        )
        for u in non_overridable:
            report_lines.append(f"- {u.get('url', '?')} ({u.get('purpose', '?')})")
        issues_found += 1
    elif non_overridable:
        report_lines.append(
            f"**INFO:** {len(non_overridable)} non-overridable hardcoded URL(s) found (airgap_ready={airgap_ready})."
        )
    else:
        report_lines.append("**PASS:** No air-gap contradictions.")
    report_lines.append("")

    # 9. FIPS crypto cross-check
    report_lines.append("## 9. FIPS Crypto Cross-Check")
    report_lines.append("")
    crypto = scan.get("crypto_assessment", {})
    deprecated_algos = crypto.get("deprecated_algorithms", [])
    has_deprecated = isinstance(deprecated_algos, list) and len(deprecated_algos) > 0
    if fips is True and has_deprecated:
        report_lines.append(
            f"**WARN:** fips_compatible is true but deprecated crypto algorithms found: {', '.join(str(a) for a in deprecated_algos)}"
        )
        issues_found += 1
    elif has_deprecated:
        report_lines.append(
            f"**INFO:** Deprecated crypto algorithms found (fips_compatible={fips}): {', '.join(str(a) for a in deprecated_algos)}"
        )
    else:
        report_lines.append("**PASS:** No FIPS crypto contradictions.")
    report_lines.append("")

    # 10. LLM-derived section completeness
    report_lines.append("## 10. LLM-Derived Section Completeness")
    report_lines.append("")
    llm_sections = {
        "derived_coverage": test_infra.get("derived_coverage", {}),
        "code_quality": community.get("code_quality", {}),
        "dependency_health": community.get("dependency_health", {}),
        "code_security_scan": scan,
        "api_surface": findings.get("architecture", {}).get("api_surface", {}),
    }
    incomplete = []
    for section_name, section_data in llm_sections.items():
        if not isinstance(section_data, dict):
            incomplete.append(section_name)
            continue
        str_vals = [v for v in section_data.values() if isinstance(v, str)]
        if str_vals and all(v == "TBD" for v in str_vals):
            incomplete.append(section_name)
    if incomplete:
        report_lines.append(f"**WARN:** {len(incomplete)} LLM-derived section(s) entirely TBD:")
        for s in incomplete:
            report_lines.append(f"- {s}")
        issues_found += len(incomplete)
    else:
        report_lines.append("**PASS:** All LLM-derived sections have data.")
    report_lines.append("")

    # 11. KB requirements pre-check
    report_lines.append("## 11. KB Requirements Pre-Check")
    report_lines.append("")
    rhoai_kb = _load_rhoai_kb()
    kb_warnings = []
    if rhoai_kb:
        if rootless is False:
            kb_warnings.append("sec_rootless: rootless_feasible is false — will likely fail scoring")
        if airgap_ready is False and non_overridable:
            kb_warnings.append("sec_airgap: airgap_ready is false with non-overridable URLs — will likely fail scoring")
        if fips is False:
            kb_warnings.append("sec_fips_crypto: fips_compatible is false — needs FIPS work for RHOAI")
        arch = findings.get("architecture", {})
        api_surface = arch.get("api_surface", {})
        health_eps = api_surface.get("health_endpoints", {})
        if isinstance(health_eps, dict) and not health_eps.get("readiness_probe") and not health_eps.get("metrics_endpoint"):
            kb_warnings.append("hw_prometheus: no readiness probe or metrics endpoint — KServe V2 requires health endpoints")
        ubi = findings.get("ubi_analysis", {})
        dockerfile_complexity = ubi.get("dockerfile_complexity", "TBD")
        if isinstance(dockerfile_complexity, str) and dockerfile_complexity.lower() in ("complex", "requires-rewrite"):
            kb_warnings.append(f"ubi_dockerfile: Dockerfile complexity is '{dockerfile_complexity}' — significant UBI porting effort")
    if kb_warnings:
        report_lines.append(f"**WARN:** {len(kb_warnings)} potential scoring risk(s) from research data:")
        for w in kb_warnings:
            report_lines.append(f"- {w}")
        issues_found += len(kb_warnings)
    elif rhoai_kb:
        report_lines.append("**PASS:** No obvious scoring risks from research data.")
    else:
        report_lines.append("**SKIP:** RHOAI knowledge base not available.")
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


# ── Confidence Audit ───────────────────────────────────────────────

@app.command()
def audit_confidence(project: str = typer.Argument(..., help="Project name")):
    """Audit research confidence levels using heuristics."""
    findings_path = f"{ARTIFACTS}/Research-Findings-{project}.yaml"
    if not os.path.exists(findings_path):
        typer.echo(f"Error: {findings_path} not found.", err=True)
        raise typer.Exit(code=1)

    with open(findings_path) as f:
        findings = yaml.safe_load(f) or {}

    report_lines = [
        f"# Confidence Audit: {project}",
        f"**Date:** {date.today()}",
        "",
        "---",
        "",
    ]
    adjustments = []

    def _walk_details(data: dict, path: str = ""):
        for key, value in data.items():
            full_path = f"{path}.{key}" if path else key
            if key.endswith("_detail") and isinstance(value, dict):
                yield full_path, value
            elif isinstance(value, dict):
                yield from _walk_details(value, full_path)

    # 1. High confidence with no evidence
    report_lines.append("## 1. High Confidence Without Evidence")
    report_lines.append("")
    for detail_path, detail in _walk_details(findings):
        if detail.get("confidence") == "high" and not detail.get("evidence"):
            adjustments.append(f"{detail_path}: high confidence but no evidence URLs — suggest medium")
    if adjustments:
        for a in adjustments:
            report_lines.append(f"- **ADJUST:** {a}")
    else:
        report_lines.append("**PASS:** All high-confidence claims have evidence.")
    report_lines.append("")

    # 2. Contradictory findings
    report_lines.append("## 2. Contradictory Findings")
    report_lines.append("")
    contradictions = []
    security = findings.get("security_analysis", {})
    rootless_val = security.get("rootless_feasible")
    rootless_detail = security.get("rootless_detail", {})
    rootless_finding = rootless_detail.get("finding", "")
    if rootless_val is True and isinstance(rootless_finding, str):
        lower_finding = rootless_finding.lower()
        if any(kw in lower_finding for kw in ("requires root", "needs root", "must run as root", "root required")):
            contradictions.append(
                "rootless_feasible is true but rootless_detail mentions root requirements"
            )
    fips_val = security.get("fips_compatible")
    fips_detail = security.get("fips_detail", {})
    fips_finding = fips_detail.get("finding", "")
    if fips_val is True and isinstance(fips_finding, str):
        lower_finding = fips_finding.lower()
        if any(kw in lower_finding for kw in ("not fips", "non-fips", "custom crypto", "no fips")):
            contradictions.append(
                "fips_compatible is true but fips_detail finding mentions non-FIPS crypto"
            )
    airgap_val = security.get("airgap_ready")
    airgap_detail = security.get("airgap_detail", {})
    airgap_finding = airgap_detail.get("finding", "")
    if airgap_val is True and isinstance(airgap_finding, str):
        lower_finding = airgap_finding.lower()
        if any(kw in lower_finding for kw in ("downloads at runtime", "requires internet", "hardcoded url")):
            contradictions.append(
                "airgap_ready is true but airgap_detail mentions runtime downloads"
            )
    arch = findings.get("architecture", {})
    api_compat = arch.get("api_compatibility", "")
    api_surface = arch.get("api_surface", {})
    health_eps = api_surface.get("health_endpoints", {})
    if isinstance(api_compat, str) and "kserve v2" in api_compat.lower():
        if isinstance(health_eps, dict) and not health_eps.get("readiness_probe"):
            contradictions.append(
                "api_compatibility says KServe V2 but health_endpoints has no readiness probe"
            )
    if contradictions:
        for c in contradictions:
            report_lines.append(f"- **FLAG:** {c}")
        adjustments.extend(contradictions)
    else:
        report_lines.append("**PASS:** No contradictory findings detected.")
    report_lines.append("")

    # 3. Generic findings
    report_lines.append("## 3. Generic Findings")
    report_lines.append("")
    generic_flags = []
    project_terms = project.lower().replace("-", " ").replace("_", " ").split("/")
    for detail_path, detail in _walk_details(findings):
        finding_text = detail.get("finding", "TBD")
        if not isinstance(finding_text, str) or finding_text == "TBD":
            continue
        if len(finding_text) < 20:
            generic_flags.append(f"{detail_path}: finding is very short ({len(finding_text)} chars): \"{finding_text}\"")
    if generic_flags:
        for g in generic_flags:
            report_lines.append(f"- **FLAG:** {g}")
        adjustments.extend(generic_flags)
    else:
        report_lines.append("**PASS:** All findings have adequate detail.")
    report_lines.append("")

    # 4. Evidence quality
    report_lines.append("## 4. Evidence Quality")
    report_lines.append("")
    evidence_flags = []
    for detail_path, detail in _walk_details(findings):
        evidence = detail.get("evidence", [])
        if not isinstance(evidence, list) or len(evidence) < 2:
            continue
        domains = set()
        for url in evidence:
            if isinstance(url, str) and "://" in url:
                try:
                    domains.add(urlparse(url).netloc)
                except Exception:
                    pass
        if len(domains) == 1:
            evidence_flags.append(f"{detail_path}: all {len(evidence)} evidence URLs from single domain ({domains.pop()})")
    if evidence_flags:
        for e in evidence_flags:
            report_lines.append(f"- **NOTE:** {e}")
        adjustments.extend(evidence_flags)
    else:
        report_lines.append("**PASS:** Evidence sources are diverse.")
    report_lines.append("")

    # 5. Cross-section consistency
    report_lines.append("## 5. Cross-Section Consistency")
    report_lines.append("")
    cross_flags = []
    community = findings.get("community_health", {})
    health = community.get("health_assessment", "TBD")
    stars = community.get("stars", 0)
    try:
        stars_val = int(str(stars).replace(",", "").replace("~", ""))
    except (ValueError, TypeError):
        stars_val = 0
    if isinstance(health, str) and health.lower() == "healthy" and stars_val < 100 and stars_val > 0:
        cross_flags.append(
            f"health_assessment is 'Healthy' but stars={stars_val} suggests a very small project"
        )
    if isinstance(health, str) and health.lower() == "declining" and stars_val > 10000:
        cross_flags.append(
            f"health_assessment is 'Declining' but stars={stars_val} — verify this is accurate"
        )
    hw = findings.get("hardware_analysis", {})
    perf = findings.get("performance", {})
    gpu_required = perf.get("gpu_required")
    gpu_operator = hw.get("gpu_operator_compatible")
    if str(gpu_required).lower() == "true" and gpu_operator is False:
        cross_flags.append(
            "GPU required but gpu_operator_compatible is false — potential hardware integration gap"
        )
    if cross_flags:
        for c in cross_flags:
            report_lines.append(f"- **FLAG:** {c}")
        adjustments.extend(cross_flags)
    else:
        report_lines.append("**PASS:** Cross-section data is consistent.")
    report_lines.append("")

    # Summary
    report_lines.extend([
        "---",
        "",
        "## Summary",
        "",
        f"**Total adjustments/flags:** {len(adjustments)}",
        f"**Verdict:** {'PASS — confidence levels are well-calibrated' if len(adjustments) == 0 else 'REVIEW — see flags above'}",
    ])

    _ensure_artifacts()
    report_path = f"{ARTIFACTS}/Confidence-Audit-{project}.md"
    Path(report_path).write_text("\n".join(report_lines) + "\n")
    typer.echo(f"[{project}] Confidence audit: {report_path}")
    typer.echo(f"[{project}] Adjustments/flags: {len(adjustments)}")


# ── Pre-Score ─────────────────────────────────────────────────────

@app.command()
def pre_score(project: str = typer.Argument(..., help="Project name")):
    """Estimate feasibility score from research findings (before cluster tests)."""
    findings_path = f"{ARTIFACTS}/Research-Findings-{project}.yaml"
    if not os.path.exists(findings_path):
        typer.echo(f"Error: {findings_path} not found.", err=True)
        raise typer.Exit(code=1)

    with open(findings_path) as f:
        findings = yaml.safe_load(f) or {}

    rhoai_kb = _load_rhoai_kb()
    estimates = estimate_from_research(findings)

    results_dict = {check_id: est["score"] for check_id, est in estimates.items()}
    domain_scores = calculate_domain_scores(results_dict)
    total = sum(d["weighted_score"] for d in domain_scores.values())
    score = round(total)
    security_gate = _check_security_gate(domain_scores)

    if score >= 80 and not security_gate:
        decision = "GO"
    elif score >= 55:
        decision = "PIVOT"
    else:
        decision = "NO-GO"

    report_lines = [
        f"# Pre-Score Estimate: {project}",
        f"**Date:** {date.today()}",
        f"**Status:** ESTIMATED (from research findings, not cluster tests)",
        "",
        "---",
        "",
        f"## Overall Score: {score}/100 — **{decision}**",
        "",
    ]
    if security_gate:
        report_lines.append("**SECURITY GATE TRIGGERED:** A security check scored 0, blocking GO decision.")
        report_lines.append("")

    for domain_name, domain_data in domain_scores.items():
        report_lines.extend([
            f"### {domain_name.upper()} (weight: {domain_data['weight']}, weighted: {domain_data['weighted_score']})",
            "",
            "| Check | Score | Level | Reason |",
            "|-------|-------|-------|--------|",
        ])
        for check in domain_data["checks"]:
            est = estimates.get(check["name"], {})
            reason = est.get("reason", "N/A")
            report_lines.append(
                f"| {check['name']} | {check['score']}/3 | {check['level']} | {reason} |"
            )
        report_lines.append("")

    if rhoai_kb:
        criteria = rhoai_kb.get("scoring_criteria", {})
        report_lines.extend(["## Scoring Criteria Reference", ""])
        for check_id, est in estimates.items():
            crit = criteria.get(check_id, {})
            level_key = {3: "full_pass", 2: "partial", 1: "minimal", 0: "fail"}.get(est["score"])
            if level_key and crit.get(level_key):
                report_lines.append(f"- **{check_id}** ({est['score']}/3): {crit[level_key]}")
        report_lines.append("")

    report_lines.extend([
        "---",
        "",
        "**Note:** These scores are ESTIMATES derived from research findings.",
        "Actual scores may differ after cluster testing.",
    ])

    _ensure_artifacts()
    report_path = f"{ARTIFACTS}/Pre-Score-{project}.md"
    Path(report_path).write_text("\n".join(report_lines) + "\n")

    yaml_data = {
        "project": project,
        "date": str(date.today()),
        "status": "ESTIMATED",
        "score": score,
        "decision": decision,
        "security_gate_triggered": security_gate,
        "estimates": {k: {"score": v["score"], "reason": v["reason"]} for k, v in estimates.items()},
        "domain_scores": {
            domain: {
                "weight": d["weight"],
                "weighted_score": d["weighted_score"],
                "level": d["level"],
                "checks": {c["name"]: c["score"] for c in d["checks"]},
            }
            for domain, d in domain_scores.items()
        },
    }
    yaml_path = f"{ARTIFACTS}/Pre-Score-{project}.yaml"
    with open(yaml_path, "w") as f:
        yaml.dump(yaml_data, f, default_flow_style=False, sort_keys=False)

    typer.echo(f"[{project}] Pre-score estimate: {score}/100 — {decision}")
    typer.echo(f"[{project}] Report: {report_path}")
    typer.echo(f"[{project}] Machine-readable: {yaml_path}")


# ── Research Diff ─────────────────────────────────────────────────

_METRIC_KEYS = {"stars", "forks", "watchers", "contributors", "open_issues", "closed_issues",
                "median_issue_close_days", "total_releases", "total_direct_dependencies",
                "total_transitive_dependencies", "total_test_files", "total_source_files",
                "total_test_functions", "test_coverage_percentage"}

_ASSESSMENT_KEYS = {"health_assessment", "release_cadence_assessment", "pr_quality_assessment",
                    "test_gaps_assessment", "flaky_test_assessment", "style_consistency",
                    "overall_assessment", "supply_chain_assessment"}

_SECURITY_KEYS = {"rootless_feasible", "fips_compatible", "airgap_ready", "known_cves",
                  "security_policy_present", "sbom_available", "signed_releases"}


def _diff_yaml_recursive(old: dict, new: dict, path: str = "") -> list[dict]:
    """Recursively diff two YAML dicts, returning a list of change records."""
    changes = []
    all_keys = set(list(old.keys()) + list(new.keys()))
    for key in sorted(all_keys):
        full_path = f"{path}.{key}" if path else key
        old_val = old.get(key)
        new_val = new.get(key)

        if old_val == new_val:
            continue

        if isinstance(old_val, dict) and isinstance(new_val, dict):
            changes.extend(_diff_yaml_recursive(old_val, new_val, full_path))
        elif old_val is None and new_val is not None:
            changes.append({"path": full_path, "type": "added", "old": None, "new": new_val})
        elif old_val is not None and new_val is None:
            changes.append({"path": full_path, "type": "removed", "old": old_val, "new": None})
        else:
            change_type = "changed"
            if key in _METRIC_KEYS:
                change_type = "metric"
            elif key in _ASSESSMENT_KEYS:
                change_type = "assessment"
            elif key in _SECURITY_KEYS:
                change_type = "security"
            elif key == "confidence":
                change_type = "confidence"
            elif str(old_val) == "TBD" and str(new_val) != "TBD":
                change_type = "new_finding"
            elif str(old_val) != "TBD" and str(new_val) == "TBD":
                change_type = "regression"
            changes.append({"path": full_path, "type": change_type, "old": old_val, "new": new_val})
    return changes


@app.command()
def diff_research(
    project: str = typer.Argument(..., help="Project name"),
    baseline: str = typer.Option(..., "--baseline", help="Path to baseline research YAML"),
):
    """Compare two research YAML files and highlight changes."""
    current_path = f"{ARTIFACTS}/Research-Findings-{project}.yaml"
    if not os.path.exists(current_path):
        typer.echo(f"Error: {current_path} not found.", err=True)
        raise typer.Exit(code=1)
    if not os.path.exists(baseline):
        typer.echo(f"Error: Baseline file {baseline} not found.", err=True)
        raise typer.Exit(code=1)

    with open(baseline) as f:
        old_findings = yaml.safe_load(f) or {}
    with open(current_path) as f:
        new_findings = yaml.safe_load(f) or {}

    changes = _diff_yaml_recursive(old_findings, new_findings)

    categories = {
        "metric": [], "assessment": [], "new_finding": [],
        "regression": [], "security": [], "confidence": [],
        "changed": [], "added": [], "removed": [],
    }
    for c in changes:
        categories.get(c["type"], categories["changed"]).append(c)

    report_lines = [
        f"# Research Delta Report: {project}",
        f"**Date:** {date.today()}",
        f"**Baseline:** {baseline}",
        f"**Current:** {current_path}",
        "",
        f"**Total changes:** {len(changes)}",
        "",
        "---",
        "",
    ]

    def _fmt_val(v):
        if isinstance(v, (list, dict)):
            return f"({type(v).__name__}, {len(v)} items)"
        return str(v)[:80]

    if categories["metric"]:
        report_lines.extend(["## Metric Changes", ""])
        report_lines.extend(["| Field | Old | New | Delta |", "|-------|-----|-----|-------|"])
        for c in categories["metric"]:
            old_v, new_v = c["old"], c["new"]
            delta = ""
            try:
                o = float(str(old_v).replace(",", "").replace("%", ""))
                n = float(str(new_v).replace(",", "").replace("%", ""))
                if o > 0:
                    pct = ((n - o) / o) * 100
                    delta = f"{pct:+.1f}%"
                else:
                    delta = f"+{n}"
            except (ValueError, TypeError):
                delta = "—"
            report_lines.append(f"| {c['path']} | {_fmt_val(old_v)} | {_fmt_val(new_v)} | {delta} |")
        report_lines.append("")

    if categories["assessment"]:
        report_lines.extend(["## Assessment Changes", ""])
        for c in categories["assessment"]:
            report_lines.append(f"- **{c['path']}:** {_fmt_val(c['old'])} → {_fmt_val(c['new'])}")
        report_lines.append("")

    if categories["new_finding"]:
        report_lines.extend(["## New Findings (TBD → Real Data)", ""])
        for c in categories["new_finding"]:
            report_lines.append(f"- **{c['path']}:** {_fmt_val(c['new'])}")
        report_lines.append("")

    if categories["regression"]:
        report_lines.extend(["## Regressions (Real Data → TBD)", ""])
        for c in categories["regression"]:
            report_lines.append(f"- **{c['path']}:** was {_fmt_val(c['old'])}, now TBD")
        report_lines.append("")

    if categories["security"]:
        report_lines.extend(["## Security Changes", ""])
        for c in categories["security"]:
            report_lines.append(f"- **{c['path']}:** {_fmt_val(c['old'])} → {_fmt_val(c['new'])}")
        report_lines.append("")

    if categories["confidence"]:
        report_lines.extend(["## Confidence Level Changes", ""])
        for c in categories["confidence"]:
            report_lines.append(f"- **{c['path']}:** {_fmt_val(c['old'])} → {_fmt_val(c['new'])}")
        report_lines.append("")

    other = categories["changed"] + categories["added"] + categories["removed"]
    if other:
        report_lines.extend(["## Other Changes", ""])
        for c in other:
            if c["type"] == "added":
                report_lines.append(f"- **{c['path']}:** *(added)* {_fmt_val(c['new'])}")
            elif c["type"] == "removed":
                report_lines.append(f"- **{c['path']}:** *(removed)* was {_fmt_val(c['old'])}")
            else:
                report_lines.append(f"- **{c['path']}:** {_fmt_val(c['old'])} → {_fmt_val(c['new'])}")
        report_lines.append("")

    report_lines.extend(["---", "", f"*Generated by SPIKE-executor diff-research*"])

    _ensure_artifacts()
    report_path = f"{ARTIFACTS}/Research-Delta-{project}.md"
    Path(report_path).write_text("\n".join(report_lines) + "\n")
    typer.echo(f"[{project}] Research delta report: {report_path}")
    typer.echo(f"[{project}] Total changes: {len(changes)}")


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
