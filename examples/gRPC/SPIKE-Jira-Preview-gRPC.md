# SPIKE Jira Preview: gRPC (SPIKE)

**Date:** 2026-05-13
**Total Issues:** 10

> **This is a preview only. No Jira tickets have been created.**
> Review the structure below, then say "Create SPIKE Jiras" to create them.

---


## EPIC: gRPC Community Assessment

**Problem Statement:** Red Hat cannot confidently integrate gRPC into RHOAI without first validating community health, license compatibility, and architectural fit.
**Desired Outcome:** A clear understanding of gRPC's community viability, license risks, and Kubernetes-native architecture alignment for RHOAI integration.
**Labels:** spike, gRPC


### User Story 1: Community health audit

**As a** RHOAI product manager, **I need to** assess gRPC's community health metrics (stars, forks, contributors, issue resolution time) **because** I need to evaluate the long-term viability and support risk of depending on this upstream project

**Acceptance Criteria:**

- [ ] GitHub metrics (stars, forks, contributors) are documented

- [ ] Issue resolution cadence is measured (median close time)

- [ ] Community health assessment (Healthy/At Risk/Declining) is recorded


**Functional Requirements:**

- Collect gRPC GitHub repository metrics

- Analyze contributor diversity and bus-factor risk


**Non-Functional Requirements:**

- Data must be from the upstream canonical repository



### User Story 2: Protocol architecture review

**As a** RHOAI platform engineer, **I need to** evaluate gRPC's protocol architecture, transport semantics, and integration patterns **because** I need to understand how gRPC functions as an embedded communication layer within RHOAI serving runtimes

**Acceptance Criteria:**

- [ ] gRPC's role as an embedded protocol (not a standalone runtime) is documented with integration patterns

- [ ] Transport semantics (HTTP/2 multiplexing, bidirectional streaming, flow control) are mapped to inference use cases

- [ ] Protocol Buffers serialization model and `.proto` schema management strategy are assessed

- [ ] gRPC load balancing modes (client-side vs proxy-based) are evaluated for OpenShift Service/Route compatibility


**Functional Requirements:**

- Document how gRPC is embedded within each RHOAI serving runtime (TorchServe, Triton, vLLM)

- Map gRPC connection lifecycle to Kubernetes networking (Services, Routes, Istio/Service Mesh)


**Non-Functional Requirements:**

- Must cover both single-model and multi-model (ModelMesh) serving patterns



### User Story 3: License compliance check

**As a** RHOAI legal/compliance reviewer, **I need to** verify gRPC's license is compatible with Red Hat distribution **because** Red Hat cannot ship components with incompatible licenses

**Acceptance Criteria:**

- [ ] License type is identified and documented

- [ ] Compatibility with Red Hat distribution is confirmed or flagged

- [ ] Transitive dependency licenses are reviewed


**Functional Requirements:**

- Identify gRPC's primary license

- Scan for license conflicts in dependency tree


**Non-Functional Requirements:**

- Must comply with Red Hat legal requirements for OOTB runtimes



### User Story 4: Ecosystem intelligence analysis

**As a** RHOAI platform engineer, **I need to** analyze gRPC's ecosystem signals including forks, collaboration opportunities, and user demand **because** I need to understand the broader ecosystem landscape and identify strategic collaboration or contribution opportunities

**Acceptance Criteria:**

- [ ] Notable forks with active development are identified

- [ ] Upstream collaboration opportunities (issues/PRs) relevant to RHOAI are cataloged

- [ ] Issue demand analysis (feature requests vs bugs) is documented

- [ ] Good-first-issue opportunities relevant to Red Hat are listed


**Functional Requirements:**

- Analyze gRPC fork landscape for major players

- Search for collaboration signals in related projects (KServe, Kubernetes)


**Non-Functional Requirements:**

- Focus on forks and issues relevant to Kubernetes, containers, and model serving




## EPIC: gRPC RHOAI Integration

**Problem Statement:** There is no validated evidence that gRPC as an embedded protocol library integrates cleanly across RHOAI serving runtimes with KServe V2 compliance, enterprise security hardening, and production-grade observability.
**Desired Outcome:** Verified feasibility of gRPC library integration across RHOAI runtimes with KServe V2 protocol conformance, FIPS-compatible TLS, dependency compatibility, and performance benchmarks.
**Labels:** spike, gRPC


### User Story 1: Library integration & dependency analysis

