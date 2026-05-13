# Test Plan: gRPC Protocol Assessment for RHOAI

**Date:** 2026-05-13
**Generated from:** SPIKE-Plan-gRPC.md (Phase 2) — Custom protocol-specific plan
**Project Type:** Protocol Library (not a standalone runtime)
**Primary Repo:** https://github.com/grpc/grpc

---

## Overview

gRPC is a communication protocol library embedded in serving runtimes, not a deployable container or operator. This test plan replaces the standard 4-suite runtime-centric framework with 6 protocol-specific suites covering library integration, KServe V2 conformance, security/FIPS compliance, performance benchmarking (gRPC vs REST), OpenShift networking, and observability.

**Total Checks:** 24
**Domains:** 6
**Scoring:** 0-3 rubric scale per check, domain-weighted, GO/PIVOT/NO-GO bands

---

## Suite 1: Library Integration & Dependency Compatibility

**Weight: 20% | Checks: 5**

Foundation validation — if grpcio doesn't install and build correctly on UBI9, nothing else matters.

| Check ID | Description | Method | Prerequisites |
|----------|-------------|--------|---------------|
| `LIB_WHEEL_INSTALL` | Install grpcio from PyPI manylinux wheel on UBI9 | `podman run ubi9 pip install grpcio && python -c 'import grpc; print(grpc.__version__)'` | UBI9 container image, pip |
| `LIB_SOURCE_BUILD` | Build grpcio from source with system OpenSSL on UBI9 (FIPS path) | `GRPC_PYTHON_BUILD_SYSTEM_OPENSSL=1 pip install grpcio --no-binary grpcio` on UBI9 with openssl-devel, gcc-c++, python3-devel | UBI9 + build tools |
| `LIB_VERSION_COMPAT` | Verify grpcio version compatibility with RHOAI serving runtime stack | Install grpcio alongside packages from Triton/TorchServe/vLLM/Caikit requirements.txt; verify no version conflicts with protobuf, numpy, etc. | Python venv on UBI9 |
| `LIB_PROTOC_COMPILE` | Compile KServe V2 grpc_predict_v2.proto with grpcio-tools | `python -m grpc_tools.protoc --python_out=. --grpc_python_out=. grpc_predict_v2.proto` — verify generated stubs compile and import | grpcio-tools, kserve proto file |
| `LIB_MULTI_ARCH` | Verify grpcio wheel availability and functionality on x86_64 and aarch64 | Check PyPI for manylinux_2_17 and manylinux_2_17_aarch64 wheels; test import on both architectures | Multi-arch build environment or QEMU |

### Rubric

| Check ID | 3 (Full Pass) | 2 (Partial) | 1 (Minimal) | 0 (Fail) |
|----------|--------------|-------------|-------------|----------|
| `LIB_WHEEL_INSTALL` | grpcio installs from wheel, imports, creates channel successfully | Installs but requires workarounds (pinned version, extra deps) | Installs but import or basic operations fail | Cannot install on UBI9 |
| `LIB_SOURCE_BUILD` | Source build succeeds, links to libssl.so.3 (system OpenSSL) | Builds but requires manual patches or non-standard flags | Build succeeds on some configurations but not reliably | Source build fails on UBI9 |
| `LIB_VERSION_COMPAT` | No version conflicts with any RHOAI runtime requirements | Minor conflicts resolvable by pinning (1-2 packages) | Significant conflicts requiring forked dependencies | Irreconcilable version conflicts blocking integration |
| `LIB_PROTOC_COMPILE` | Proto compiles, stubs import cleanly, types match upstream | Compiles but requires manual fixups (imports, paths) | Compiles with protoc version mismatch warnings | Proto compilation fails |
| `LIB_MULTI_ARCH` | Wheels available and functional on both x86_64 and aarch64 | x86_64 works, aarch64 requires source build | x86_64 only, aarch64 blocked | Neither architecture works |

---

## Suite 2: KServe V2 Protocol Conformance

**Weight: 20% | Checks: 5**

