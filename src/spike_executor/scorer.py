"""Rubric-based scoring for SPIKE test results.

Each check is scored on a 0-3 scale:
  3 = Full Pass (production-ready)
  2 = Partial (works with minor gaps)
  1 = Minimal (significant gaps, feasible with effort)
  0 = Fail (fundamental blocker)

Domain score = sum(check_scores) / (num_checks * 3) * domain_weight
Total = sum(domain_scores), max 100

Decision bands:
  - GO:    score >= 80
  - PIVOT: score >= 55
  - NO-GO: score < 55

Critical failure gate:
  If ANY check in the security domain scores 0, the decision cannot be GO.
"""

RUBRIC_LEVELS = {3: "Full Pass", 2: "Partial", 1: "Minimal", 0: "Fail"}

DOMAIN_WEIGHTS: dict[str, dict] = {
    "ubi": {
        "weight": 25,
        "checks": {
            "ubi_base_image": {
                3: "UBI image pulls, runs, and pod reaches Ready state",
                2: "Image pulls but requires non-default entrypoint or config",
                1: "Image pulls but fails to run (missing deps)",
                0: "Image not available on UBI or pull fails",
            },
            "ubi_package_deps": {
                3: "All required packages available in UBI repos",
                2: "Most packages available, minor alternatives needed",
                1: "Significant package gaps requiring custom builds",
                0: "Critical dependencies unavailable on UBI",
            },
            "ubi_multi_arch": {
                3: "Builds and runs on x86_64 and aarch64",
                2: "Runs on x86_64 only, aarch64 feasible with effort",
                1: "x86_64 only, aarch64 blocked by dependencies",
                0: "Cannot build on any supported architecture",
            },
            "ubi_dockerfile": {
                3: "Dockerfile builds from UBI base without modification",
                2: "Minor Dockerfile changes needed (entrypoint, env vars)",
                1: "Major Dockerfile restructuring required",
                0: "Cannot build from UBI base",
            },
        },
    },
    "operator": {
        "weight": 20,
        "checks": {
            "operator_dsc_cr": {
                3: "Component registers in DSC CR and reconciles correctly",
                2: "Registers but requires manual configuration steps",
                1: "Partial registration, significant manual setup needed",
                0: "Cannot integrate with DSC/operator framework",
            },
            "operator_rbac": {
                3: "Namespace-scoped RBAC works with least-privilege",
                2: "Works but requires broader permissions than ideal",
                1: "Requires cluster-scoped permissions (security concern)",
                0: "RBAC model incompatible with OpenShift patterns",
            },
            "operator_olm": {
                3: "OLM subscription and CatalogSource work correctly",
                2: "OLM works with manual CatalogSource configuration",
                1: "OLM integration requires significant custom packaging",
                0: "Cannot be distributed via OLM",
            },
        },
    },
    "security": {
        "weight": 30,
        "checks": {
            "sec_rootless": {
                3: "Runs as non-root under restricted-v2 SCC",
                2: "Runs non-root but needs specific UID/GID configuration",
                1: "Requires restricted SCC (not restricted-v2)",
                0: "Requires root or privileged SCC",
            },
            "sec_cve_scan": {
                3: "No critical or high CVEs in container image",
                2: "High CVEs present but have upstream patches pending",
                1: "Critical CVEs present with known mitigations",
                0: "Critical CVEs with no available fixes",
            },
            "sec_fips_crypto": {
                3: "FIPS-compatible crypto provider verified in container",
                2: "FIPS provider available but not default, configurable",
                1: "Partial FIPS support, some operations non-compliant",
                0: "No FIPS support, uses non-compliant crypto",
            },
            "sec_airgap": {
                3: "No hardcoded external URLs, fully air-gap safe",
                2: "External URLs present but configurable/overridable",
                1: "Some hardcoded URLs, partial air-gap with workarounds",
                0: "Requires internet access, cannot run disconnected",
            },
        },
    },
    "hardware": {
        "weight": 25,
        "checks": {
            "hw_gpu_alloc": {
                3: "GPU allocation via nvidia.com/gpu works correctly",
                2: "GPU works but requires specific driver/operator version",
                1: "GPU scheduling works but with resource contention issues",
                0: "GPU allocation fails or is unsupported",
            },
            "hw_prometheus": {
                3: "Prometheus metrics exposed in standard exposition format",
                2: "Metrics exposed but require custom scrape config",
                1: "Partial metrics, key indicators missing",
                0: "No metrics endpoint or incompatible format",
            },
            "hw_s3_storage": {
                3: "S3/MinIO model storage loads and serves correctly",
                2: "S3 works but requires specific credential configuration",
                1: "S3 connectivity works but model loading has issues",
                0: "Cannot connect to S3-compatible storage",
            },
        },
    },
}

