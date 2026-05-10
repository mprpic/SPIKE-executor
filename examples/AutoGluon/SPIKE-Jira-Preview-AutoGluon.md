# SPIKE Jira Preview: AutoGluon (SPIKE)

**Date:** 2026-05-10
**Total Issues:** 10

> **This is a preview only. No Jira tickets have been created.**
> Review the structure below, then say "Create SPIKE Jiras" to create them.

---


## EPIC: AutoGluon Community Assessment

**Problem Statement:** Red Hat cannot confidently integrate AutoGluon into RHOAI without first validating community health, license compatibility, and architectural fit.
**Desired Outcome:** A clear understanding of AutoGluon's community viability, license risks, and Kubernetes-native architecture alignment for RHOAI integration.
**Labels:** spike, AutoGluon


### User Story 1: Community health audit

**As a** RHOAI product manager, **I need to** assess AutoGluon's community health metrics (stars, forks, contributors, issue resolution time) **because** I need to evaluate the long-term viability and support risk of depending on this upstream project

**Acceptance Criteria:**

- [ ] GitHub metrics (stars, forks, contributors) are documented

- [ ] Issue resolution cadence is measured (median close time)

- [ ] Community health assessment (Healthy/At Risk/Declining) is recorded


**Functional Requirements:**

- Collect AutoGluon GitHub repository metrics

- Analyze contributor diversity and bus-factor risk


**Non-Functional Requirements:**

- Data must be from the upstream canonical repository



### User Story 2: Architecture review

**As a** RHOAI platform engineer, **I need to** evaluate AutoGluon's Kubernetes-native patterns and API compatibility **because** I need to determine if the runtime can integrate with KServe and the RHOAI operator framework

**Acceptance Criteria:**

- [ ] Kubernetes deployment model is documented (Deployment, StatefulSet, Operator)

- [ ] API compatibility with KServe V2 protocol is assessed

- [ ] Container runtime requirements are identified


**Functional Requirements:**

- Map AutoGluon deployment architecture to OpenShift patterns

- Identify required CRDs and API surfaces


**Non-Functional Requirements:**

- Architecture assessment must cover multi-tenancy implications



### User Story 3: License compliance check

**As a** RHOAI legal/compliance reviewer, **I need to** verify AutoGluon's license is compatible with Red Hat distribution **because** Red Hat cannot ship components with incompatible licenses

**Acceptance Criteria:**

- [ ] License type is identified and documented

- [ ] Compatibility with Red Hat distribution is confirmed or flagged

- [ ] Transitive dependency licenses are reviewed


**Functional Requirements:**

- Identify AutoGluon's primary license

- Scan for license conflicts in dependency tree


**Non-Functional Requirements:**

- Must comply with Red Hat legal requirements for OOTB runtimes



### User Story 4: Ecosystem intelligence analysis

**As a** RHOAI platform engineer, **I need to** analyze AutoGluon's ecosystem signals including forks, collaboration opportunities, and user demand **because** I need to understand the broader ecosystem landscape and identify strategic collaboration or contribution opportunities

**Acceptance Criteria:**

- [ ] Notable forks with active development are identified

- [ ] Upstream collaboration opportunities (issues/PRs) relevant to RHOAI are cataloged

- [ ] Issue demand analysis (feature requests vs bugs) is documented

- [ ] Good-first-issue opportunities relevant to Red Hat are listed


**Functional Requirements:**

- Analyze AutoGluon fork landscape for major players

- Search for collaboration signals in related projects (KServe, Kubernetes)


**Non-Functional Requirements:**

- Focus on forks and issues relevant to Kubernetes, containers, and model serving




## EPIC: AutoGluon RHOAI Integration

**Problem Statement:** There is no validated evidence that AutoGluon can run securely on OpenShift with UBI base images, RHOAI operator management, and enterprise hardening.
**Desired Outcome:** Verified feasibility of running AutoGluon on RHOAI with UBI images, restricted-v2 SCC, FIPS compliance, GPU support, and operator lifecycle management.
**Labels:** spike, AutoGluon


### User Story 1: UBI feasibility analysis

**As a** RHOAI build engineer, **I need to** determine if AutoGluon can be rebuilt on UBI base images **because** all RHOAI components must ship on UBI for support and security compliance

**Acceptance Criteria:**

- [ ] UBI base image tier (ubi-minimal/ubi-micro) is selected

- [ ] Package dependency gaps on UBI are identified

- [ ] Multi-architecture feasibility (x86_64, aarch64) is assessed

- [ ] Dockerfile builds successfully from UBI base


**Functional Requirements:**

- Analyze AutoGluon's Dockerfile for UBI compatibility

- Identify missing system packages in UBI repositories


**Non-Functional Requirements:**

- Must target UBI 9 (ubi9/ubi-minimal or ubi9/ubi-micro)



### User Story 2: Operator integration design

**As a** RHOAI operator developer, **I need to** design AutoGluon's integration with the RHOAI operator and OLM **because** RHOAI components must be managed through the DataScienceCluster CR and operator lifecycle

**Acceptance Criteria:**

- [ ] DSC component mapping is defined

- [ ] RBAC requirements (ServiceAccount, Role, RoleBinding) are documented

- [ ] OLM subscription and CatalogSource readiness is verified


**Functional Requirements:**

- Define DSC CR integration point for the new component

- Document required RBAC permissions


**Non-Functional Requirements:**

- Must follow namespace-scoped RBAC (no cluster-admin)



### User Story 3: Security hardening review

**As a** RHOAI security engineer, **I need to** validate AutoGluon can run under enterprise security constraints **because** RHOAI components must meet restricted-v2 SCC, FIPS, CVE, and air-gap requirements

**Acceptance Criteria:**

- [ ] Runs as non-root under restricted-v2 SCC

- [ ] No critical/high CVEs in container image

- [ ] FIPS-compatible crypto provider available

- [ ] No hardcoded external URLs (air-gap safe)


**Functional Requirements:**

- Run rootless execution test under restricted-v2 SCC

- Scan container image for CVEs

- Verify FIPS OpenSSL provider in container


**Non-Functional Requirements:**

- Must pass Red Hat security hardening checklist for OOTB runtimes



### User Story 4: Hardware & MLOps synergy

**As a** RHOAI ML platform engineer, **I need to** verify AutoGluon's GPU support, observability, and storage integration **because** enterprise ML workloads require GPU scheduling, Prometheus metrics, and S3-compatible model storage

**Acceptance Criteria:**

- [ ] GPU allocation via nvidia.com/gpu resource requests works

- [ ] Prometheus metrics endpoint is exposed and scrapeable

- [ ] S3/MinIO model storage connectivity is validated


**Functional Requirements:**

- Test GPU pod scheduling with NVIDIA GPU Operator

- Verify Prometheus exposition format on metrics endpoint

- Test model loading from S3-compatible storage


**Non-Functional Requirements:**

- Metrics must integrate with OpenShift monitoring stack





---

## Summary

| Type | Count |
|------|-------|
| Epics | 2 |
| User Stories | 8 |
| **Total** | **10** |

---

*Preview generated by SPIKE-executor for project AutoGluon*