**As a** RHOAI build engineer, **I need to** analyze gRPC library versions and dependency compatibility across RHOAI serving runtimes **because** gRPC is an embedded protocol library (not a standalone component) and version conflicts could break inference endpoints

**Acceptance Criteria:**

- [ ] grpcio / gRPC C++ core versions required by each target runtime (TorchServe, Triton, vLLM, ModelMesh) are documented

- [ ] Dependency conflicts with existing RHOAI runtime stack (protobuf, numpy, etc.) are identified

- [ ] protoc version requirements for code generation from `.proto` files are documented

- [ ] grpcio binary wheel availability for UBI-based Python runtimes (glibc version, architecture) is verified


**Functional Requirements:**

- Map gRPC library versions across all RHOAI serving runtimes

- Identify version pinning conflicts in dependency trees


**Non-Functional Requirements:**

- Must cover Python (grpcio), C++ (gRPC core), Go, and Java gRPC libraries used across runtimes



### User Story 2: Protocol compatibility & KServe V2 alignment

**As a** RHOAI platform engineer, **I need to** verify gRPC protocol compliance with KServe V2 Open Inference Protocol **because** serving runtimes must expose conformant `GRPCInferenceService` endpoints for model inference

**Acceptance Criteria:**

- [ ] `GRPCInferenceService` conformance against `grpc_predict_v2.proto` is verified (ServerLive, ServerReady, ModelReady, ModelMetadata, ModelInfer)

- [ ] `grpcDataEndpoint` routing and port mapping via ServingRuntime CRD is documented

- [ ] ModelMesh gRPC proxy behavior for multi-model serving is assessed

- [ ] TLS/mTLS termination strategies within OpenShift networking are evaluated


**Functional Requirements:**

- Test gRPC endpoint exposure via ServingRuntime CRD configuration

- Compare HTTP vs gRPC inference latency and throughput


**Non-Functional Requirements:**

- Must support TLS passthrough routes and Service Mesh integration



### User Story 3: Security & cryptographic compliance review

**As a** RHOAI security engineer, **I need to** validate gRPC's TLS/crypto stack and dependency supply chain meet enterprise security constraints **because** gRPC handles all inference wire-protocol encryption, and its crypto libraries must be FIPS-compatible and CVE-free

**Acceptance Criteria:**

- [ ] gRPC's TLS implementation is identified (BoringSSL, OpenSSL, or platform-native) and FIPS substitution path is documented

- [ ] Known CVEs in grpcio and transitive dependencies (protobuf, abseil, c-ares, etc.) are cataloged

- [ ] gRPC channel credentials model is assessed for mTLS and token-based auth compatibility with OpenShift

- [ ] Air-gap safety is verified — no runtime downloads, telemetry, or hardcoded external endpoints in the gRPC library


**Functional Requirements:**

- Audit gRPC's crypto provider chain and document FIPS OpenSSL provider substitution feasibility

- Scan grpcio dependency tree for known CVEs (NVD, GitHub Security Advisories)


**Non-Functional Requirements:**

- Must align with Red Hat crypto policy requirements for FIPS 140-3 environments



### User Story 4: Performance, observability & production readiness

**As a** RHOAI ML platform engineer, **I need to** evaluate gRPC's performance characteristics, observability hooks, and production-readiness for high-throughput inference workloads **because** the protocol layer directly impacts inference latency, debugging capability, and operational visibility

**Acceptance Criteria:**

- [ ] gRPC vs HTTP/REST inference performance benchmarks are documented (latency, throughput, payload size impact)

- [ ] gRPC built-in observability (channelz, OpenCensus/OpenTelemetry interceptors) is assessed for Prometheus integration

- [ ] Connection management behavior under load (max concurrent streams, keepalive, backpressure) is evaluated

- [ ] gRPC health checking protocol (`grpc.health.v1.Health`) compatibility with Kubernetes liveness/readiness probes is verified


**Functional Requirements:**

- Benchmark protobuf serialization vs JSON for typical inference payloads (tensor data, metadata)

- Document gRPC interceptor/middleware patterns for metrics collection in serving runtimes


**Non-Functional Requirements:**

- Performance comparisons must use representative RHOAI inference workload sizes





---

## Summary

| Type | Count |
|------|-------|
| Epics | 2 |
| User Stories | 8 |
| **Total** | **10** |

---

*Preview generated by SPIKE-executor for project gRPC*