Core value proposition — gRPC IS the transport for KServe V2 Open Inference Protocol. These checks validate end-to-end conformance against `grpc_predict_v2.proto` (GRPCInferenceService).

**Target runtime for conformance tests:** Triton Inference Server (port 8001) — the reference KServe V2 gRPC implementation.

| Check ID | Description | Method | Prerequisites |
|----------|-------------|--------|---------------|
| `PROTO_SERVER_LIVE` | GRPCInferenceService.ServerLive returns is_live=true | Python gRPC client stub call: `stub.ServerLive(ServerLiveRequest())` — verify `response.live == True` | Running Triton/KServe-compatible runtime with gRPC port exposed |
| `PROTO_SERVER_READY` | GRPCInferenceService.ServerReady returns is_ready=true | `stub.ServerReady(ServerReadyRequest())` — verify `response.ready == True` after model load | Same as above |
| `PROTO_MODEL_READY` | GRPCInferenceService.ModelReady returns readiness for specific model | `stub.ModelReady(ModelReadyRequest(name="test-model"))` — verify `response.ready == True` | Model loaded in runtime |
| `PROTO_MODEL_INFER` | GRPCInferenceService.ModelInfer processes inference request end-to-end | Send `ModelInferRequest` with `InferTensorContents` (float_contents for a simple model), validate `ModelInferResponse` has correct output tensor shape and datatype | Model loaded, input tensor shape known |
| `PROTO_MODEL_METADATA` | GRPCInferenceService.ModelMetadata returns correct input/output schema | `stub.ModelMetadata(ModelMetadataRequest(name="test-model"))` — verify response contains input/output tensor descriptions with name, datatype, shape | Model loaded |

### Rubric

| Check ID | 3 (Full Pass) | 2 (Partial) | 1 (Minimal) | 0 (Fail) |
|----------|--------------|-------------|-------------|----------|
| `PROTO_SERVER_LIVE` | ServerLive RPC responds correctly within 100ms | Responds but with unexpected fields or slow response | RPC connects but returns error status | Connection refused or proto mismatch |
| `PROTO_SERVER_READY` | ServerReady returns true after model load completes | Returns true but inconsistent with actual readiness state | Endpoint exists but returns incorrect status | Not implemented or unreachable |
| `PROTO_MODEL_READY` | Correct per-model readiness for loaded and unloaded models | Works for loaded models, incorrect for unloaded | Responds but ignores model_name parameter | Not implemented |
| `PROTO_MODEL_INFER` | Inference returns correct output tensors with expected values | Returns output but with minor precision/shape differences | Inference runs but output format non-conformant | Inference fails or returns gRPC error |
| `PROTO_MODEL_METADATA` | Returns complete input/output tensor metadata matching model spec | Returns metadata but missing optional fields | Partial metadata, missing input or output descriptions | Not implemented or empty response |

### Conformance Test Script

```python
import grpc
from grpc_predict_v2_pb2 import *
from grpc_predict_v2_pb2_grpc import GRPCInferenceServiceStub

channel = grpc.insecure_channel("localhost:8001")
stub = GRPCInferenceServiceStub(channel)

# ServerLive
live_resp = stub.ServerLive(ServerLiveRequest())
assert live_resp.live == True

# ServerReady
ready_resp = stub.ServerReady(ServerReadyRequest())
assert ready_resp.ready == True

# ModelReady
model_ready = stub.ModelReady(ModelReadyRequest(name="simple-model"))
assert model_ready.ready == True

# ModelMetadata
metadata = stub.ModelMetadata(ModelMetadataRequest(name="simple-model"))
assert len(metadata.inputs) > 0
assert len(metadata.outputs) > 0

# ModelInfer
infer_req = ModelInferRequest(
    model_name="simple-model",
    inputs=[ModelInferRequest.InferInputTensor(
        name="INPUT0",
        datatype="FP32",
        shape=[1, 16],
        contents=InferTensorContents(fp32_contents=[1.0] * 16)
    )]
)
infer_resp = stub.ModelInfer(infer_req)
assert len(infer_resp.outputs) > 0
```

---

## Suite 3: Security & Cryptographic Compliance

**Weight: 25% | Checks: 5**

