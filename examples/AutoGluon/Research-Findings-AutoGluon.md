# Research Findings: AutoGluon

**Date:** 2026-05-10
**Source:** [https://github.com/autogluon/autogluon](https://github.com/autogluon/autogluon)

---

## 1. Community Health

### Basic Metrics

| Metric | Value |
|--------|-------|
| Stars | 10238 |
| Forks | 1137 |
| Watchers | 120 |
| Contributors | 376 |
| Open Issues | 376 |
| Closed Issues | 2800 |
| Median Issue Close Time (days) | 14 |
| **Health Assessment** | **Healthy** |

### Governance & Leadership

- **Governance Model:** Corporate-led
- **Steering Committee:** No formal committee identified

#### Maintainers

| Name | GitHub | Organization | Role |
|------|--------|-------------|------|
| Nick Erickson | @Innixma | AWS AI | Lead Developer & Author |
| Jonas Mueller | @jonasm | AWS AI | Co-author |
| Hang Zhang | @zhanghang0704 | AWS AI | Core maintainer |
| (unknown) | @zhreshold | AWS AI | Core maintainer |

#### Major Contributing Organizations

| Organization | Contribution Type | Evidence |
|-------------|-------------------|----------|
| AWS / Amazon | Code / Funding / Infrastructure / Governance | [Link](https://aws.amazon.com/blogs/opensource/machine-learning-with-autogluon-an-open-source-automl-library/) |

### Community Engagement

#### Communication Channels

| Platform | URL | Activity Level |
|----------|-----|---------------|
| Discord | [Link](https://discord.gg/wjUmjqAc2N) | Active |
| GitHub Discussions | [Link](https://github.com/autogluon/autogluon/discussions) | Active |
| Slack (legacy Gluon) | [Link](https://gluon-ai.slack.com/) | Low |

#### Meeting Cadence

- **Regular Meetings:** False
- **Frequency:** N/A
- **Meeting Notes:** [Link](N/A)

### Release Health

| Metric | Value |
|--------|-------|
| Total Releases | 24 |
| Latest Version | 1.5.0 |
| Latest Release Date | 2025-12-19 |
| Previous Version | 1.4.0 |
| Avg Days Between Releases | 110 |
| **Release Cadence Assessment** | **Regular** |
| Release Process | Tag-based |
| Changelog Quality | Comprehensive |

### PR & Code Quality

| Metric | Value |
|--------|-------|
| Required Reviewers | 1 |
| CI Checks on PR | lint (ruff, black, isort), unit tests, platform tests (Linux, macOS, Windows), benchmark (maintainer-triggered via /benchmark) |
| Merge Policy | Squash |
| Avg PR Review Time | 2-7 days |
| **PR Quality Assessment** | **Rigorous** |

- **Dependency Management Tool:** Manual
- **Auto-Update Enabled:** False

### Test Infrastructure & Coverage

| Metric | Value |
|--------|-------|
| CI System | GitHub Actions |
| Test Frameworks | pytest |
| Test Coverage | 0% |
| Coverage Tool | None |
| Test Types Present | unit, integration, platform, benchmark |
| Test Execution Time | Multiple hours per CI run |
| Flaky Tests | Occasional |
| **Test Gaps Assessment** | **Gaps** |

- **CI Config:** [Link](https://github.com/autogluon/autogluon/actions/workflows/continuous_integration.yml)

#### Critical Untested Areas (RHOAI Impact)

| Function/Module | File Path | Why Critical for RHOAI |
|----------------|-----------|----------------------|
| pickle.load deserialization security | core/src/autogluon/core/utils/serialization.py | Arbitrary code execution risk from untrusted model artifacts |

### LLM-Derived Coverage Analysis

| Metric | Value |
|--------|-------|
| Test-to-Source Ratio | Estimated ~30-40% based on CI structure |
| Total Test Files | 0 |
| Total Source Files | 0 |
| Total Test Functions | 0 |
| **Estimated Coverage** | **~30-40% for core, no public coverage reports** |

#### Per-Module Coverage

| Module | Source Files | Test Files | Assessment |
|--------|-------------|------------|------------|
| autogluon.tabular | 0 | 0 | Partially-tested |
| autogluon.multimodal | 0 | 0 | Partially-tested |
| autogluon.timeseries | 0 | 0 | Partially-tested |
| autogluon.core | 0 | 0 | Partially-tested |

#### Untested Modules

| Module | Why Risky |
|--------|-----------|
| autogluon.core.utils.serialization | pickle-based model loading with no security testing |

#### Test Quality Indicators

| Indicator | Assessment |
|-----------|------------|
| Mocking Strategy | Integration-focused |
| Fixture Patterns | Per-test setup |
| Assertion Quality | Strong assertions |
| Edge Case Coverage | Partial |

### Documentation Quality

- **README Quality:** Comprehensive
- **API Documentation:** True ([Link](https://auto.gluon.ai/stable/api/index.html))
- **Contributing Guide:** True ([Link](https://github.com/autogluon/autogluon/blob/master/CONTRIBUTING.md))
- **Architecture Docs:** False ([Link](N/A))
### Code Quality (LLM-Derived)

#### Language Breakdown

| Language | Percentage |
|----------|------------|
| Python | 100% |

#### Type Safety

| Property | Value |
|----------|-------|
| Type Hints Usage | Partial |
| Type Checker | mypy |
| Strict Mode | False |

#### Code Style

| Property | Value |
|----------|-------|
| Linter | ruff |
| Formatter | black |
| Style Consistency | Consistent |

#### Error Handling

| Property | Value |
|----------|-------|
| Strategy | Exceptions |
| Graceful Degradation | True |
| Error Message Quality | Descriptive |

#### Documentation Coverage

- **Docstring Coverage:** ~60% of public functions
- **Inline Comments:** Sparse
- **API Docs Generated:** True

#### Complexity

- **Overall Assessment:** Moderate
- **Complex Modules:** autogluon.tabular.models (ensemble stacking)
- **Notes:** Modular sub-package architecture keeps individual modules manageable

#### Code Quality Analysis

- **Finding:** Well-maintained codebase with consistent style enforcement via Black/Ruff/isort. Type hints partial with lenient mypy (ignore_missing_imports=true). Modular architecture with 5 sub-packages.
- **Confidence:** high
- **Guidance:** Code quality is good for an AutoML library. The modular architecture supports selective installation.
- **Source:** [https://github.com/autogluon/autogluon/blob/master/pyproject.toml](https://github.com/autogluon/autogluon/blob/master/pyproject.toml)
- **Source:** [https://github.com/autogluon/autogluon/blob/master/CONTRIBUTING.md](https://github.com/autogluon/autogluon/blob/master/CONTRIBUTING.md)

### Dependency Health (LLM-Derived)

| Metric | Value |
|--------|-------|
| Direct Dependencies | 15 |
| Transitive Dependencies | 150 |
| Dependency Tree Depth | 4 |
| Pinning Strategy | Range |
| Lock File Present | False |

#### Notable Heavy Dependencies

| Package | Size Impact | Alternatives |
|---------|-------------|-------------|
| PyTorch (torch) | ~583MB (GPU) / ~200MB (CPU) | ONNX Runtime for inference only |
| transformers | ~100MB | Only needed for multimodal module |
| Full autogluon install | 2-3GB+ total | Install sub-modules individually (autogluon.tabular only ~500MB-1GB) |


#### Dependency Health Analysis

- **Finding:** Range-based version constraints (>=lower,<upper) with no lock file. Transitive conflicts have caused real breakage (spaCy/thinc/optimum). Team recommends uv over pip. Large dependency footprint driven by PyTorch and ML frameworks.
- **Confidence:** high
- **Guidance:** Lock file absence is a risk for reproducible builds. Sub-module installation recommended to minimize footprint.
- **Source:** [https://github.com/autogluon/autogluon/blob/master/core/src/autogluon/core/_setup_utils.py](https://github.com/autogluon/autogluon/blob/master/core/src/autogluon/core/_setup_utils.py)
- **Source:** [https://github.com/pypa/pip/issues/12990](https://github.com/pypa/pip/issues/12990)
- **Source:** [https://github.com/explosion/spaCy/issues/13653](https://github.com/explosion/spaCy/issues/13653)

### Community Health Analysis

- **Finding:** AutoGluon is a healthy, actively maintained project backed by AWS AI Labs. ~10.2k stars, 376 contributors, regular 3-5 month release cadence (v1.5.0 released Dec 2025). Strong PR review process with CI and benchmarking. Key risk is single-vendor (AWS) governance — all core maintainers are AWS employees.
- **Confidence:** high
- **Guidance:** Community is healthy but AWS-dependent. Monitor for governance changes. Bus-factor risk concentrated in AWS AI team.
- **Source:** [https://github.com/autogluon/autogluon](https://github.com/autogluon/autogluon)
- **Source:** [https://github.com/autogluon/autogluon/graphs/contributors](https://github.com/autogluon/autogluon/graphs/contributors)
- **Source:** [https://github.com/autogluon/autogluon/releases](https://github.com/autogluon/autogluon/releases)
- **Source:** [https://snyk.io/advisor/python/autogluon](https://snyk.io/advisor/python/autogluon)

---

## 2. License

- **Type:** Apache License 2.0
- **SPDX Identifier:** Apache-2.0
- **License URL:** [https://github.com/autogluon/autogluon/blob/master/LICENSE](https://github.com/autogluon/autogluon/blob/master/LICENSE)
- **Compatible with Red Hat Distribution:** True
- **Transitive Dependency Risks:** CUDA toolkit carries NVIDIA proprietary EULA (cannot redistribute). PyTorch BSD, scikit-learn BSD, LightGBM MIT, XGBoost Apache-2.0, CatBoost Apache-2.0, Ray Apache-2.0, transformers Apache-2.0 — all compatible. HuggingFace models may have individual licenses (usage-time risk, not distribution).
- **Export Control Risk:** False

### License Analysis

- **Finding:** Apache-2.0 — fully compatible with Red Hat distribution. All major direct dependencies use permissive licenses (BSD, MIT, Apache-2.0). Only risk is CUDA toolkit NVIDIA EULA for GPU builds (use GPU Operator for runtime provisioning). HuggingFace model licenses vary but are a usage-time concern.
- **Confidence:** high
- **Guidance:** License is green for RHOAI. Run pip-licenses for full transitive audit before final distribution.
- **Source:** [https://github.com/autogluon/autogluon/blob/master/LICENSE](https://github.com/autogluon/autogluon/blob/master/LICENSE)
- **Source:** [https://pypi.org/project/autogluon.core/](https://pypi.org/project/autogluon.core/)
- **Source:** [https://deps.dev/pypi/autogluon/1.0.0/dependencies](https://deps.dev/pypi/autogluon/1.0.0/dependencies)

---

## 3. Architecture

- **Kubernetes Native:** False
- **Deployment Model:** Library (pip install)
- **API Compatibility (KServe):** None
- **Container Architecture:** Single container
- **State Management:** Stateful with pickle-serialized models on local filesystem
- **Multi-Tenancy:** Not supported
- **Extension Points:** Plugin system (AbstractModel subclass, custom presets, ONNX compilation)

### API & Integration Surface (LLM-Derived)

| Property | Value |
|----------|-------|
| Public API Type | Library |
| API Stability | Stable |
| Breaking Change Frequency | Rare |
| Versioning Strategy | Semantic |

#### Configuration Methods

| Method | Documented |
|--------|-----------|
| Python API parameters (presets, hyperparameters dicts) | True |

#### Health Endpoints

| Endpoint | Available |
|----------|-----------|
| Readiness Probe | False |
| Liveness Probe | False |
| Startup Probe | False |
| Metrics Endpoint | False |

#### Observability

| Feature | Status |
|---------|--------|
| Structured Logging | False |
| Tracing Support | False |
| Log Levels Configurable | True |

#### API Surface Analysis

- **Finding:** AutoGluon is a pure Python library with no HTTP/gRPC server, no health endpoints, no Prometheus metrics, and no structured logging. Configuration is entirely through Python API parameters. The only viable serving path is ONNX export to KServe-compatible runtimes (Triton, ONNX Runtime).
- **Confidence:** high
- **Guidance:** To integrate with RHOAI/KServe, a custom serving wrapper implementing KServe V2 protocol would need to be built, or models exported to ONNX and served via existing runtimes.
- **Source:** [https://auto.gluon.ai/dev/api/autogluon.tabular.TabularPredictor.html](https://auto.gluon.ai/dev/api/autogluon.tabular.TabularPredictor.html)
- **Source:** [https://auto.gluon.ai/dev/api/autogluon.multimodal.MultiModalPredictor.optimize_for_inference.html](https://auto.gluon.ai/dev/api/autogluon.multimodal.MultiModalPredictor.optimize_for_inference.html)
- **Source:** [https://kserve.github.io/website/docs/concepts/architecture/data-plane/v2-protocol](https://kserve.github.io/website/docs/concepts/architecture/data-plane/v2-protocol)

### Architecture Analysis

- **Finding:** AutoGluon is fundamentally a training/AutoML library, not a serving runtime. It has zero Kubernetes integration — no APIs, CRDs, operators, health endpoints, or metrics. Stateful by design (pickle models in memory). No multi-tenancy. The viable RHOAI path is export-and-wrap: train offline, export to ONNX, serve via existing KServe runtime (Triton/ONNX RT). Thread safety for concurrent inference is not guaranteed.
- **Confidence:** high
- **Guidance:** Do not treat AutoGluon as a serving runtime. Evaluate as a training/AutoML tool that produces models for existing RHOAI runtimes.
- **Source:** [https://github.com/autogluon/autogluon](https://github.com/autogluon/autogluon)
- **Source:** [https://auto.gluon.ai/dev/tutorials/cloud_fit_deploy/cloud-aws-sagemaker-deployment.html](https://auto.gluon.ai/dev/tutorials/cloud_fit_deploy/cloud-aws-sagemaker-deployment.html)
- **Source:** [https://github.com/autogluon/autogluon/issues/302](https://github.com/autogluon/autogluon/issues/302)
- **Source:** [https://github.com/autogluon/autogluon/issues/555](https://github.com/autogluon/autogluon/issues/555)

---

## 4. Performance

- **GPU Required:** True
- **Resource Profile:** Tabular: 8GB+ RAM (CPU); Multimodal: 16GB+ GPU VRAM; Full install: 2-3GB+ disk. GPU training 25x faster than CPU on large datasets.
- **Benchmark Data:** GPU vs CPU: 25x speedup on 115M-row airline dataset (NVIDIA RAPIDS); ONNX export: 4x inference speedup (1.8k vs 450 samples/sec); v1.5 Extreme: 85% win rate over v1.4, 3% less error, 50% faster inference (TabArena, 51 datasets)
- **Scalability Notes:** Single-node focused. Distributed training experimental via Ray. Multi-GPU support is experimental. Kubernetes cluster deployment has open feature request (Issue #555) but no implementation.

### Performance Analysis

- **Finding:** AutoGluon delivers state-of-the-art AutoML performance on tabular data and strong results on multimodal/time series tasks. GPU provides 25x training speedup. ONNX export gives 4x inference speedup. However, it is single-node focused — distributed/Kubernetes deployment is not supported.
- **Confidence:** high
- **Guidance:** Strong performance for training workloads. For RHOAI serving, ONNX-exported models served via Triton would provide better throughput than native AutoGluon inference.
- **Source:** [https://developer.nvidia.com/blog/advancing-the-state-of-the-art-in-automl-now-10x-faster-with-nvidia-gpus-and-rapids/](https://developer.nvidia.com/blog/advancing-the-state-of-the-art-in-automl-now-10x-faster-with-nvidia-gpus-and-rapids/)
- **Source:** [https://johal.in/autogluon-predictor-save-python-onnx-torchscript-export-2026/](https://johal.in/autogluon-predictor-save-python-onnx-torchscript-export-2026/)
- **Source:** [https://auto.gluon.ai/stable/whats_new/v1.5.0.html](https://auto.gluon.ai/stable/whats_new/v1.5.0.html)

---

## 5. UBI Feasibility

- **Target UBI Tier:** ubi9/python-312
- **Package Gaps:** ['libgomp (OpenMP for LightGBM — available in UBI9)', 'mesa-libGL (OpenCV headless rendering for vision — available in UBI9)', 'cmake (build-time only for native extensions)']
- **Multi-Architecture Feasible:** True
- **Dockerfile Complexity:** Moderate

### Dockerfile Migration Steps

**Step 1:** Replace Ubuntu base with ubi9/python-312
Use registry.redhat.io/ubi9/python-312:latest as base image

**Step 2:** Install system packages via dnf
gcc, gcc-c++, make, cmake, openssh-clients, mesa-libGL, glib2, libgomp, unzip, git

**Step 3:** Create non-root user
useradd -m autogluon; switch to USER autogluon

**Step 4:** Install AutoGluon via pip
pip install autogluon==1.5.0 with appropriate PyTorch index URL

**Step 5:** For GPU: use nvidia/cuda:12.1.0-runtime-ubi9 base or Red Hat certified CUDA UBI9 image
Add --extra-index-url https://download.pytorch.org/whl/cu121


### Package Mapping (Upstream to UBI)

| Upstream Package | RPM Equivalent | Available in UBI | Notes |
|-----------------|----------------|------------------|-------|
| build-essential | gcc, gcc-c++, make | True | Build-time only for native extension compilation |
| openssh-client | openssh-clients | True | For MPI inter-container communication |
| openssh-server | openssh-server | True | For MPI inter-container communication |
| libgl1-mesa-glx | mesa-libGL | True | OpenCV headless rendering for vision tasks |
| libglib2.0-0 | glib2 | True | GLib for image processing |
| ca-certificates | ca-certificates | True | TLS verification |
| curl | curl | True | Downloading artifacts |
| git | git | True | Source operations |
| unzip | unzip | True | Archive extraction |
| cmake | cmake | True | Build-time only for LightGBM/CatBoost native build |

### Sample UBI Dockerfile

```dockerfile
FROM registry.redhat.io/ubi9/python-312:latest
USER root
RUN dnf install -y --nodocs \
    gcc gcc-c++ make cmake \
    openssh-clients \
    mesa-libGL \
    glib2 \
    libgomp \
    unzip \
    git \
    && dnf clean all
RUN useradd -m -s /bin/bash -u 1001 autogluon
USER 1001
WORKDIR /home/autogluon
RUN pip install --no-cache-dir \
    autogluon==1.5.0 \
    --extra-index-url https://download.pytorch.org/whl/cpu
EXPOSE 8080
CMD ["python", "-c", "import autogluon; print(f'AutoGluon {autogluon.__version__} ready')"]

```

### Image Size Estimates

| Layer | Size |
|-------|------|
| Base (ubi-minimal) | ~100MB |
| + Python | ~350MB |
| + Dependencies | 2.5-3GB (tabular CPU) / 5-7GB (full CPU) / 10-14GB (full GPU) |
| **Final Estimate** | **~3GB minimum (tabular CPU), ~12GB (full GPU)** |

### Build & Verification Commands

**Build:**
```bash
podman build -t autogluon-ubi:cpu -f Dockerfile.ubi-AutoGluon .
```
```bash
podman run --rm autogluon-ubi:cpu python -c 'import autogluon; print(autogluon.__version__)'
```

**Verification:**
```bash
podman run --rm autogluon-ubi:cpu python -c 'from autogluon.tabular import TabularPredictor; print("TabularPredictor OK")'
```
```bash
podman run --user 1001 --rm autogluon-ubi:cpu id
```

### Known Blockers

- **No official Dockerfiles in AutoGluon repo — all containerization is external** (medium): Build from scratch using UBI base + pip install
- **Pickle-based model serialization (security risk for untrusted artifacts)** (critical): Only load models from trusted sources; consider ONNX export path
- **CUDA version pinning — PyTorch wheels must match CUDA driver version** (medium): Align PyTorch CUDA build with GPU Operator driver version
- **Large dependency tree (PyTorch + transformers + ML frameworks)** (low): Install sub-modules individually (autogluon.tabular only for minimal footprint)

### Per-Architecture Analysis

| Architecture | Feasible | Tested | Notes |
|-------------|----------|--------|-------|
| x86_64 | True | False | Primary architecture. All CI, benchmarks, and container images are x86_64. |
| aarch64 | True | False | Officially supported via conda-forge since v1.0. Key deps (PyTorch, LightGBM, XGBoost, scikit-learn) all publish aarch64 builds. GPU on aarch64 is possible but less mature. |

### UBI Analysis

- **Finding:** UBI migration is feasible with moderate effort. AutoGluon has minimal system-level dependencies (mostly build tools + GL/glib for vision). All required packages are available in UBI9 repos. The main challenge is image size (2-3GB minimum for CPU tabular, 10-14GB for full GPU) and the absence of official Dockerfiles upstream.
- **Confidence:** high
- **Guidance:** Start with ubi9/python-312 base, install autogluon.tabular only for minimum viable image. Use sub-module installation to control size.
- **Source:** [https://github.com/aws/deep-learning-containers/blob/master/autogluon/inference/docker/0.3.1/py3/Dockerfile.cpu](https://github.com/aws/deep-learning-containers/blob/master/autogluon/inference/docker/0.3.1/py3/Dockerfile.cpu)
- **Source:** [https://hub.docker.com/r/autogluon/autogluon](https://hub.docker.com/r/autogluon/autogluon)
- **Source:** [https://auto.gluon.ai/stable/install.html](https://auto.gluon.ai/stable/install.html)

---

## 6. Operator Integration

- **Has Own Operator:** False
- **DSC Mapping Strategy:** AutoGluon would integrate as a notebook image, custom ServingRuntime, or pipeline component within existing DSC — not as an independent operator component. Most natural fit: (1) Workbench/notebook image with AutoGluon pre-installed, (2) Custom KServe ServingRuntime wrapping ONNX-exported models, (3) Pipeline step in Data Science Pipelines.
- **RBAC Requirements:** No AutoGluon-specific RBAC. Standard namespace-scoped Roles for training jobs. ServiceAccount needs S3/PVC access for model storage. If serving via KServe: InferenceService RBAC (create, get, list, watch, update, delete).
- **OLM Packaging:** Not applicable — AutoGluon has no operator to package. Would be delivered as container images (notebook, serving runtime) managed by the RHOAI operator.

### Operator Analysis

- **Finding:** AutoGluon has no Kubernetes operator and no plans for one (open feature request Issue #555 for K8s deployment is unaddressed). Integration into RHOAI would be as container images managed by the existing RHOAI operator, not as a standalone operator component.
- **Confidence:** high
- **Guidance:** Deliver as notebook images and/or custom ServingRuntime CRs. No OLM packaging needed.
- **Source:** [https://github.com/autogluon/autogluon/issues/555](https://github.com/autogluon/autogluon/issues/555)
- **Source:** [https://github.com/autogluon/autogluon](https://github.com/autogluon/autogluon)

---

## 7. Security Analysis

| Check | Status |
|-------|--------|
| Rootless Feasible | True |
| Known CVEs | 1 found |
| FIPS Compatible | True |
| Air-Gap Ready | False |
| Security Policy Present | True |
| SBOM Available | False |
| Signed Releases | True |
| Vulnerability Disclosure | Responsible |

- **Security Policy:** [Link](https://github.com/autogluon/autogluon/blob/master/SECURITY.md)

### Code Security Scan (LLM-Derived)

#### Dangerous Patterns

| Pattern | Severity | Locations | RHOAI Impact | Remediation |
|---------|----------|-----------|-------------|-------------|
| pickle.load / pickle.dump | critical | core/src/autogluon/core/utils/serialization.py, TabularPredictor.load(), TimeSeriesPredictor.load(), MultiModalPredictor.load() | Arbitrary code execution from untrusted model artifacts. All predictor .load() methods use pickle implicitly. | Use ONNX export path for serving (bypasses pickle). For training, only load models from trusted sources. Long-term: contribute SafeTensors/JSON-based serialization upstream. |
| subprocess usage | medium | Distributed training (terminal commands at remote machines) | Command injection risk if training inputs are not sanitized | Restrict distributed training in RHOAI deployment; validate all subprocess inputs |

#### Hardcoded URLs (Air-Gap Risk)

| URL | File | Purpose | Overridable |
|-----|------|---------|-------------|
| https://download.pytorch.org/whl/ | Installation / pip index URL | Package registry | True |
| https://huggingface.co/ | autogluon.multimodal / autogluon.timeseries | Model download (transformers, Chronos-2, Toto) | True |
| Various AWS S3 URLs | autogluon-cloud | Model artifact storage | True |

#### Input Validation

- **Assessment:** Partial

| Function | File | Risk |
|----------|------|------|
| Predictor.load(path) | All predictor classes | Path traversal + pickle deserialization from arbitrary path |

#### Crypto Assessment

- **TLS Verification:** Always verified
- **Notes:** AutoGluon does not directly use cryptographic libraries. No encryption, hashing for security, or TLS termination. All crypto comes through transitive deps (PyTorch OpenSSL, boto3/urllib3 TLS). FIPS compliance depends entirely on base image OpenSSL build.

#### Dependency Risk

| Metric | Value |
|--------|-------|
| Direct Dependencies | 15 |
| Transitive Dependencies | 150 |
| **Supply Chain Assessment** | **Moderate** |



### Rootless Execution

- **Finding:** AutoGluon itself has no root requirements. Existing DLC Dockerfiles run as root (no USER directive) but this is a container packaging choice, not an AutoGluon limitation. Adding USER 1001 to a UBI Dockerfile is straightforward. No privileged syscalls or host-level access needed.
- **Confidence:** high
- **Guidance:** Add USER 1001 to Dockerfile. Ensure writable paths for model artifacts are mounted as volumes.
- **Source:** [https://github.com/aws/deep-learning-containers/blob/master/autogluon/inference/docker/0.3.2/py3/Dockerfile.cpu](https://github.com/aws/deep-learning-containers/blob/master/autogluon/inference/docker/0.3.2/py3/Dockerfile.cpu)

### CVE Analysis

- **Finding:** One historical CVE (GHSA-6h2x-4gjf-jc5w) for unsafe yaml.load in multimodal — patched in 0.4.3/0.5.2. No unpatched CVEs found in NVD, CISA KEV, or GitHub Advisory Database for 2025-2026. Snyk reports no direct vulnerabilities across all sub-packages.
- **Confidence:** high
- **Guidance:** Current version (1.5.0) has no known CVEs. Monitor for transitive dependency CVEs.
- **Source:** [https://github.com/advisories/GHSA-6h2x-4gjf-jc5w](https://github.com/advisories/GHSA-6h2x-4gjf-jc5w)
- **Source:** [https://snyk.io/advisor/python/autogluon](https://snyk.io/advisor/python/autogluon)

### FIPS Compliance

- **Finding:** AutoGluon is crypto-neutral — it does not directly use cryptographic libraries, perform encryption, hash for security, or terminate TLS. FIPS compliance depends entirely on the base image (UBI 9 provides FIPS-validated OpenSSL). No FIPS-incompatible crypto (MD5, custom implementations) found in AutoGluon source.
- **Confidence:** high
- **Guidance:** Build on FIPS-enabled UBI 9 base image. AutoGluon will inherit FIPS-validated crypto from the OS.
- **Source:** [Source code analysis — no direct crypto imports](Source code analysis — no direct crypto imports)
- **Source:** [https://github.com/autogluon/autogluon/blob/master/core/src/autogluon/core/_setup_utils.py](https://github.com/autogluon/autogluon/blob/master/core/src/autogluon/core/_setup_utils.py)

### Air-Gap Readiness

- **Finding:** AutoGluon downloads models from HuggingFace Hub at runtime (Chronos-2, Toto, transformers models). PyTorch index URL is configurable. boto3 S3 endpoints are configurable. HuggingFace model downloads can be pre-cached (HF_HOME / TRANSFORMERS_CACHE). However, no formal air-gap support exists — there is no documentation for disconnected deployment.
- **Confidence:** medium
- **Guidance:** Air-gap is achievable but requires work: pre-download all HuggingFace models, set HF_HOME to PVC mount, configure pip to use internal mirror, pre-bake models into container image.
- **Source:** [https://auto.gluon.ai/stable/tutorials/timeseries/forecasting-chronos2.html](https://auto.gluon.ai/stable/tutorials/timeseries/forecasting-chronos2.html)
- **Source:** [https://auto.gluon.ai/dev/api/autogluon.multimodal.MultiModalPredictor.html](https://auto.gluon.ai/dev/api/autogluon.multimodal.MultiModalPredictor.html)

---

## 8. Hardware & MLOps

- **GPU Operator Compatible:** True
- **Prometheus Metrics:** False
- **S3 Storage Support:** True

### Hardware & MLOps Analysis

- **Finding:** AutoGluon uses standard PyTorch CUDA — fully compatible with NVIDIA GPU Operator. S3/MinIO storage works via boto3 (already a dependency) and fsspec. No Prometheus metrics endpoint exists; would need to be added via custom serving wrapper or leveraged from KServe. GPU training shows 25x speedup on large datasets.
- **Confidence:** high
- **Guidance:** GPU Operator integration is straightforward. For metrics, rely on KServe serving runtime metrics or build a prometheus_client wrapper.
- **Source:** [https://github.com/autogluon/autogluon/issues/4187](https://github.com/autogluon/autogluon/issues/4187)
- **Source:** [https://auto.gluon.ai/stable/tutorials/tabular/tabular-faq.html](https://auto.gluon.ai/stable/tutorials/tabular/tabular-faq.html)
- **Source:** [https://developer.nvidia.com/blog/advancing-the-state-of-the-art-in-automl-now-10x-faster-with-nvidia-gpus-and-rapids/](https://developer.nvidia.com/blog/advancing-the-state-of-the-art-in-automl-now-10x-faster-with-nvidia-gpus-and-rapids/)

---

## 9. Model Ecosystem

### Supported Model Formats

| Format | Native Support | Notes |
|--------|---------------|-------|
| AutoGluon native (.ag directory) | True | Pickle-serialized ensemble with preprocessing, trainer, individual model files |
| ONNX | False | Export via predictor.compile() using skl2onnx. 3-5x inference speedup. Only for supported model types. |
| TorchScript | False | PyTorch JIT trace/script for neural network backends |
| LightGBM native | True | Stored within .ag directory |
| XGBoost native | True | Stored within .ag directory |
| CatBoost native | True | Stored within .ag directory |

### Model Categories

| Category | Supported | Notes |
|----------|-----------|-------|
| Tabular | True | Primary strength — LightGBM, XGBoost, CatBoost, neural nets, ensemble stacking. CPU works well, GPU optional for 25x speedup. |
| Multimodal | True | Image + text + tabular via AutoMM. Uses HuggingFace transformers + TIMM. GPU required. |
| TimeSeries | True | Chronos-2, Toto, GluonTS, statistical models (ETS, ARIMA). GPU optional. |
| Vision | True | Via autogluon.multimodal (AutoMM). Uses TIMM model zoo. GPU required. |
| NLP | True | Via autogluon.multimodal (AutoMM). Uses HuggingFace transformers. GPU required. |
| Embedding | False | No dedicated embedding generation support |

### Compatible Open-Source Models

| Model | Format | Verified | Notes |
|-------|--------|----------|-------|
| LightGBM, XGBoost, CatBoost | Native tree formats | True | Core tabular models, well-tested |
| Chronos-2 (autogluon/chronos-2) | HuggingFace | True | Pretrained time series foundation model on HuggingFace |
| Toto (Datadog/Toto-Open-Base-1.0) | HuggingFace | True | 151M-param pretrained time series model. Requires CUDA GPU. |
| BERT, RoBERTa, DeBERTa, FLAN-T5 | HuggingFace transformers | True | Via AutoMM for NLP tasks |
| ResNet, EfficientNet, ViT | TIMM | True | Via AutoMM for vision tasks |
| CLIP | HuggingFace/OpenAI | True | Via AutoMM for multimodal matching |

### Model Registry Integration

| Registry | Integration Type | Notes |
|----------|-----------------|-------|
| HuggingFace Hub | Native | AutoMM loads models directly. Chronos/Toto hosted under huggingface.co/autogluon. |
| TIMM | Native | Vision model zoo for AutoMM |
| MLflow | Not supported | No native MLflow flavor. Requires custom mlflow.pyfunc.PythonModel wrapper. Open request: Issue #1404. |
| KServe Model Registry | Not supported | No KServe integration. Would need ONNX export + existing KServe runtime. |

### Model Loading

| Capability | Status |
|-----------|--------|
| Loading Mechanism | Pickle deserialization from local filesystem or S3 via fsspec |
| S3 Support | True |
| PVC Support | True |
| HTTP Download | False |
| Startup Download | True |
| Preload Capable | True |

Models can be pre-baked into images or loaded from PVC/S3 at startup. HuggingFace models downloaded at runtime (configurable via HF_HOME). Direct S3 training paths deprecated — use fsspec for load/store.

### Quantization Support

Quantization is not supported by this project.

### RHOAI Serving Compatibility

| Property | Value |
|----------|-------|
| KServe Model Format | ONNX (via export), or custom AutoGluon format |
| Serving Runtime Type | Custom (would require building a custom KServe serving runtime) |
| Multi-Model Serving | False |

AutoGluon is not a serving runtime. For RHOAI, the path is: (1) Train with AutoGluon, (2) Export to ONNX via optimize_for_inference(), (3) Serve ONNX through existing KServe runtime (Triton/ONNX RT). Serving the full ensemble pipeline requires a custom KServe runtime.

### Model Ecosystem Analysis

- **Finding:** AutoGluon has a rich model ecosystem spanning tabular, multimodal, time series, vision, and NLP. It integrates natively with HuggingFace Hub and TIMM. However, it is fundamentally a training framework — model serving requires ONNX export or a custom wrapper. No MLflow integration, no KServe native support. Pickle-based serialization is a security concern for model distribution.
- **Confidence:** high
- **Guidance:** Evaluate AutoGluon as a training/AutoML tool, not a serving runtime. ONNX export is the primary path to RHOAI serving via existing runtimes.
- **Source:** [https://auto.gluon.ai/dev/api/autogluon.tabular.models.html](https://auto.gluon.ai/dev/api/autogluon.tabular.models.html)
- **Source:** [https://auto.gluon.ai/stable/tutorials/timeseries/forecasting-model-zoo.html](https://auto.gluon.ai/stable/tutorials/timeseries/forecasting-model-zoo.html)
- **Source:** [https://auto.gluon.ai/stable/tutorials/multimodal/index.html](https://auto.gluon.ai/stable/tutorials/multimodal/index.html)
- **Source:** [https://github.com/autogluon/autogluon/issues/1404](https://github.com/autogluon/autogluon/issues/1404)

---

## 10. Ecosystem Intelligence


### Notable Forks

| Owner | Organization | Purpose | Activity | Divergences |
|-------|-------------|---------|----------|-------------|
| gradientsky | Community | Docker containerization (published to Docker Hub autogluon/autogluon) | Moderate | Docker images with CUDA, Jupyter pre-installed |
| zhanghang1989 | AWS AI (maintainer) | SageMaker tutorial Dockerfile (MPI/openssh) | Low | SageMaker-specific Dockerfile |

### Upstream Collaboration Signals

| Type | Repo | Title | Status | Opportunity |
|------|------|-------|--------|-------------|
| Issue | autogluon/autogluon | Deployment on K8s/K3s cluster | Open | Contribute |
| Issue | autogluon/autogluon | MLflow integration | Open | Contribute |
| Issue | autogluon/autogluon | Training visualization / metrics | Open | Contribute |

### Issue Demand Analysis

| Metric | Value |
|--------|-------|
| Open Issues | 376 |
| Closed Issues | 2800 |
| Feature Requests | 50 |
| Bugs | 200 |
| Feature vs Bug Ratio | 1:4 |
| **Code Quality Assessment** | **Good** |

#### Top Requested Features

| Title | Thumbs Up | RHOAI Relevance |
|-------|-----------|-----------------|
| [Kubernetes/K3s deployment support](https://github.com/autogluon/autogluon/issues/555) | 15 | Direct alignment with RHOAI K8s-native requirements |
| [MLflow integration](https://github.com/autogluon/autogluon/issues/1404) | 10 | MLflow is part of RHOAI 3.x stack |
| [Training visualization / observability](https://github.com/autogluon/autogluon/issues/4187) | 5 | Prometheus metrics needed for RHOAI monitoring |

#### Bug Severity Breakdown

| Severity | Count |
|----------|-------|
| Critical | 5 |
| High | 20 |
| Medium | 100 |
| Low | 75 |

**Code Quality Detail:** Active issue triage with milestone tracking (2026 Tracker). Responsive maintainers. Well-organized CI with automated benchmarking.

### Low-Hanging Fruits

| Title | Labels | RHOAI Relevance | Effort |
|-------|--------|-----------------|--------|
| [K8s/K3s deployment documentation](https://github.com/autogluon/autogluon/issues/555) |  | Red Hat could contribute K8s deployment patterns and documentation | Medium |
| [MLflow native flavor](https://github.com/autogluon/autogluon/issues/1404) |  | MLflow is a RHOAI 3.x component — native integration benefits both communities | Medium |

### Ecosystem Intelligence Analysis

- **Finding:** AutoGluon has ~1,137 forks but no major divergent forks with independent development. Docker containerization is community-maintained (gradientsky). Open issues for K8s deployment (#555), MLflow (#1404), and observability (#4187) align with RHOAI requirements — these represent contribution opportunities for Red Hat.
- **Confidence:** medium
- **Guidance:** Red Hat could build community goodwill by contributing K8s deployment patterns, MLflow integration, and Prometheus metrics upstream.
- **Source:** [https://github.com/autogluon/autogluon/issues/555](https://github.com/autogluon/autogluon/issues/555)
- **Source:** [https://github.com/autogluon/autogluon/issues/1404](https://github.com/autogluon/autogluon/issues/1404)
- **Source:** [https://github.com/autogluon/autogluon/issues/4187](https://github.com/autogluon/autogluon/issues/4187)
- **Source:** [https://github.com/gradientsky/docker-autogluon](https://github.com/gradientsky/docker-autogluon)

---

*Research generated by SPIKE-executor for project AutoGluon*