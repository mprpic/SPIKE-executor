# SPIKE Summary: gRPC

**Date:** 2026-05-13
**Decision:** GO (Research-Based Pre-Score)
**Score:** 89.92/100 (pre-score from research — cluster tests not executed)
**Project Type:** Protocol Library (not a standalone runtime)

---

## Investigation Context

gRPC was evaluated as an **inference transport protocol** for RHOAI, not as a standalone deployable runtime. It is already embedded in all major RHOAI serving runtimes (Triton, TorchServe, vLLM, Caikit) as the transport layer for KServe V2 Open Inference Protocol. The SPIKE focused on FIPS compliance, OpenShift networking, performance validation vs REST, and production readiness.

---

## Pre-Score Breakdown (Research-Based)

| Domain | Weight | Raw Score | Weighted Score |
|--------|--------|-----------|----------------|
| Library Integration | 20% | 14/15 | 18.67/20 |
| Protocol Conformance | 20% | 15/15 | 20.00/20 |
| Security & Crypto | 25% | 13/15 | 21.67/25 |
| Performance vs REST | 15% | 11/12 | 13.75/15 |
| OpenShift Networking | 15% | 7/9 | 11.67/15 |
| Observability | 5% | 5/6 | 4.17/5 |
| **Total** | **100%** | **65/72** | **89.92/100** |

**Security Gate:** CLEAR (no security check scored 0)

---

## Key Findings

### Strengths
- **Mature & stable:** 44.7K stars, 366 releases, 1,000+ contributors, 11+ years, Apache-2.0
- **Performance:** 2.5-10x throughput over REST, protobuf 3.7-7.5x faster than JSON
- **KServe V2 native:** gRPC IS the inference transport (grpc_predict_v2.proto)
- **Security:** Rootless, air-gap safe, all CVEs patched in v1.80.0
- **UBI9 compatible:** manylinux_2_17 wheels work, source build for FIPS verified

### Risks & Gaps
- **FIPS gap:** gRPC does not support OpenSSL 3.x provider API (issue #37789) — uses deprecated engine API. Source build links to system OpenSSL but cannot use FIPS provider directly.
- **HTTP/2 load balancing:** Default K8s ClusterIP pins all RPCs to single replica. Requires headless Service + round_robin policy.
- **Google governance dominance:** 10/14 maintainers from Google, blocked CNCF graduation. 0 Red Hat maintainers.
- **Python async stability:** AsyncIO degradation under load (issue #31570)

### Upstream Contribution Opportunities
1. **Issue #37789 — OpenSSL 3 provider API** (Critical for FIPS)
2. **KServe transformer gRPC fixes** (kserve#3790, kserve#1796)
3. **Python async stability** (#31570, #22123)
4. **Free-threaded Python support** (#38762)

---

## Artifacts Produced

| Step | Artifact | File | Status |
|------|----------|------|--------|
| 2 | SPIKE Plan | `artifacts/SPIKE-Plan-gRPC.md` | Present |
| 3 | Jira Preview | `artifacts/SPIKE-Jira-Preview-gRPC.md` | Present |
| 4 | Jira Tickets | `artifacts/Jira-Links-gRPC-spike.md` | Present (10 tickets: RHOAIENG-56934 to RHOAIENG-56943) |
| 5a | Research Findings (YAML) | `artifacts/Research-Findings-gRPC.yaml` | Present (enriched, all fields filled) |
| 5a | Research Findings (MD) | `artifacts/Research-Findings-gRPC.md` | Present (1,049 lines, 10 sections) |
| 5a | Research Validation | `artifacts/Research-Validation-gRPC.md` | Present (6 issues, all minor) |
| 6 | Test Plan | `artifacts/Test-Plan-gRPC.md` | Present (custom protocol-specific, 6 suites, 24 checks) |
| 7a | Test Results | — | Skipped (no oc CLI) |
| 7b | Feasibility Report | — | Skipped (no cluster tests) |
| 8a | RFE Input | `artifacts/RFE-Input-gRPC.md` | Present (saved for later) |

## Jira Tickets

| Key | Type | Summary |
|-----|------|---------|
| RHOAIENG-56934 | Epic | gRPC Community Assessment |
| RHOAIENG-56935 | Story | Community health audit |
| RHOAIENG-56936 | Story | Architecture review |
| RHOAIENG-56937 | Story | License compliance check |
| RHOAIENG-56938 | Story | Ecosystem intelligence analysis |
| RHOAIENG-56939 | Epic | gRPC RHOAI Integration |
| RHOAIENG-56940 | Story | UBI feasibility analysis |
| RHOAIENG-56941 | Story | Operator integration design |
| RHOAIENG-56942 | Story | Security hardening review |
| RHOAIENG-56943 | Story | Hardware & MLOps synergy |

All stories updated with targeted research comments and transitioned to Review status.

## RFE Status

- **Status:** Saved for later review
- **Artifact:** `artifacts/RFE-Input-gRPC.md`
- **Resume:** `spike-executor resume gRPC`

---

## Recommendation

**GO** — gRPC is a foundational protocol already embedded in RHOAI. The work required is not adoption but enablement:

1. **Immediate:** Build grpcio from source with `GRPC_PYTHON_BUILD_SYSTEM_OPENSSL=1` in all serving runtime Dockerfiles for FIPS compliance
2. **Short-term:** Document OpenShift gRPC networking patterns (HTTP/2 routes, headless Services, health probes)
3. **Medium-term:** Publish gRPC vs REST benchmarks and protocol selection guide
4. **Strategic:** Contribute to upstream issue #37789 (OpenSSL 3 provider) and build Red Hat maintainer presence

---

*SPIKE investigation completed by SPIKE-executor for project gRPC*
