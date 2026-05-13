---
rfe_id: "RFE-001"
title: "gRPC Protocol Enablement for RHOAI Inference Transport"
priority: "Normal"
size: "M"
status: "Draft"
---

## Summary

Enable gRPC as a fully supported, FIPS-compliant inference transport protocol across all RHOAI serving runtimes, with documented configuration, performance validation against REST, and production-ready OpenShift networking support.

## Problem Statement

gRPC is already embedded as the transport layer in RHOAI serving runtimes (Triton, TorchServe, vLLM, Caikit), but it lacks formal platform-level support, FIPS-compliant build configuration, documented OpenShift networking patterns, and performance benchmarking against REST/HTTP. Users who want to use gRPC for inference face three gaps:

1. **FIPS compliance gap:** Pre-built grpcio PyPI wheels bundle BoringSSL (not FIPS-validated). RHOAI serving runtime images must build grpcio from source with `GRPC_PYTHON_BUILD_SYSTEM_OPENSSL=1` to link against RHEL9's FIPS 140-3 validated OpenSSL. Additionally, gRPC does not yet support OpenSSL 3.x provider API (upstream issue #37789), using the deprecated engine API instead.

2. **OpenShift networking gap:** gRPC over HTTP/2 requires special configuration on OpenShift — HTTP/2 annotation on ingress controller, headless Services with client-side `round_robin` for per-RPC load balancing (ClusterIP L4 load balancing pins all RPCs to a single replica), and TLS passthrough routes. None of this is documented for RHOAI users.

3. **Protocol selection gap:** Users cannot easily choose between gRPC and REST for inference. There is no documented comparison of performance characteristics (latency, throughput, payload size, streaming) to guide protocol selection for different workload types.

## Affected Customers

- **Government/financial sector customers** requiring FIPS 140-3 validated cryptography for inference endpoints
- **High-throughput inference users** who need gRPC's 2.5-10x performance advantage over REST/JSON for production model serving
- **LLM streaming users** who need server-side streaming for token-by-token generation (gRPC streaming vs REST SSE)
- **Platform engineers** deploying multi-replica serving runtimes who encounter the HTTP/2 load balancing problem

## Business Justification

SPIKE investigation validated gRPC as a mature, production-ready protocol (44.7K GitHub stars, 366 releases, Apache-2.0 license, CNCF Incubating). Research-based pre-score: **89.92/100 (GO)**. gRPC is already the transport for KServe V2 Open Inference Protocol — the question is not whether to use gRPC but how to ensure it works correctly with FIPS compliance, proper load balancing, and documented best practices.

**Key findings:**
- gRPC provides 2.5-10x throughput improvement and up to 10x lower latency vs REST for inference workloads
- Protobuf serialization is 3.7x faster (serialize) and 7.5x faster (deserialize) than JSON with 7-10x fewer memory allocations
- Server streaming enables token-by-token LLM generation with lower time-to-first-token than REST SSE
- All 6 CVEs found are patched in current release (v1.80.0); no unpatched critical/high CVEs
- Fully rootless, air-gap safe, and FIPS-achievable with source build

## User Scenarios

- As a **platform engineer**, I need to **configure gRPC transport for serving runtimes with FIPS-compliant TLS** because **pre-built grpcio wheels bundle non-FIPS BoringSSL and government customers require FIPS 140-3 validated cryptography**

- As a **data scientist**, I need to **choose between gRPC and REST for my inference endpoint** because **gRPC offers significantly better performance for high-throughput tensor workloads but REST is simpler for prototyping — I need documented guidance on when to use each**

- As a **ML engineer**, I need to **use gRPC server streaming for LLM token generation** because **REST SSE has higher time-to-first-token and inter-token latency compared to gRPC streaming for generative AI workloads**

- As a **platform engineer**, I need to **correctly configure gRPC load balancing across serving runtime replicas** because **default Kubernetes ClusterIP Services perform L4 load balancing which pins all gRPC RPCs to a single replica over a persistent HTTP/2 connection, creating hotspots**

- As a **SRE**, I need to **monitor gRPC inference traffic with Prometheus** because **I need to correlate inference latency (rpc_server_duration) and error rates (rpc_grpc_status_code) with infrastructure metrics in OpenShift monitoring**

## Acceptance Criteria