Highest-weight domain. Red Hat customers (government, financial) require FIPS 140-3 validated cryptography, rootless execution, CVE-free dependencies, and air-gap readiness. Security gate applies: any check scoring 0 blocks GO decision.

| Check ID | Description | Method | Prerequisites |
|----------|-------------|--------|---------------|
| `SEC_FIPS_OPENSSL` | Verify grpcio links against RHEL9 system OpenSSL, not BoringSSL | After source build: `ldd $(python -c 'import grpc._cython.cygrpc as m; print(m.__file__)') \| grep libssl` — must show `libssl.so.3` (RHEL9 OpenSSL), NOT `libboringssl` | Source-built grpcio on UBI9 |
| `SEC_TLS_ENFORCEMENT` | Verify TLS 1.2+ enforcement; reject TLS 1.0/1.1 connections | Create gRPC server with TLS credentials. Attempt connection with `ssl.PROTOCOL_TLSv1` — must be rejected. Verify `ssl.PROTOCOL_TLSv1_2` succeeds. Check cipher suite list excludes weak ciphers (RC4, DES, 3DES) | OpenSSL, test certificates |
| `SEC_CVE_AUDIT` | Scan grpcio and all transitive dependencies for known CVEs | `pip-audit --strict` or `safety check` on installed environment. Cross-reference with Red Hat CVE database (`access.redhat.com/security/cve`). Flag any critical/high unpatched CVEs | pip-audit or safety CLI |
| `SEC_AIRGAP_RUNTIME` | Verify zero runtime external network calls during server startup and inference | Monitor network with `strace -e trace=network` or `tcpdump` during: (1) gRPC server startup, (2) 100 inference requests. Only loopback and cluster-internal DNS should appear. No telemetry, PyPI, or external API calls | strace or tcpdump, isolated network |
| `SEC_ROOTLESS_COMPAT` | Verify gRPC server runs as non-root on unprivileged port under restricted-v2 SCC | Deploy gRPC server pod with `runAsNonRoot: true`, `runAsUser: 1001`, port 8081. Verify: `id` shows non-root, `ss -tlnp` shows port 8081 bound, `oc get pod -o jsonpath='{.status.containerStatuses[0].state}'` shows Running | OpenShift cluster with restricted-v2 SCC |

### Rubric

