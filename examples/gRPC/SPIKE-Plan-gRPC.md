# SPIKE Investigation Plan: gRPC

**Date:** 2026-05-13
**Community URL:** https://github.com/gRPC
**License:** TBD
**Timeline:** 10 days

---

## Phase 1: Community Health & Project Discovery

### 1.1 Community Health
Evaluate GitHub stars, fork velocity, open issue resolution time, and contributor diversity. Ensure the project is not reliant on a single vendor or fading into obscurity.

- **Repository:** https://github.com/gRPC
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

### 2.1 Library Integration & Dependency Analysis

gRPC is an embedded communication protocol/library, not a standalone deployable component. It is compiled into serving runtimes (TorchServe, Triton, vLLM) as a library dependency — it does not require its own container image or operator.

- **Analyze gRPC Library Versions:** Map grpcio / gRPC C++ core versions required by each target serving runtime (TorchServe, Triton, vLLM, ModelMesh)
- **Dependency Compatibility:** Assess version conflicts between grpcio and existing RHOAI runtime stack packages (protobuf, numpy, etc.)
- **Protocol Buffer Compiler (protoc):** Document protoc version requirements for code generation from `.proto` files
- **Python Wheel / Binary Compatibility:** Verify grpcio binary wheels are available for UBI-based Python runtimes (glibc version, architecture)
- **Multi-Language Support:** Evaluate gRPC library maturity across languages used in RHOAI runtimes (Python, C++, Go, Java)

### 2.2 Protocol Compatibility & KServe V2 Alignment

KServe V2 (Open Inference Protocol) defines gRPC as an optional transport alongside HTTP/REST. The gRPC endpoint is exposed natively by each serving runtime, not as a separate service.

- **KServe V2 gRPC Compliance:** Verify `GRPCInferenceService` conformance against `grpc_predict_v2.proto` (ServerLive, ServerReady, ModelReady, ModelMetadata, ModelInfer)
- **ServingRuntime CRD Configuration:** Document `grpcDataEndpoint` routing, port mapping, and container configuration for gRPC-enabled runtimes
- **ModelMesh gRPC Routing:** Assess ModelMesh's gRPC proxy behavior for multi-model serving scenarios
- **HTTP vs gRPC Performance:** Compare latency, throughput, and serialization overhead (JSON vs Protocol Buffers) for inference workloads
- **TLS/mTLS Requirements:** Evaluate gRPC TLS termination strategies within OpenShift networking (passthrough routes, Service Mesh, direct TLS)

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

*Generated by SPIKE-executor for project gRPC*
