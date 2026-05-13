# SPIKE Jira Tickets: gRPC

**Created:** 2026-05-13
**Jira URL:** https://stage-redhat.atlassian.net
**Total:** 10

| # | Key | Type | Summary | Status | URL |
|---|-----|------|---------|--------|-----|

| 1 | RHOAIENG-56934 | Epic | gRPC Community Assessment | Created | [RHOAIENG-56934](https://stage-redhat.atlassian.net/browse/RHOAIENG-56934) |

| 2 | RHOAIENG-56935 | Story | Community health audit | Created | [RHOAIENG-56935](https://stage-redhat.atlassian.net/browse/RHOAIENG-56935) |

| 3 | RHOAIENG-56936 | Story | Architecture review | Created | [RHOAIENG-56936](https://stage-redhat.atlassian.net/browse/RHOAIENG-56936) |

| 4 | RHOAIENG-56937 | Story | License compliance check | Created | [RHOAIENG-56937](https://stage-redhat.atlassian.net/browse/RHOAIENG-56937) |

| 5 | RHOAIENG-56938 | Story | Ecosystem intelligence analysis | Created | [RHOAIENG-56938](https://stage-redhat.atlassian.net/browse/RHOAIENG-56938) |

| 6 | RHOAIENG-56939 | Epic | gRPC RHOAI Integration | Created | [RHOAIENG-56939](https://stage-redhat.atlassian.net/browse/RHOAIENG-56939) |

| 7 | RHOAIENG-56940 | Story | UBI feasibility analysis | Created | [RHOAIENG-56940](https://stage-redhat.atlassian.net/browse/RHOAIENG-56940) |

| 8 | RHOAIENG-56941 | Story | Operator integration design | Created | [RHOAIENG-56941](https://stage-redhat.atlassian.net/browse/RHOAIENG-56941) |

| 9 | RHOAIENG-56942 | Story | Security hardening review | Created | [RHOAIENG-56942](https://stage-redhat.atlassian.net/browse/RHOAIENG-56942) |

| 10 | RHOAIENG-56943 | Story | Hardware & MLOps synergy | Created | [RHOAIENG-56943](https://stage-redhat.atlassian.net/browse/RHOAIENG-56943) |


## Ticket Details


### RHOAIENG-56934: gRPC Community Assessment

- **Type:** Epic

- **Description:** ## Problem Statement

Red Hat cannot confidently integrate gRPC into RHOAI without first validating community health, license compatibility, and architectural fit.

---

## Desired Outcome

A clear understanding of gRPC's community viability, license risks, and Kubernetes-native architecture alignment for RHOAI integration.

---

## User Stories

- 1. Community health audit — assess gRPC's community health metrics (stars, forks, contributors, issue resolution time)
- 2. Architecture review — evaluate gRPC's Kubernetes-native patterns and API compatibility
- 3. License compliance check — verify gRPC's license is compatible with Red Hat distribution
- 4. Ecosystem intelligence analysis — analyze gRPC's ecosystem signals including forks, collaboration opportunities, and user demand


- **Labels:** spike, spike-executor-auto-created, spike-executor-spike, gRPC



### RHOAIENG-56935: Community health audit

- **Type:** Story

- **Description:** ## User Story

**As a** RHOAI product manager, **I need to** assess gRPC's community health metrics (stars, forks, contributors, issue resolution time) **because** I need to evaluate the long-term viability and support risk of depending on this upstream project

---

## Acceptance Criteria

- [ ] GitHub metrics (stars, forks, contributors) are documented
- [ ] Issue resolution cadence is measured (median close time)
- [ ] Community health assessment (Healthy/At Risk/Declining) is recorded

---

## Functional Requirements

- Collect gRPC GitHub repository metrics
- Analyze contributor diversity and bus-factor risk

## Non-Functional Requirements

- Data must be from the upstream canonical repository


- **Labels:** spike, spike-executor-auto-created, spike-executor-spike, gRPC



### RHOAIENG-56936: Architecture review

- **Type:** Story

- **Description:** ## User Story

**As a** RHOAI platform engineer, **I need to** evaluate gRPC's Kubernetes-native patterns and API compatibility **because** I need to determine if the runtime can integrate with KServe and the RHOAI operator framework

---

## Acceptance Criteria

- [ ] Kubernetes deployment model is documented (Deployment, StatefulSet, Operator)
- [ ] API compatibility with KServe V2 protocol is assessed
- [ ] Container runtime requirements are identified

---

## Functional Requirements

- Map gRPC deployment architecture to OpenShift patterns
- Identify required CRDs and API surfaces

## Non-Functional Requirements

- Architecture assessment must cover multi-tenancy implications


- **Labels:** spike, spike-executor-auto-created, spike-executor-spike, gRPC



### RHOAIENG-56937: License compliance check

- **Type:** Story

- **Description:** ## User Story

**As a** RHOAI legal/compliance reviewer, **I need to** verify gRPC's license is compatible with Red Hat distribution **because** Red Hat cannot ship components with incompatible licenses

---

## Acceptance Criteria

- [ ] License type is identified and documented
- [ ] Compatibility with Red Hat distribution is confirmed or flagged
- [ ] Transitive dependency licenses are reviewed

---

## Functional Requirements

- Identify gRPC's primary license
- Scan for license conflicts in dependency tree

## Non-Functional Requirements

- Must comply with Red Hat legal requirements for OOTB runtimes


- **Labels:** spike, spike-executor-auto-created, spike-executor-spike, gRPC



### RHOAIENG-56938: Ecosystem intelligence analysis

- **Type:** Story

- **Description:** ## User Story

**As a** RHOAI platform engineer, **I need to** analyze gRPC's ecosystem signals including forks, collaboration opportunities, and user demand **because** I need to understand the broader ecosystem landscape and identify strategic collaboration or contribution opportunities

---

## Acceptance Criteria

- [ ] Notable forks with active development are identified
- [ ] Upstream collaboration opportunities (issues/PRs) relevant to RHOAI are cataloged
- [ ] Issue demand analysis (feature requests vs bugs) is documented
- [ ] Good-first-issue opportunities relevant to Red Hat are listed

---

## Functional Requirements

- Analyze gRPC fork landscape for major players
- Search for collaboration signals in related projects (KServe, Kubernetes)

## Non-Functional Requirements

- Focus on forks and issues relevant to Kubernetes, containers, and model serving


- **Labels:** spike, spike-executor-auto-created, spike-executor-spike, gRPC



### RHOAIENG-56939: gRPC RHOAI Integration

- **Type:** Epic

- **Description:** ## Problem Statement

There is no validated evidence that gRPC can run securely on OpenShift with UBI base images, RHOAI operator management, and enterprise hardening.

---

## Desired Outcome

Verified feasibility of running gRPC on RHOAI with UBI images, restricted-v2 SCC, FIPS compliance, GPU support, and operator lifecycle management.

---

## User Stories

- 1. UBI feasibility analysis — determine if gRPC can be rebuilt on UBI base images
- 2. Operator integration design — design gRPC's integration with the RHOAI operator and OLM
- 3. Security hardening review — validate gRPC can run under enterprise security constraints
- 4. Hardware & MLOps synergy — verify gRPC's GPU support, observability, and storage integration


- **Labels:** spike, spike-executor-auto-created, spike-executor-spike, gRPC



### RHOAIENG-56940: UBI feasibility analysis

- **Type:** Story

- **Description:** ## User Story

**As a** RHOAI build engineer, **I need to** determine if gRPC can be rebuilt on UBI base images **because** all RHOAI components must ship on UBI for support and security compliance

---

## Acceptance Criteria

- [ ] UBI base image tier (ubi-minimal/ubi-micro) is selected
- [ ] Package dependency gaps on UBI are identified
- [ ] Multi-architecture feasibility (x86_64, aarch64) is assessed
- [ ] Dockerfile builds successfully from UBI base

---

## Functional Requirements

- Analyze gRPC's Dockerfile for UBI compatibility
- Identify missing system packages in UBI repositories

## Non-Functional Requirements

- Must target UBI 9 (ubi9/ubi-minimal or ubi9/ubi-micro)


- **Labels:** spike, spike-executor-auto-created, spike-executor-spike, gRPC



### RHOAIENG-56941: Operator integration design

- **Type:** Story

- **Description:** ## User Story

**As a** RHOAI operator developer, **I need to** design gRPC's integration with the RHOAI operator and OLM **because** RHOAI components must be managed through the DataScienceCluster CR and operator lifecycle

---

## Acceptance Criteria

- [ ] DSC component mapping is defined
- [ ] RBAC requirements (ServiceAccount, Role, RoleBinding) are documented
- [ ] OLM subscription and CatalogSource readiness is verified

---

## Functional Requirements

- Define DSC CR integration point for the new component
- Document required RBAC permissions

## Non-Functional Requirements

- Must follow namespace-scoped RBAC (no cluster-admin)


- **Labels:** spike, spike-executor-auto-created, spike-executor-spike, gRPC



### RHOAIENG-56942: Security hardening review

- **Type:** Story

- **Description:** ## User Story

**As a** RHOAI security engineer, **I need to** validate gRPC can run under enterprise security constraints **because** RHOAI components must meet restricted-v2 SCC, FIPS, CVE, and air-gap requirements

---

## Acceptance Criteria

- [ ] Runs as non-root under restricted-v2 SCC
- [ ] No critical/high CVEs in container image
- [ ] FIPS-compatible crypto provider available
- [ ] No hardcoded external URLs (air-gap safe)

---

## Functional Requirements

- Run rootless execution test under restricted-v2 SCC
- Scan container image for CVEs
- Verify FIPS OpenSSL provider in container

## Non-Functional Requirements

- Must pass Red Hat security hardening checklist for OOTB runtimes


- **Labels:** spike, spike-executor-auto-created, spike-executor-spike, gRPC



### RHOAIENG-56943: Hardware & MLOps synergy

- **Type:** Story

- **Description:** ## User Story

**As a** RHOAI ML platform engineer, **I need to** verify gRPC's GPU support, observability, and storage integration **because** enterprise ML workloads require GPU scheduling, Prometheus metrics, and S3-compatible model storage

---

## Acceptance Criteria

- [ ] GPU allocation via nvidia.com/gpu resource requests works
- [ ] Prometheus metrics endpoint is exposed and scrapeable
- [ ] S3/MinIO model storage connectivity is validated

---

## Functional Requirements

- Test GPU pod scheduling with NVIDIA GPU Operator
- Verify Prometheus exposition format on metrics endpoint
- Test model loading from S3-compatible storage

## Non-Functional Requirements

- Metrics must integrate with OpenShift monitoring stack


- **Labels:** spike, spike-executor-auto-created, spike-executor-spike, gRPC



---

*Generated by SPIKE-executor for project gRPC*