DOMAIN_CHECK_MAP: dict[str, list[str]] = {
    domain: list(config["checks"].keys())
    for domain, config in DOMAIN_WEIGHTS.items()
}


def _normalize_results(results_dict: dict) -> dict[str, int]:
    """Convert results to rubric scores (0-3).

    Accepts both boolean (True/False → 3/0) and integer (0-3) values.
    """
    normalized: dict[str, int] = {}
    for key, value in results_dict.items():
        if isinstance(value, bool):
            normalized[key] = 3 if value else 0
        elif isinstance(value, (int, float)):
            normalized[key] = max(0, min(3, int(value)))
        else:
            normalized[key] = 0
    return normalized


def calculate_domain_scores(results_dict: dict) -> dict[str, dict]:
    """Calculate per-domain scores from test results.

    Accepts both boolean (True/False) and rubric (0-3) values.

    Returns a dict keyed by domain name, each containing:
      - checks: list of per-check score details
      - raw_score: sum of check scores
      - max_score: maximum possible (num_checks * 3)
      - weight: domain weight
      - weighted_score: weighted score contribution (float)
      - level: overall domain rubric level description
    """
    scores = _normalize_results(results_dict)
    domain_scores: dict[str, dict] = {}

    for domain, config in DOMAIN_WEIGHTS.items():
        checks_config = config["checks"]
        weight = config["weight"]
        check_details = []

        for check_name, rubric in checks_config.items():
            check_score = scores.get(check_name, 0)
            check_details.append({
                "name": check_name,
                "score": check_score,
                "level": RUBRIC_LEVELS[check_score],
                "description": rubric[check_score],
            })

        raw_score = sum(c["score"] for c in check_details)
        max_score = len(checks_config) * 3
        weighted = (raw_score / max_score) * weight if max_score > 0 else 0.0

        avg_score = raw_score / len(checks_config) if checks_config else 0
        if avg_score >= 2.5:
            level = "Full Pass"
        elif avg_score >= 1.5:
            level = "Partial"
        elif avg_score >= 0.5:
            level = "Minimal"
        else:
            level = "Fail"

        domain_scores[domain] = {
            "checks": check_details,
            "raw_score": raw_score,
            "max_score": max_score,
            "weight": weight,
            "weighted_score": round(weighted, 2),
            "level": level,
        }

    return domain_scores


def _check_security_gate(domain_scores: dict) -> bool:
    """Return True if any security check scored 0 (gate triggered)."""
    security = domain_scores.get("security", {})
    for check in security.get("checks", []):
        if check["score"] == 0:
            return True
    return False


def calculate_final_score(results_dict: dict) -> tuple[int, str]:
    """Score test results using rubric-based domain-weighted scoring.

    Returns (total_score_int, decision_string).
    """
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

    return score, decision


