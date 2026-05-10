# Pre-Score Estimate: AutoGluon
**Date:** 2026-05-10
**Status:** ESTIMATED (from research findings, not cluster tests)

---

## Overall Score: 81/100 — **GO**

### UBI (weight: 25, weighted: 20.83)

| Check | Score | Level | Reason |
|-------|-------|-------|--------|
| ubi_base_image | 2/3 | Partial | Dockerfile complexity is Moderate |
| ubi_package_deps | 2/3 | Partial | 0 package(s) need alternatives |
| ubi_multi_arch | 3/3 | Full Pass | Both x86_64 and aarch64 feasible |
| ubi_dockerfile | 3/3 | Full Pass | Sample Dockerfile present and complexity manageable |

### OPERATOR (weight: 20, weighted: 15.56)

| Check | Score | Level | Reason |
|-------|-------|-------|--------|
| operator_dsc_cr | 2/3 | Partial | DSC mapping strategy identified: autogluon would integrate as a notebook image, custom servin |
| operator_rbac | 3/3 | Full Pass | Namespace-scoped RBAC |
| operator_olm | 2/3 | Partial | OLM packaging: not applicable — autogluon has no operator to package. would |

### SECURITY (weight: 30, weighted: 27.5)

| Check | Score | Level | Reason |
|-------|-------|-------|--------|
| sec_rootless | 3/3 | Full Pass | Rootless execution feasible |
| sec_cve_scan | 3/3 | Full Pass | No known CVEs or vulnerable dependencies |
| sec_fips_crypto | 3/3 | Full Pass | FIPS compatible, no deprecated crypto |
| sec_airgap | 2/3 | Partial | No non-overridable URLs (airgap not explicitly confirmed) |

### HARDWARE (weight: 25, weighted: 16.67)

| Check | Score | Level | Reason |
|-------|-------|-------|--------|
| hw_gpu_alloc | 3/3 | Full Pass | GPU Operator compatible |
| hw_prometheus | 0/3 | Fail | No Prometheus metrics |
| hw_s3_storage | 3/3 | Full Pass | S3 storage supported |

## Scoring Criteria Reference

- **ubi_base_image** (2/3): Builds on UBI but requires additional repos or build workarounds
- **ubi_package_deps** (2/3): 1-2 packages need RPM building or alternatives
- **ubi_multi_arch** (3/3): x86_64 and aarch64 builds verified
- **ubi_dockerfile** (3/3): Complete buildable Dockerfile passes podman build
- **operator_dsc_cr** (2/3): DSC integration path identified, details pending
- **operator_rbac** (3/3): Namespace-scoped RBAC, no cluster-admin needed
- **operator_olm** (2/3): Can be packaged for OLM with moderate effort
- **sec_rootless** (3/3): Runs as non-root under restricted-v2 SCC
- **sec_cve_scan** (3/3): No critical/high CVEs in image or dependencies
- **sec_fips_crypto** (3/3): Uses FIPS-validated crypto providers (OpenSSL/RHEL)
- **sec_airgap** (2/3): External URLs exist but all overridable via config
- **hw_gpu_alloc** (3/3): Works with nvidia.com/gpu resource requests via GPU Operator
- **hw_prometheus** (0/3): No metrics endpoint
- **hw_s3_storage** (3/3): Native S3/MinIO model storage with configurable endpoint

---

**Note:** These scores are ESTIMATES derived from research findings.
Actual scores may differ after cluster testing.
