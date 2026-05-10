# SPIKE Investigation Plan: AutoGluon

**Date:** 2026-05-10
**Community URL:** https://github.com/AutoGluon
**License:** TBD
**Timeline:** 10 days

---

## Phase 1: Community Health & Project Discovery

### 1.1 Community Health
Evaluate GitHub stars, fork velocity, open issue resolution time, and contributor diversity. Ensure the project is not reliant on a single vendor or fading into obscurity.

- **Repository:** https://github.com/AutoGluon
- **License:** TBD
- **Key Metrics to Assess:** Stars, forks, monthly commits, contributor count, issue close time

### 1.2 Architectural Fit
Map the project's architecture against standard Kubernetes patterns and evaluate if its APIs align with modern AI workflows (e.g., OpenAI-compatible endpoints, KServe V2 protocol, MCP support).

### 1.3 Core Capabilities
Document the primary use cases and how they complement or overlap with the existing ODH/RHOAI stack.


- Model serving

- Inference optimization


### 1.4 Performance Baselines
Research the project's resource consumption, scalability limits, and hardware acceleration (GPU/NPU) requirements.

### 1.5 License Compatibility
Confirm the project uses an Apache 2.0, MIT, or similarly permissive open-source license compatible with Red Hat's distribution models.

- **License:** TBD
- **Transitive dependency licenses:** Requires audit

---

## Phase 2: RHOAI-Specific Integration

### 2.1 UBI Feasibility

Community projects typically ship with Ubuntu, Alpine, or Debian-based container images. Red Hat requires transitioning these to Red Hat Universal Base Images (UBI).

- **Analyze Dockerfiles:** Identify current base images and map required system-level dependencies (glibc versions, Python runtimes, C++ compilers)
- **Select Target UBI:** Determine the appropriate UBI tier based on the project's footprint and package requirements
  - Target: `ubi9/ubi-minimal`
  - Current base images: TBD
- **Assess Package Availability:** Verify required upstream packages exist in UBI repositories or RHEL AppStream
- **Evaluate Multi-Architecture Support:** Ensure images can be built for x86_64 and ARM64 if edge deployment is a target

### 2.2 Operator Integration

RHOAI is deployed and managed via the Open Data Hub Operator (upstream) and RHOAI Operator (downstream).

- **Map to DataScienceCluster (DSC):** Determine how the project will be represented as a component within the DSC and DSCInitialization Custom Resources
- **Identify OLM Needs:** Assess if the project brings its own operator and how it will be wrapped, managed, or superseded by the RHOAI operator
  - Operator name: TBD
- **Assess RBAC & Multi-Tenancy:** Evaluate how the project handles authentication and authorization, and prototype integration with OpenShift OAuth, ServiceAccounts, and namespace-scoped isolation

### 2.3 Security & Enterprise Hardening

Red Hat customers (especially government and financial sectors) expect strict compliance, STIG-hardened environments, and zero-day vulnerability management.

- **Run Rootless Container Checks:** OpenShift defaults to restricted SCCs. Verify the project can run as a non-root user without requiring privileged access
- **Audit Software Supply Chain:** Scan dependencies (Python pip packages, Go modules) for known CVEs and assess remediation effort
- **Evaluate FIPS Compliance:** Determine if cryptographic libraries can utilize the underlying RHEL FIPS-validated crypto modules (OpenSSL) instead of bundled binaries
- **Plan for Air-Gapped Environments:** Verify the technology does not rely on hardcoded external internet calls (e.g., downloading models at runtime) and architect a disconnected alternative

### 2.4 Hardware & MLOps Synergy

The technology must integrate with RHOAI's existing ecosystem of tools and hardware accelerators.

- **Test NVIDIA GPU Operator Synergy:** Validate that the project can accurately request, consume, and share GPU resources allocated via OpenShift's Device Plugin
  - GPU required: true
- **Verify Telemetry & Observability:** Ensure the project exposes metrics in a Prometheus-scrapeable format to integrate with OpenShift user workload monitoring
- **Assess Data Plane Integration:** Test connections to object storage (S3/MinIO) via OpenShift Data Foundation or external cloud storage, utilizing trusted TLS certificates

---

## Phase 3: SPIKE Deliverables & Go/No-Go Decision

At the conclusion of the time-boxed SPIKE, the engineering team must produce the following artifacts:

1. **Proof of Concept (PoC) Repository:** A working repository containing modified Dockerfiles (ported to UBI), Kubernetes manifests, and integration scripts
2. **Gap Analysis Document:** A candid report detailing the engineering effort required to bridge the gap between upstream OSS state and RHOAI enterprise standards
3. **Security Risk Profile:** A summary of CVE exposure, rootless execution blockers, and FIPS compliance status
4. **Recommendation:** A definitive Go, No-Go, or Pivot decision on adopting the technology into Open Data Hub

---

## Risks


- Cluster access unavailable during SPIKE window

- Dependency version conflicts with UBI packages

- GPU node availability limited


---

*Generated by SPIKE-executor for project AutoGluon*