def estimate_from_research(findings: dict) -> dict[str, dict]:
    """Estimate per-check scores (0-3) from research findings alone.

    Returns {check_id: {"score": int, "reason": str}} for all 14 checks.
    """
    estimates: dict[str, dict] = {}

    ubi = findings.get("ubi_analysis", {})
    security = findings.get("security_analysis", {})
    hw = findings.get("hardware_analysis", {})
    perf = findings.get("performance", {})
    arch = findings.get("architecture", {})
    model = findings.get("model_ecosystem", {})
    operator = findings.get("operator_analysis", {})
    scan = security.get("code_security_scan", {})
    api_surface = arch.get("api_surface", {})

    # ── UBI Domain ──
    complexity = str(ubi.get("dockerfile_complexity", "TBD")).lower()
    sample_df = ubi.get("sample_dockerfile", "")
    has_dockerfile = sample_df and "TBD" not in str(sample_df)[:30]
    if complexity == "simple":
        estimates["ubi_base_image"] = {"score": 3, "reason": "Dockerfile complexity is Simple"}
    elif complexity == "moderate":
        estimates["ubi_base_image"] = {"score": 2, "reason": "Dockerfile complexity is Moderate"}
    elif complexity in ("complex", "requires-rewrite"):
        estimates["ubi_base_image"] = {"score": 1, "reason": f"Dockerfile complexity is {complexity}"}
    else:
        estimates["ubi_base_image"] = {"score": 0, "reason": "Dockerfile complexity unknown (TBD)"}

    pkg_gaps = ubi.get("package_gaps", [])
    pkg_mapping = ubi.get("package_mapping", [])
    unavailable = [p for p in pkg_mapping if isinstance(p, dict) and not p.get("available_in_ubi", True)]
    if isinstance(pkg_gaps, list) and len(pkg_gaps) == 0 and len(unavailable) == 0:
        estimates["ubi_package_deps"] = {"score": 3, "reason": "No package gaps identified"}
    elif len(unavailable) <= 2:
        estimates["ubi_package_deps"] = {"score": 2, "reason": f"{len(unavailable)} package(s) need alternatives"}
    elif len(unavailable) <= 5:
        estimates["ubi_package_deps"] = {"score": 1, "reason": f"{len(unavailable)} packages unavailable in UBI"}
    else:
        estimates["ubi_package_deps"] = {"score": 0, "reason": f"{len(unavailable)} packages unavailable"}

    arch_analysis = ubi.get("arch_analysis", {})
    x86 = arch_analysis.get("x86_64", {})
    aarch = arch_analysis.get("aarch64", {})
    if x86.get("feasible") and aarch.get("feasible"):
        estimates["ubi_multi_arch"] = {"score": 3, "reason": "Both x86_64 and aarch64 feasible"}
    elif x86.get("feasible") and not aarch.get("feasible", False):
        estimates["ubi_multi_arch"] = {"score": 2, "reason": "x86_64 feasible, aarch64 not confirmed"}
    elif x86.get("feasible"):
        estimates["ubi_multi_arch"] = {"score": 1, "reason": "x86_64 only"}
    else:
        estimates["ubi_multi_arch"] = {"score": 0, "reason": "Architecture feasibility unknown"}

    if has_dockerfile and complexity in ("simple", "moderate"):
        estimates["ubi_dockerfile"] = {"score": 3, "reason": "Sample Dockerfile present and complexity manageable"}
    elif has_dockerfile:
        estimates["ubi_dockerfile"] = {"score": 2, "reason": "Sample Dockerfile present but complex"}
    elif complexity != "tbd":
        estimates["ubi_dockerfile"] = {"score": 1, "reason": "No sample Dockerfile but path identified"}
    else:
        estimates["ubi_dockerfile"] = {"score": 0, "reason": "No Dockerfile and no feasibility assessment"}

    # ── Operator Domain ──
    dsc = str(operator.get("dsc_mapping_strategy", "TBD")).lower()
    if dsc != "tbd" and "incompatible" not in dsc:
        estimates["operator_dsc_cr"] = {"score": 2, "reason": f"DSC mapping strategy identified: {dsc[:60]}"}
    elif dsc == "tbd":
        estimates["operator_dsc_cr"] = {"score": 1, "reason": "DSC mapping strategy not yet defined"}
    else:
        estimates["operator_dsc_cr"] = {"score": 0, "reason": "DSC mapping incompatible"}

    rbac = str(operator.get("rbac_requirements", "TBD")).lower()
    if "namespace" in rbac and "cluster" not in rbac:
        estimates["operator_rbac"] = {"score": 3, "reason": "Namespace-scoped RBAC"}
    elif rbac != "tbd":
        estimates["operator_rbac"] = {"score": 2, "reason": f"RBAC requirements: {rbac[:60]}"}
    else:
        estimates["operator_rbac"] = {"score": 1, "reason": "RBAC requirements unknown"}

    olm = str(operator.get("olm_packaging", "TBD")).lower()
    if olm != "tbd" and "cannot" not in olm:
        estimates["operator_olm"] = {"score": 2, "reason": f"OLM packaging: {olm[:60]}"}
    elif olm == "tbd":
        estimates["operator_olm"] = {"score": 1, "reason": "OLM packaging not assessed"}
    else:
        estimates["operator_olm"] = {"score": 0, "reason": "Cannot be packaged for OLM"}

    # ── Security Domain ──
    rootless = security.get("rootless_feasible")
    if rootless is True:
        estimates["sec_rootless"] = {"score": 3, "reason": "Rootless execution feasible"}
    elif rootless is False:
        estimates["sec_rootless"] = {"score": 0, "reason": "Rootless execution not feasible"}
    else:
        estimates["sec_rootless"] = {"score": 1, "reason": "Rootless feasibility unknown"}

    cves = security.get("known_cves", [])
    vuln_deps = scan.get("dependency_risk", {}).get("known_vulnerable_deps", [])
    real_cves = [c for c in cves if isinstance(c, dict) and c.get("cve_id", "TBD") != "TBD"] if isinstance(cves, list) else []
    real_vulns = [v for v in vuln_deps if isinstance(v, dict) and v.get("package", "TBD") != "TBD"] if isinstance(vuln_deps, list) else []
    critical_cves = [c for c in real_cves if isinstance(c, dict) and str(c.get("severity", "")).lower() == "critical"]
    if not real_cves and not real_vulns:
        estimates["sec_cve_scan"] = {"score": 3, "reason": "No known CVEs or vulnerable dependencies"}
    elif not critical_cves:
        estimates["sec_cve_scan"] = {"score": 2, "reason": f"{len(real_cves)} CVE(s), {len(real_vulns)} vulnerable dep(s), no critical"}
    else:
        estimates["sec_cve_scan"] = {"score": 0, "reason": f"{len(critical_cves)} critical CVE(s) found"}

    fips = security.get("fips_compatible")
    crypto = scan.get("crypto_assessment", {})
    deprecated = crypto.get("deprecated_algorithms", [])
    if fips is True and not deprecated:
        estimates["sec_fips_crypto"] = {"score": 3, "reason": "FIPS compatible, no deprecated crypto"}
    elif fips is True:
        estimates["sec_fips_crypto"] = {"score": 2, "reason": "FIPS compatible but deprecated algorithms found"}
    elif fips is False and deprecated:
        estimates["sec_fips_crypto"] = {"score": 0, "reason": "Not FIPS compatible with deprecated crypto"}
    elif fips is False:
        estimates["sec_fips_crypto"] = {"score": 1, "reason": "Not FIPS compatible"}
    else:
        estimates["sec_fips_crypto"] = {"score": 1, "reason": "FIPS compatibility unknown"}

    airgap = security.get("airgap_ready")
    hardcoded = scan.get("hardcoded_urls", [])
    non_overridable = [u for u in hardcoded if isinstance(u, dict) and u.get("url", "TBD") != "TBD" and not u.get("overridable", False)]
    if airgap is True and not non_overridable:
        estimates["sec_airgap"] = {"score": 3, "reason": "Air-gap ready, no non-overridable URLs"}
    elif not non_overridable:
        estimates["sec_airgap"] = {"score": 2, "reason": "No non-overridable URLs (airgap not explicitly confirmed)"}
    elif len(non_overridable) <= 3:
        estimates["sec_airgap"] = {"score": 1, "reason": f"{len(non_overridable)} non-overridable hardcoded URL(s)"}
    else:
        estimates["sec_airgap"] = {"score": 0, "reason": f"{len(non_overridable)} non-overridable hardcoded URLs"}

    # ── Hardware Domain ──
    gpu_compat = hw.get("gpu_operator_compatible")
    gpu_req = str(perf.get("gpu_required", "")).lower()
    if gpu_compat is True:
        estimates["hw_gpu_alloc"] = {"score": 3, "reason": "GPU Operator compatible"}
    elif gpu_req == "false":
        estimates["hw_gpu_alloc"] = {"score": 3, "reason": "GPU not required"}
    elif gpu_compat is False:
        estimates["hw_gpu_alloc"] = {"score": 0, "reason": "GPU Operator not compatible"}
    else:
        estimates["hw_gpu_alloc"] = {"score": 1, "reason": "GPU compatibility unknown"}

    prom = hw.get("prometheus_metrics")
    metrics_ep = api_surface.get("health_endpoints", {}).get("metrics_endpoint", False) if isinstance(api_surface.get("health_endpoints"), dict) else False
    if prom is True or metrics_ep:
        estimates["hw_prometheus"] = {"score": 3, "reason": "Prometheus metrics available"}
    elif prom is False:
        estimates["hw_prometheus"] = {"score": 0, "reason": "No Prometheus metrics"}
    else:
        estimates["hw_prometheus"] = {"score": 1, "reason": "Metrics status unknown"}

    s3 = hw.get("s3_storage_support")
    model_s3 = model.get("model_loading", {}).get("supports_s3", False) if isinstance(model.get("model_loading"), dict) else False
    if s3 is True or model_s3:
        estimates["hw_s3_storage"] = {"score": 3, "reason": "S3 storage supported"}
    elif s3 is False:
        estimates["hw_s3_storage"] = {"score": 0, "reason": "No S3 storage support"}
    else:
        estimates["hw_s3_storage"] = {"score": 1, "reason": "S3 support unknown"}

    return estimates
