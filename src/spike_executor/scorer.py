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