- [ ] grpcio built from source with system OpenSSL in all RHOAI serving runtime images (verify linkage to libssl.so.3)
- [ ] OpenShift HTTP/2 ingress annotation documented and validated for gRPC Routes
- [ ] Headless Service + client-side round_robin load balancing pattern documented and tested for multi-replica deployments
- [ ] Kubernetes native gRPC health probes (v1.24+) configured for all gRPC-enabled serving runtimes
- [ ] KServe V2 GRPCInferenceService conformance validated (ServerLive, ServerReady, ModelReady, ModelInfer, ModelMetadata)
- [ ] gRPC vs REST performance benchmarks published (latency, throughput, payload size, streaming)
- [ ] OpenTelemetry gRPC interceptors integrated for Prometheus-compatible metrics (rpc_server_duration, rpc_server_request_size_bytes)
- [ ] Air-gap deployment validated (zero external network calls at runtime)
- [ ] CVE scan clean (no critical/high unpatched CVEs in grpcio or transitive dependencies)
- [ ] Documentation: protocol selection guide (gRPC vs REST), configuration reference, troubleshooting guide

## Success Criteria

1. All RHOAI serving runtimes (Triton, TorchServe, vLLM, Caikit) expose gRPC endpoints with FIPS-compliant TLS in connected and disconnected environments
2. gRPC inference throughput is >= 2x REST throughput for tensor workloads in benchmark tests
3. Multi-replica gRPC deployments achieve balanced per-RPC distribution (within 20% tolerance)
4. Zero critical/high CVEs in shipped grpcio version

## Scope

### In Scope

- FIPS-compliant grpcio source builds in serving runtime Dockerfiles
- OpenShift networking documentation and configuration for gRPC (HTTP/2 routes, load balancing, health probes)
- KServe V2 GRPCInferenceService conformance testing
- gRPC vs REST performance benchmarking and protocol selection documentation
- OpenTelemetry gRPC metrics integration with OpenShift User Workload Monitoring
- Upstream contribution to gRPC issue #37789 (OpenSSL 3 provider API) to advance FIPS compliance

### Out of Scope

- gRPC as a standalone container/operator (it is a library embedded in serving runtimes)
- Dashboard UI changes for gRPC (protocol selection is via ServingRuntime CR `protocolVersions` field)
- gRPC internal performance optimization (upstream project responsibility)
- Custom model format support (model formats are serving runtime concerns, not protocol concerns)
- grpc-gateway (HTTP/JSON to gRPC transcoding) — evaluate separately if needed

## Technical Dependencies

- gRPC upstream issue #37789 (OpenSSL 3.x provider API): blocks full FIPS 140-3 provider integration. Current workaround (deprecated engine API) is functional but not forward-compatible.
- KServe transformer gRPC support (kserve/kserve#3790, kserve/kserve#1796): open bugs affecting V2 gRPC + transformer pipeline
- OpenShift ingress HTTP/2 enablement: requires cluster-level annotation (`ingress.operator.openshift.io/default-enable-http2=true`)

## Open Questions

- Should Red Hat contribute engineering resources to gRPC issue #37789 (OpenSSL 3 provider API) to accelerate FIPS compliance?
- What is the target grpcio version to pin across all RHOAI serving runtimes for version consistency?
- Should gRPC be the default transport (instead of REST) for KServe V2 inference endpoints in RHOAI?
- Is grpc-gateway (HTTP/JSON transcoding) needed for backward compatibility with REST-only clients?

## References

- [gRPC GitHub Repository](https://github.com/grpc/grpc) (44.7K stars, Apache-2.0)
- [KServe V2 gRPC Proto](https://github.com/kserve/kserve/blob/master/docs/predict-api/v2/grpc_predict_v2.proto)
- [gRPC Issue #37789 — OpenSSL 3 Provider Support](https://github.com/grpc/grpc/issues/37789)
- [gRPC Load Balancing on Kubernetes](https://kubernetes.io/blog/2018/11/07/grpc-load-balancing-on-kubernetes-without-tears/)
- [gRPC/HTTP2 Ingress on OpenShift](https://www.redhat.com/en/blog/grpc-or-http/2-ingress-connectivity-in-openshift)
- [SPIKE Research Findings](artifacts/Research-Findings-gRPC.md)
- [SPIKE Test Plan](artifacts/Test-Plan-gRPC.md)