| Check ID | 3 (Full Pass) | 2 (Partial) | 1 (Minimal) | 0 (Fail) |
|----------|--------------|-------------|-------------|----------|
| `SEC_FIPS_OPENSSL` | Links to libssl.so.3, no BoringSSL symbols, FIPS provider functional | Links to system OpenSSL but FIPS provider not yet active (issue #37789 — deprecated engine API) | Links to system OpenSSL but some crypto paths still use bundled code | Still links to BoringSSL, source build flag ignored |
| `SEC_TLS_ENFORCEMENT` | TLS 1.2+ only, no weak ciphers, certificate validation enforced | TLS 1.2+ enforced but allows some medium-strength ciphers | TLS enforcement configurable but not default | TLS 1.0/1.1 accepted or insecure by default |
| `SEC_CVE_AUDIT` | No critical or high CVEs in grpcio or transitive deps | High CVEs present but all have upstream patches available | Critical CVEs present with known mitigations/workarounds | Critical CVEs with no available fixes |
| `SEC_AIRGAP_RUNTIME` | Zero external network calls during startup and inference | External calls present but all configurable/disableable | Some hardcoded external URLs requiring source patches | Requires internet access at runtime |
| `SEC_ROOTLESS_COMPAT` | Runs as non-root, port >1024, no capabilities required, restricted-v2 SCC compatible | Runs non-root but requires specific UID/GID or supplemental groups | Requires restricted SCC (not restricted-v2) or specific capabilities | Requires root or privileged SCC |

### FIPS Verification Script

```bash
# Build grpcio with system OpenSSL
podman run --rm -it registry.access.redhat.com/ubi9/ubi:latest bash -c '
  dnf install -y python3-pip python3-devel openssl-devel gcc-c++ &&
  GRPC_PYTHON_BUILD_SYSTEM_OPENSSL=1 pip3 install grpcio --no-binary grpcio &&

  echo "=== OpenSSL linkage ===" &&
  ldd $(python3 -c "import grpc._cython.cygrpc as m; print(m.__file__)") | grep -E "libssl|libcrypto" &&

  echo "=== OpenSSL version ===" &&
  python3 -c "import ssl; print(ssl.OPENSSL_VERSION)" &&

  echo "=== FIPS mode check ===" &&
  python3 -c "
import ctypes
libcrypto = ctypes.CDLL(\"libcrypto.so.3\")
fips_mode = libcrypto.EVP_default_properties_is_fips_enabled(None)
print(f\"FIPS mode active: {bool(fips_mode)}\")
"
'
```

---

## Suite 4: Performance Benchmarking — gRPC vs REST

**Weight: 15% | Checks: 4**

Quantitative justification for gRPC over REST/HTTP as the inference transport in RHOAI. All benchmarks run against the same model on the same hardware for fair comparison.

**Benchmark Environment:**
- Serving Runtime: Triton Inference Server (supports both gRPC :8001 and REST :8000)
- Model: ResNet-50 (image classification, known tensor shapes)
- Hardware: 1x NVIDIA T4 GPU, 8 vCPU, 32GB RAM
- Client: Same pod (loopback) to isolate protocol overhead from network

| Check ID | Description | Method | Pass Criteria |
|----------|-------------|--------|---------------|
| `PERF_LATENCY_COMPARE` | Compare p50/p95/p99 latency for single inference request | **gRPC:** `ghz --insecure --call inference.GRPCInferenceService/ModelInfer -n 1000 -c 1 localhost:8001` **REST:** `hey -n 1000 -c 1 http://localhost:8000/v2/models/resnet50/infer` Compare p50, p95, p99 from both reports | gRPC p99 latency <= 80% of REST p99 |
| `PERF_THROUGHPUT_COMPARE` | Compare maximum sustained throughput (requests/sec) | **gRPC:** `ghz --insecure --call inference.GRPCInferenceService/ModelInfer -n 10000 -c 50 localhost:8001` **REST:** `hey -n 10000 -c 50 http://localhost:8000/v2/models/resnet50/infer` Compare total throughput (req/sec) | gRPC throughput >= 150% of REST |
| `PERF_PAYLOAD_SIZE` | Compare on-wire serialization size for identical tensor data | Serialize a 224x224x3 FP32 image tensor: **Protobuf:** `request.SerializeToString()` → measure bytes **JSON:** `json.dumps(request_dict)` → measure bytes Compare sizes and serialization/deserialization times | Protobuf payload <= 50% of JSON payload size |
| `PERF_STREAMING_TOKEN` | Benchmark server streaming for LLM token generation | Deploy vLLM with gRPC streaming enabled. Generate 100-token response: **gRPC:** Server streaming RPC, measure time-to-first-token (TTFT) and inter-token latency (ITL) **REST SSE:** `curl` with `stream=true`, measure same metrics Compare TTFT and ITL distributions | gRPC TTFT <= REST TTFT; gRPC ITL <= 90% of REST ITL |

### Rubric

| Check ID | 3 (Full Pass) | 2 (Partial) | 1 (Minimal) | 0 (Fail) |
|----------|--------------|-------------|-------------|----------|
| `PERF_LATENCY_COMPARE` | gRPC p99 < 70% of REST p99 (>30% improvement) | gRPC p99 70-90% of REST p99 (10-30% improvement) | gRPC p99 90-100% of REST p99 (marginal improvement) | gRPC p99 > REST p99 (regression) |
| `PERF_THROUGHPUT_COMPARE` | gRPC throughput > 200% of REST (2x+ improvement) | gRPC throughput 150-200% of REST | gRPC throughput 100-150% of REST | gRPC throughput < REST |
| `PERF_PAYLOAD_SIZE` | Protobuf < 30% of JSON size (>70% reduction) | Protobuf 30-50% of JSON size | Protobuf 50-80% of JSON size | Protobuf >= JSON size |
| `PERF_STREAMING_TOKEN` | gRPC TTFT and ITL both < 80% of REST equivalents | One metric improved, other similar | Both metrics similar (within 10%) | gRPC streaming slower than REST SSE |

### Benchmark Execution Commands

```bash
# Prerequisites
pip install ghz          # gRPC benchmarking tool
go install github.com/rakyll/hey@latest  # HTTP benchmarking tool

# Deploy Triton with both gRPC and REST endpoints
oc run triton --image=nvcr.io/nvidia/tritonserver:24.01-py3 \
  --port=8001 --port=8000 \
  --command -- tritonserver --model-repository=/models

# Latency benchmark (single client, 1000 requests)
ghz --insecure \
  --proto grpc_predict_v2.proto \
  --call inference.GRPCInferenceService/ModelInfer \
  -d '{"model_name":"resnet50","inputs":[{"name":"INPUT","datatype":"FP32","shape":[1,3,224,224]}]}' \
  -n 1000 -c 1 \
  --format summary \
  localhost:8001

hey -n 1000 -c 1 \
  -m POST \
  -H "Content-Type: application/json" \
  -d '{"inputs":[{"name":"INPUT","datatype":"FP32","shape":[1,3,224,224],"data":[...]}]}' \
  http://localhost:8000/v2/models/resnet50/infer

# Throughput benchmark (50 concurrent clients, 10000 requests)
ghz --insecure ... -n 10000 -c 50 localhost:8001
hey -n 10000 -c 50 ... http://localhost:8000/v2/models/resnet50/infer

# Payload size comparison
python3 -c "
import grpc_predict_v2_pb2 as pb
import json, sys

# Protobuf
req = pb.ModelInferRequest(model_name='resnet50')
inp = req.inputs.add()
inp.name = 'INPUT'
inp.datatype = 'FP32'
inp.shape.extend([1, 3, 224, 224])
inp.contents.fp32_contents.extend([0.5] * (3*224*224))
proto_bytes = req.SerializeToString()
print(f'Protobuf: {len(proto_bytes):,} bytes')

# JSON
json_req = {'model_name': 'resnet50', 'inputs': [{'name': 'INPUT', 'datatype': 'FP32', 'shape': [1,3,224,224], 'data': [0.5] * (3*224*224)}]}
json_bytes = json.dumps(json_req).encode()
print(f'JSON: {len(json_bytes):,} bytes')
print(f'Ratio: {len(proto_bytes)/len(json_bytes)*100:.1f}%')
"
```

---

## Suite 5: OpenShift Networking & Production Readiness

**Weight: 15% | Checks: 3**

gRPC over HTTP/2 has specific networking requirements on OpenShift. These checks validate that gRPC works correctly through OpenShift Routes, load balances properly across replicas, and integrates with Kubernetes health probing.

| Check ID | Description | Method | Prerequisites |
|----------|-------------|--------|---------------|
| `NET_HTTP2_ROUTE` | Verify gRPC traffic routes correctly through OpenShift HAProxy with HTTP/2 enabled | 1. Deploy gRPC health server (port 8081) as a Service + Route. 2. Annotate ingress: `oc annotate ingresses.config/cluster ingress.operator.openshift.io/default-enable-http2=true`. 3. From external client: `grpcurl -insecure <route-hostname>:443 grpc.health.v1.Health/Check`. 4. Verify response received successfully | OpenShift cluster, grpcurl, TLS certificates |
| `NET_LOAD_BALANCE` | Validate per-RPC load balancing distributes requests across gRPC server replicas | 1. Deploy 3 replicas of gRPC server that returns hostname in response. 2. Configure headless Service (clusterIP: None). 3. Client uses `round_robin` load balancing policy: `grpc.insecure_channel('dns:///my-service:8081', options=[('grpc.lb_policy_name', 'round_robin')])`. 4. Send 300 requests, verify each replica receives ~100 (within 20% tolerance). 5. **Also test**: ClusterIP Service (expected to pin to single replica due to L4 load balancing) to demonstrate the problem | 3-replica Deployment, headless Service |
| `NET_HEALTH_PROBE` | Verify Kubernetes native gRPC health probes (v1.24+) work correctly | Configure pod spec with gRPC probes: `readinessProbe: {grpc: {port: 8081, service: ""}}` and `livenessProbe: {grpc: {port: 8081}}`. Server implements `grpc.health.v1.Health`. Verify: `oc describe pod` shows probe successes, pod reaches Ready state, liveness probe does not restart healthy pod | K8s v1.24+ (OCP 4.12+), grpc.health.v1 server |

### Rubric

| Check ID | 3 (Full Pass) | 2 (Partial) | 1 (Minimal) | 0 (Fail) |
|----------|--------------|-------------|-------------|----------|
| `NET_HTTP2_ROUTE` | gRPC calls work through Route with TLS passthrough and HTTP/2 annotation | Works with edge TLS but requires custom route configuration | Works only with passthrough routes (no TLS termination) | gRPC blocked by OpenShift router |
| `NET_LOAD_BALANCE` | Per-RPC distribution within 20% tolerance using headless+round_robin | Load balances but with skew >20%, or requires Envoy sidecar | Connection-level only (single replica handles all RPCs) | No load balancing solution works |
| `NET_HEALTH_PROBE` | K8s native gRPC probes work, pod Ready in <30s, no false restarts | Probes work but require exec-based fallback on older K8s | Health endpoint exists but K8s native gRPC probe not supported | No health check mechanism available |

### Load Balancing Validation Script

```python
import grpc
from collections import Counter

# Headless Service + round_robin (EXPECTED: balanced distribution)
channel = grpc.insecure_channel(
    'dns:///grpc-service.spike-test-grpc.svc.cluster.local:8081',
    options=[('grpc.lb_policy_name', 'round_robin')]
)
stub = MyServiceStub(channel)
results = Counter()
for _ in range(300):
    resp = stub.GetHostname(Empty())
    results[resp.hostname] += 1

print("Headless + round_robin distribution:")
for host, count in results.most_common():
    print(f"  {host}: {count} ({count/300*100:.0f}%)")

# ClusterIP Service (EXPECTED: all to one replica — demonstrates the problem)
channel2 = grpc.insecure_channel('grpc-service.spike-test-grpc.svc.cluster.local:8081')
stub2 = MyServiceStub(channel2)
results2 = Counter()
for _ in range(300):
    resp = stub2.GetHostname(Empty())
    results2[resp.hostname] += 1

print("\nClusterIP (L4 only) distribution:")
for host, count in results2.most_common():
    print(f"  {host}: {count} ({count/300*100:.0f}%)")
```

---

## Suite 6: Observability & Operational Integration

**Weight: 5% | Checks: 2**

Operational readiness — gRPC must expose metrics and debugging interfaces compatible with RHOAI's monitoring stack (OpenShift User Workload Monitoring / Prometheus).

| Check ID | Description | Method | Prerequisites |
|----------|-------------|--------|---------------|
| `OBS_OTEL_METRICS` | Verify OpenTelemetry gRPC interceptors emit Prometheus-scrapeable metrics | 1. Install `opentelemetry-instrumentation-grpc`. 2. Wrap server with `GrpcAioInstrumentorServer().instrument()`. 3. Expose `/metrics` endpoint via prometheus_client. 4. Send 100 RPCs. 5. Scrape `/metrics` and verify: `rpc_server_duration_bucket` (histogram), `rpc_server_request_size_bytes`, `rpc_server_response_size_bytes` exist with correct labels (`rpc_system=grpc`, `rpc_service`, `rpc_method`, `rpc_grpc_status_code`) | opentelemetry-instrumentation-grpc, prometheus_client |
| `OBS_CHANNELZ` | Verify channelz introspection provides connection-level debugging data | 1. Enable channelz: `grpc.channelz.v1.ChannelzServicer()`. 2. Call `GetTopChannels()` — verify returns channel list with state, target, calls_started/succeeded/failed. 3. Call `GetServers()` — verify returns server list with listen sockets. 4. Call `GetSocket()` on an active socket — verify returns remote/local address, streams_started, messages_sent/received | grpc-channelz package |

### Rubric

| Check ID | 3 (Full Pass) | 2 (Partial) | 1 (Minimal) | 0 (Fail) |
|----------|--------------|-------------|-------------|----------|
| `OBS_OTEL_METRICS` | Full histogram metrics with correct labels, scrapeable by Prometheus ServiceMonitor | Metrics emitted but missing some labels or require custom scrape config | Basic counters only, no histograms or latency distribution | No metrics emitted or incompatible format |
| `OBS_CHANNELZ` | Full channel/server/socket introspection with call counts and timing | Channel-level data available but socket details missing | Channelz enabled but returns minimal data | Channelz not available or not functional |

### Metrics Validation Script

```bash
# Verify Prometheus metrics after sending test traffic
curl -s http://localhost:9090/metrics | grep -E "^rpc_server" | head -20

# Expected output:
# rpc_server_duration_bucket{rpc_grpc_status_code="0",rpc_method="ModelInfer",rpc_service="inference.GRPCInferenceService",rpc_system="grpc",le="0.005"} 45
# rpc_server_duration_bucket{...,le="0.01"} 89
# rpc_server_duration_count{...} 100
# rpc_server_duration_sum{...} 0.234
# rpc_server_request_size_bytes_bucket{...}
# rpc_server_response_size_bytes_bucket{...}
```

---

## Scoring Rubric

### Domain Weights

| Domain | Weight | Checks | Rationale |
|--------|--------|--------|-----------|
| Library Integration | 20 | 5 | Foundation — installation and build are prerequisites for everything |
| Protocol Conformance | 20 | 5 | Core value — KServe V2 gRPC conformance is the primary deliverable |
| Security & Crypto | 25 | 5 | Highest weight — FIPS, CVEs, rootless are Red Hat hard requirements |
| Performance vs REST | 15 | 4 | Justification — must quantify gRPC's advantage to justify adoption |
| OpenShift Networking | 15 | 3 | Production readiness — HTTP/2 routing and load balancing must work |
| Observability | 5 | 2 | Operational — monitoring and debugging tools |
| **Total** | **100** | **24** | |

### Scoring Formula

```
Domain Score = (sum_of_check_scores / (num_checks * 3)) * domain_weight
Total Score  = sum(all domain scores)  [max: 100]
```

### Decision Bands

| Score Range | Decision | Action |
|-------------|----------|--------|
| >= 80 | **GO** | Proceed to RFE and productization |
| 55 - 79 | **PIVOT** | Address gaps, re-test failing domains |
| < 55 | **NO-GO** | Fundamental blockers exist, investigate alternatives |

### Security Critical Gate

If **ANY** check in the Security & Crypto domain scores **0**, the decision **cannot be GO** regardless of total score. This reflects Red Hat's non-negotiable security requirements.

---

## Research-Based Pre-Score Estimate

Based on the completed research findings (without cluster testing):

| Check ID | Estimated Score | Rationale |
|----------|----------------|-----------|
| `LIB_WHEEL_INSTALL` | 3 | manylinux_2_17 wheels confirmed compatible with UBI9 glibc 2.34 |
| `LIB_SOURCE_BUILD` | 2 | Source build documented but OpenSSL 3 provider API not supported (#37789) |
| `LIB_VERSION_COMPAT` | 3 | grpcio is already a dependency of Triton, TorchServe, vLLM |
| `LIB_PROTOC_COMPILE` | 3 | grpcio-tools bundles protoc, compilation is standard |
| `LIB_MULTI_ARCH` | 3 | Both x86_64 and aarch64 wheels available on PyPI |
| `PROTO_SERVER_LIVE` | 3 | Standard KServe V2 RPC, implemented by all major runtimes |
| `PROTO_SERVER_READY` | 3 | Standard KServe V2 RPC |
| `PROTO_MODEL_READY` | 3 | Standard KServe V2 RPC |
| `PROTO_MODEL_INFER` | 3 | Core inference RPC, well-tested |
| `PROTO_MODEL_METADATA` | 3 | Standard KServe V2 RPC |
| `SEC_FIPS_OPENSSL` | 2 | Links to system OpenSSL but FIPS provider API not yet supported (#37789) |
| `SEC_TLS_ENFORCEMENT` | 3 | TLS 1.2+ enforced by default, no weak ciphers |
| `SEC_CVE_AUDIT` | 2 | 6 CVEs found (all patched in v1.80.0), dep CVEs patched |
| `SEC_AIRGAP_RUNTIME` | 3 | No telemetry, no phone-home, no hardcoded external URLs |
| `SEC_ROOTLESS_COMPAT` | 3 | Port 50051/8081 unprivileged, no capabilities needed |
| `PERF_LATENCY_COMPARE` | 3 | Research shows 2.5-10x improvement over REST |
| `PERF_THROUGHPUT_COMPARE` | 3 | Research shows ~50K vs ~20K req/sec |
| `PERF_PAYLOAD_SIZE` | 3 | Protobuf 3.7-7.5x smaller/faster than JSON |
| `PERF_STREAMING_TOKEN` | 2 | Server streaming available but vLLM gRPC streaming is newer feature |
| `NET_HTTP2_ROUTE` | 2 | Requires HTTP/2 annotation on OpenShift ingress (documented, not default) |
| `NET_LOAD_BALANCE` | 2 | Headless+round_robin works but not default K8s behavior (needs documentation) |
| `NET_HEALTH_PROBE` | 3 | K8s native gRPC probes GA since v1.27, OCP 4.14+ |
| `OBS_OTEL_METRICS` | 3 | OpenTelemetry gRPC interceptors available and documented |
| `OBS_CHANNELZ` | 2 | Available but not widely deployed in production |

### Pre-Score Calculation

| Domain | Raw Score | Max Score | Weighted Score |
|--------|-----------|-----------|----------------|
| Library Integration | 14/15 | 15 | 18.67/20 |
| Protocol Conformance | 15/15 | 15 | 20.00/20 |
| Security & Crypto | 13/15 | 15 | 21.67/25 |
| Performance vs REST | 11/12 | 12 | 13.75/15 |
| OpenShift Networking | 7/9 | 9 | 11.67/15 |
| Observability | 5/6 | 6 | 4.17/5 |
| **Total** | **65/72** | **72** | **89.92/100** |

**Pre-Score Decision: GO (89.92)**
**Security Gate: CLEAR** (no security check scored 0)

---

## Prerequisites Summary

| Requirement | Purpose | Availability |
|-------------|---------|-------------|
| UBI9 container image | Suite 1 library tests | Available (registry.access.redhat.com) |
| OpenShift cluster (oc login) | Suites 2, 3, 5 cluster tests | Requires oc login |
| Triton Inference Server | Suite 2 conformance, Suite 4 benchmarks | Container image available |
| NVIDIA GPU node (T4/A100) | Suite 4 performance benchmarks | Requires GPU-enabled cluster |
| grpcurl CLI | Suite 5 routing test | `go install github.com/fullstorydev/grpcurl/cmd/grpcurl@latest` |
| ghz CLI | Suite 4 gRPC benchmarking | `go install github.com/bojand/ghz/cmd/ghz@latest` |
| hey CLI | Suite 4 HTTP benchmarking | `go install github.com/rakyll/hey@latest` |
| pip-audit | Suite 3 CVE scanning | `pip install pip-audit` |
| Test TLS certificates | Suite 3 TLS tests, Suite 5 routing | Generate with `openssl req -x509` |

---

## Execution Order

1. **Suite 1** (Library Integration) — Run first; if grpcio cannot install, all other suites are blocked
2. **Suite 3** (Security) — Run early; security gate can block GO decision
3. **Suite 2** (Protocol Conformance) — Requires running serving runtime
4. **Suite 4** (Performance) — Requires serving runtime + GPU node
5. **Suite 5** (Networking) — Requires OpenShift cluster + multi-replica deployment
6. **Suite 6** (Observability) — Can run in parallel with Suite 4/5

---

*Generated by SPIKE-executor for project gRPC — Custom protocol-specific test plan*
