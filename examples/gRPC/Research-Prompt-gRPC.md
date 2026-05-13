# SPIKE Research Brief: gRPC

You are conducting an exhaustive RHOAI SPIKE investigation for **gRPC**.
Your goal is to produce state-of-the-art research that goes beyond what human engineers can do manually. Fill in EVERY field in `Research-Findings-gRPC.yaml` and update the corresponding `.md` report.

**Repository:** https://github.com/gRPC

## Research Rules

1. **No placeholder data.** Every field must have a real value or be explicitly marked as "Not available — [reason]".
2. **Real URLs only.** Every `evidence` list must contain actual, verifiable URLs. Never invent or guess URLs.
3. **Explain, don't just label.** "true/false" is never enough. Every finding must explain WHY and include supporting data.
4. **Confidence levels matter.** Use "high" only when you verified against primary sources. Use "medium" when inferred from docs. Use "low" when based on indirect evidence.
5. **RHOAI lens.** Every finding and guidance must be framed from the perspective of "what does this mean for RHOAI integration?"
6. **Self-verification.** After completing each section, re-read your findings and ask:
   - Did I verify each URL I cited actually exists?
   - Did I confuse this project with a similarly-named one?
   - Are my star/fork/contributor counts from the correct repository (https://github.com/gRPC)?
   - Did I attribute capabilities to this project that actually belong to a dependency?
7. **Cite primary sources.** Prefer links to the actual repo files (README.md, LICENSE, Dockerfile) over blog posts or third-party summaries. Secondary sources should supplement, not replace.

---

## RHOAI Integration Context (Knowledge Base v3.x)

Use this section as the authoritative reference for evaluating gRPC against RHOAI integration requirements. Every finding you produce must be framed against these concrete criteria.

**Reference Documentation:**

- https://www.redhat.com/en/products/ai

- https://docs.redhat.com/en/documentation/red_hat_ai/3

- https://catalog.redhat.com/en/software/containers/rhoai/odh-rhel8-operator/659803c9013347b697337263

- https://access.redhat.com/articles/rhoai-supported-configs-3.x


---

### Platform Architecture (RHOAI 3.x)

**Operator:** `rhoai/odh-rhel8-operator` — API group `datasciencecluster.opendatahub.io/v1`

**Primary CRs:** DSCInitialization, DataScienceCluster

**DSC Components (spec.components):**

- `kserve` (sub-fields: modelsAsService, nim, rawDeploymentServiceConfig)


- `modelregistry`


- `dashboard`


- `workbenches`


- `aipipelines`


- `ray`


- `kueue`


- `trustyai`


- `trainer`


- `feastoperator`


- `mlflowoperator`


- `llamastackoperator`



**Supported Architectures:** x86_64, aarch64, ppc64le, s390x

**Serving Controller:** KServe — CR API version `serving.kserve.io/v1alpha1`
- CR types: ServingRuntime, InferenceService
- Auto-runtime selection: True

**Deployment Modes:**

- **RawDeployment** (Standard): Recommended for RHOAI 3.x


- **Serverless** (Advanced): Deprecated in RHOAI 3.x — migrate to RawDeployment — requires: OpenShift Serverless, OpenShift Service Mesh



**REMOVED / Deprecated Components (DO NOT recommend these):**

- **ModelMesh** — Removed in RHOAI 3.0 ([migration guide](https://access.redhat.com/articles/7134025))


- **TGIS** — Removed in RHOAI 3.0 — use vLLM instead


- **caikit-nlp (Caikit-TGIS)** — Removed in RHOAI 3.0 — only standalone Caikit remains


- **Serverless deployment mode** — Deprecated in RHOAI 3.x — migrate to RawDeployment



---

### Security Requirements

**SCC:** `restricted-v2` — all containers MUST:


- must_run_as_non_root: True



- required_drop_capabilities: ['ALL']



- no_privileged_containers: True



- no_host_network: True



- no_host_pid: True



- read_only_root_filesystem: recommended



**FIPS:** Designed for FIPS (RHOAI 2.21+)
- Base image: UBI 9 (RHEL 9 FIPS-validated crypto modules)
- Prohibited crypto: MD5 for security, SHA1 for security, DES, RC4, custom crypto

**Air-Gap Requirements:**


- no_runtime_package_installs: True



- no_hardcoded_external_urls: True



- no_telemetry_phone_home: True



- model_preload_capable: True



**Container Standards:**
- Base image: `registry.access.redhat.com/ubi9/ubi-minimal`
- User: non-root (UID 1001:0 convention)
- Ports: >= 1024 (unprivileged)
- Required labels: io.openshift.tags, io.k8s.display-name, io.k8s.description

---

### KServe V2 Protocol

**Required Endpoints** (the project MUST implement or be adaptable to):

| `GET` | `/v2/health/ready` | Readiness probe |

| `GET` | `/v2/health/live` | Liveness probe |

| `GET` | `/v2/models/{model_name}` | Model metadata |

| `POST` | `/v2/models/{model_name}/infer` | Inference request |


**Optional Endpoints:**

| `POST` | `/v2/models/{model_name}/explain` | Model explanation |

| `GET` | `/metrics` | Prometheus metrics |


**ServingRuntime CR:** Port `8080`, API version `serving.kserve.io/v1alpha1`

---

### Reference Runtimes (for comparison)


**vllm:** Primary LLM serving runtime in RHOAI 3.x
- API: OpenAI-compatible (/v1/chat/completions) + KServe V2

- Variants: NVIDIA GPU, CPU, Intel Gaudi, AMD GPU, Spyre AI (Tech Preview)




**openvino:** Active — deep learning model serving
- API: KServe V2



- Formats: TensorFlow SavedModel, ONNX, OpenVINO IR, PyTorch, Caffe


**caikit_standalone:** Available — Caikit embeddings format only
- API: KServe V2 (gRPC + REST)







---

### Scoring Criteria (14 Checks)

When assessing the project, rate each area using this rubric (0-3 scale):

| Check | Full Pass (3) | Partial (2) | Minimal (1) | Fail (0) |
|-------|---------------|-------------|-------------|----------|

| ubi_base_image | Builds and runs on ubi9/ubi-minimal with no modifications | Builds on UBI but requires additional repos or build workarounds | Requires significant Dockerfile rewrite but feasible | Fundamental dependency not available on UBI (e.g., musl libc) |

| ubi_package_deps | All system packages available in UBI repos | 1-2 packages need RPM building or alternatives | Multiple packages missing, complex workarounds needed | Core dependency cannot be satisfied on UBI |

| ubi_multi_arch | x86_64 and aarch64 builds verified | x86_64 works, aarch64 feasible but untested | x86_64 only, aarch64 has known blockers | Architecture-specific code prevents multi-arch |

| ubi_dockerfile | Complete buildable Dockerfile passes podman build | Dockerfile builds with minor manual fixes | Dockerfile skeleton exists but significant work needed | No feasible Dockerfile path identified |

| operator_dsc_cr | Clear DSC component mapping, CR schema defined | DSC integration path identified, details pending | No existing operator, custom DSC component needed | Architecture incompatible with DSC model |

| operator_rbac | Namespace-scoped RBAC, no cluster-admin needed | Some ClusterRole needed but scoped appropriately | Broad cluster permissions required | Requires cluster-admin or host-level access |

| operator_olm | OLM-compatible, CSV defined, catalog ready | Can be packaged for OLM with moderate effort | OLM packaging possible but complex | Cannot be packaged for OLM |

| sec_rootless | Runs as non-root under restricted-v2 SCC | Runs non-root but needs capability additions | Root required for some operations, workaround possible | Requires root or privileged SCC |

| sec_cve_scan | No critical/high CVEs in image or dependencies | Known CVEs with patches available | Unpatched medium CVEs present | Critical unpatched CVE with no workaround |

| sec_fips_crypto | Uses FIPS-validated crypto providers (OpenSSL/RHEL) | Can be configured for FIPS with minor changes | Custom crypto usage needs significant refactoring | Hardcoded non-FIPS crypto with no replacement path |

| sec_airgap | No external URLs at runtime, all deps pre-loadable | External URLs exist but all overridable via config | Some hardcoded URLs, partial override support | Downloads packages/models at runtime from hardcoded URLs |

| hw_gpu_alloc | Works with nvidia.com/gpu resource requests via GPU Operator | GPU works but requires custom device plugin config | GPU support exists but untested on NVIDIA GPU Operator | No GPU support or incompatible device allocation |

| hw_prometheus | /metrics endpoint with standard Prometheus format | Metrics available but non-standard format | Basic metrics, significant gaps | No metrics endpoint |

| hw_s3_storage | Native S3/MinIO model storage with configurable endpoint | S3 support via plugin or wrapper | Local filesystem only, S3 adapter possible | No object storage support path |


**Domain Weights:** UBI Feasibility (25%), Operator Integration (20%), Security & Hardening (30%), Hardware & MLOps (25%)
**Decision Bands:** GO >= 80, PIVOT 55-79, NO-GO < 55
**Security Gate:** Any security check scoring 0 blocks GO regardless of total score.

---


## Section 1: Community Health

### 1.1 Basic Metrics
Search the GitHub repository for:
- Star count, fork count, watcher count
- Total contributor count
- Open issue count and closed issue count
- Calculate median issue close time from recent issues (last 50-100)

**Sources to check:** GitHub repo main page, GitHub API `/repos/gRPC`, Contributors page

### 1.2 Governance & Leadership
- Search for `GOVERNANCE.md`, `CODEOWNERS`, `MAINTAINERS`, `OWNERS` files in the repo root
- Determine governance model: Is this BDFL (single person controls), committee-based, foundation-governed (CNCF, LF AI), or corporate-led?
- Identify steering committee members if any exist (check governance docs, meeting notes)
- List the top 5-10 maintainers with their GitHub handles, organizational affiliations, and roles
- Identify major organizations contributing (check contributor affiliations, sponsorship pages, blog posts)
- For each organization, document their contribution type (Code / Funding / Infrastructure / Governance) with evidence URLs

**Sources to check:** GOVERNANCE.md, CODEOWNERS, MAINTAINERS, OWNERS, GitHub org pages, contributor profiles, blog posts, foundation pages

### 1.3 Community Engagement
- Find ALL communication channels: Slack workspaces, Discord servers, mailing lists (Google Groups, Mailman), forums, IRC channels
- For each channel, assess activity level (check message frequency, last activity date)
- Check for regular community meetings: look for meeting notes, calendar links, YouTube recordings
- Document meeting frequency (Weekly / Biweekly / Monthly / Ad-hoc)

**Sources to check:** README.md "Community" section, CONTRIBUTING.md, project website, GitHub Discussions, Slack/Discord invite links

### 1.4 Release Health
- Count total releases from GitHub Releases page
- Record latest and previous release versions and dates
- Calculate average days between the last 5-10 releases
- Assess release cadence: Regular (predictable schedule), Irregular (no pattern), Stale (>6 months since last release)
- Check release process: Tag-based, branch-based, or rolling
- Assess changelog quality: Does each release have detailed notes? Are breaking changes called out?

**Sources to check:** GitHub Releases page, CHANGELOG.md, release blog posts

### 1.5 PR & Code Quality
- Check branch protection rules: How many reviewers required? Which CI checks must pass?
- List all CI checks that run on PRs (lint, unit tests, integration tests, security scan, build, etc.)
- Determine merge policy (squash, merge commit, rebase)
- Estimate average PR review time from recent merged PRs
- Look for Dependabot, Renovate, or other dependency update automation

**Sources to check:** `.github/workflows/`, branch protection settings (if visible), recent merged PRs, `.github/dependabot.yml`, `renovate.json`

### 1.6 Test Infrastructure & Coverage (CRITICAL SECTION)
This section requires deep analysis. Go beyond surface-level metrics.

- **CI System:** Identify the CI system (GitHub Actions, Jenkins, CircleCI, etc.) and link to its config
- **Test Frameworks:** List all test frameworks used (pytest, unittest, go test, jest, etc.)
- **Coverage:** Find test coverage percentage from CI badges, codecov/coveralls reports, or CI logs. Link to coverage report.
- **Test Types:** Identify which types exist: unit, integration, e2e, performance, fuzz, property-based
- **Test Execution Time:** How long do CI tests take? (check workflow run times)
- **Flaky Tests:** Look for flaky test issues, retry mechanisms in CI config, or `@pytest.mark.flaky` markers

**CRITICAL — Untested Areas Analysis:**
For each major module/package in the source code:
1. Check if it has corresponding test files
2. For modules WITHOUT adequate test coverage, identify the specific functions that matter for RHOAI:
   - Model loading / serving functions → RHOAI will need to patch these for UBI/KServe. Without tests, regression risk is uncontrolled.
   - Container entrypoint / startup logic → RHOAI needs rootless execution. Untested startup paths could break under restricted-v2 SCC.
   - Configuration / environment parsing → RHOAI operator will inject config via environment. Untested config paths could cause silent failures.
   - Health check / readiness endpoints → KServe probes these. Untested endpoints could cause rolling update failures.
   - GPU initialization / device selection → RHOAI GPU Operator manages device allocation. Untested GPU paths could cause scheduling conflicts.
   - Metrics / observability endpoints → RHOAI scrapes Prometheus metrics. Untested metrics could produce wrong data in dashboards.
3. For each untested area, explain specifically why it is critical from an RHOAI integration perspective

**Sources to check:** `.github/workflows/`, `tests/`, `test_*/`, `*_test.go`, CI badges in README, codecov/coveralls dashboards, `setup.cfg`, `pyproject.toml`, `Makefile` test targets

### 1.6b LLM-Derived Coverage Analysis (ANALYZE THE CODE YOURSELF)
**Do not just report published coverage numbers.** If the community does not publish coverage data, you MUST derive it yourself by analyzing the repository structure. This is open source — you have full access.

- **Count test files vs source files per module:** Browse the repository directory structure. For each top-level module/package, count the number of source files and corresponding test files. Calculate the test-to-source ratio.
- **Identify untested modules:** List modules with ZERO corresponding test files. For each, explain why the lack of tests is risky from an RHOAI perspective (e.g., "model loading code has no tests — regression risk for KServe integration").
- **Read sample tests to assess quality:** Open 3-5 representative test files and analyze:
  - Mocking strategy: Are tests heavily mocked (unit-only) or do they test real integrations?
  - Fixture patterns: Shared fixtures vs per-test setup vs factory pattern?
  - Assertion quality: Strong specific assertions vs weak `assert True` / `assert result is not None`?
  - Edge case coverage: Do tests cover error paths, boundary conditions, invalid inputs?
- **Estimate overall coverage:** Based on the test-to-source ratio and test quality analysis, provide your best estimate of actual test coverage (e.g., "~60-70% for core modules, ~20% for CLI/utility code").

Fill in the `derived_coverage` sub-section under `test_infrastructure` with ALL these findings.

### 1.8 Code Quality (LLM-Derived — ANALYZE THE CODE YOURSELF)
**Analyze the codebase directly** for quality signals. Do not rely on external reports — examine the source code.

- **Language breakdown:** Check repository language statistics (GitHub shows this, or infer from file extensions)
- **Type safety:** Search for type hints in source files. Check for `mypy`, `pyright`, or `pytype` in CI config or `pyproject.toml`. Is type checking enforced in CI?
- **Code style:** Look for linter configs (`.flake8`, `ruff.toml`, `.eslintrc`), formatter configs (`pyproject.toml [tool.black]`, `.prettierrc`). Are they enforced in CI?
- **Error handling:** Read 5-10 key source files. How are errors handled? Custom exceptions? Bare `except:`? Graceful degradation or crash-on-error?
- **Documentation coverage:** Sample public modules — what percentage have docstrings? Are they informative or boilerplate?
- **Complexity hotspots:** Identify files with deeply nested logic, unusually long functions (>100 lines), or high cyclomatic complexity

Fill in the `code_quality` sub-section under `community_health`.

**Sources to check:** `pyproject.toml`, `setup.cfg`, `.flake8`, `ruff.toml`, `.mypy.ini`, `tox.ini`, source code files, CI workflow configs

### 1.9 Dependency Health (LLM-Derived — ANALYZE DEPENDENCY FILES)
**Analyze the project's dependency files** to assess dependency health.

- **Count dependencies:** Parse `requirements.txt`, `pyproject.toml`, `setup.py`, `go.mod`, `package.json`, `Cargo.toml` — count direct and estimate transitive deps
- **Pinning strategy:** Are versions pinned exactly (`==1.2.3`), ranged (`>=1.2,<2`), or unpinned?
- **Lock file:** Is there a `poetry.lock`, `Pipfile.lock`, `requirements.txt` with hashes, `go.sum`?
- **Heavy dependencies:** Identify the largest/most impactful dependencies (PyTorch, TensorFlow, CUDA) and their size impact on container images
- **Outdated dependencies:** For key dependencies, check if they are significantly behind the latest version

Fill in the `dependency_health` sub-section under `community_health`.

**Sources to check:** `requirements.txt`, `pyproject.toml`, `setup.py`, `setup.cfg`, `poetry.lock`, `Pipfile`, `go.mod`, `package.json`, `Cargo.toml`

### 1.7 Documentation Quality
- Assess README quality: Does it cover installation, usage, configuration, and architecture?
- Check for API documentation (Swagger/OpenAPI specs, generated docs)
- Check for contributing guide (CONTRIBUTING.md)
- Check for architecture documentation (design docs, ADRs)

**Sources to check:** README.md, docs/ directory, GitHub Pages/Wiki, CONTRIBUTING.md, doc/ directory

---

## Section 2: License

- Identify the primary license from the `LICENSE` or `COPYING` file
- Record the SPDX identifier (e.g., Apache-2.0, MIT, GPL-3.0-only)
- Determine Red Hat distribution compatibility:
  - Apache-2.0, MIT, BSD-2/3-Clause → generally compatible
  - GPL-2.0/3.0, LGPL → requires legal review for linking
  - AGPL, SSPL → generally incompatible for OOTB distribution
- Scan for transitive dependency licenses: check `go.sum`, `requirements.txt`, `package-lock.json`, `Cargo.lock`
- Flag any copyleft or restrictive licenses in the dependency tree
- Assess export control risk (EAR/ITAR relevance for crypto/ML models)

**Sources to check:** LICENSE file, SPDX license list (spdx.org/licenses), `go.sum`, `requirements.txt`, `pyproject.toml`, Red Hat legal requirements for OOTB runtimes

---

## Section 3: Architecture

- Determine if the project is Kubernetes-native (uses K8s APIs, CRDs, controllers)
- Document the deployment model: Deployment, StatefulSet, DaemonSet, Operator-managed, Helm chart
- Assess API compatibility with KServe V2 inference protocol (predict, explain, model metadata endpoints)
- Document container architecture: single container, multi-container pod, sidecar pattern
- Assess state management: stateless, stateful with PVCs, external state store
- Evaluate multi-tenancy support: namespace-isolated, cluster-scoped, not supported
- Identify extension points: plugin system, webhooks, API extensions

**Sources to check:** Kubernetes manifests (deploy/, k8s/, charts/), Dockerfile, CRD definitions, API source code, Helm chart values.yaml

### 3.2 API & Integration Surface (LLM-Derived — ANALYZE THE CODE YOURSELF)
**Analyze the code for integration-relevant patterns.** Do not just report what documentation says — read the source.

- **API type and stability:** What kind of public API does the project expose? (REST, gRPC, CLI, Python library). Are there deprecation warnings, `@experimental` markers, or version pinning?
- **Breaking change history:** Check release notes for breaking changes. How frequently do they occur?
- **Configuration discovery:** Search source code for:
  - Environment variable reads (`os.environ`, `os.getenv`)
  - Config file loading (YAML, JSON, TOML, INI)
  - CLI argument parsing (argparse, click, typer)
  - Document which configuration methods exist and whether they are documented
- **Health endpoints:** Search for health/readiness/liveness/startup probe implementations:
  - `/healthz`, `/readyz`, `/livez`, `/health`, `/ready` patterns
  - HTTP handler registrations for health checks
  - Kubernetes probe-compatible endpoints
- **Observability:** Check for:
  - Structured logging (JSON logs vs plain text) — search for `logging`, `structlog`, `loguru`
  - Tracing support — search for OpenTelemetry, Jaeger, Zipkin imports
  - Log level configuration — are log levels configurable via env vars or config?
  - Metrics endpoint — is there a `/metrics` path with Prometheus format?

Fill in the `api_surface` sub-section under `architecture`.

**Sources to check:** Source code entry points, HTTP handler registrations, logging configuration, OpenTelemetry/tracing imports, config loading code, CLI argument definitions

---

## Section 4: Performance

- Determine GPU requirements (which GPU types, minimum VRAM, multi-GPU support)
- Document CPU/memory resource profile (requests, limits, typical usage)
- Find benchmark data (throughput, latency, tokens/sec for LLM serving)
- Assess scalability: horizontal scaling (multiple replicas), vertical scaling (larger instances), auto-scaling support

**Sources to check:** Hardware requirements docs, benchmark blog posts, performance tuning guides, resource configuration examples

---

## Section 5: UBI Feasibility

- Analyze the project's Dockerfile(s):
  - What base image is currently used? (python:3.11, nvidia/cuda, golang, etc.)
  - What system packages are installed via apt/yum/apk?
  - What build tools are required?
- Map system package dependencies to UBI 9 repositories:
  - Check if each package exists in `ubi9/ubi-minimal` or requires `ubi9` full
  - Identify packages that don't exist in any UBI repo (need alternatives or RPM building)
- Assess multi-architecture feasibility:
  - Does the project support x86_64 and aarch64?
  - Are there architecture-specific dependencies (CUDA, AVX instructions)?
- Rate Dockerfile complexity: Simple (direct swap), Moderate (some package substitutions), Complex (significant rebuild), Requires-rewrite

**DETAILED REQUIREMENTS — these fields MUST be filled with real, actionable data:**

1. **Dockerfile Migration Steps:** Provide numbered, concrete steps to port from the current base image to UBI9. Each step must have an `action` (what to do) and `details` (how to do it, including exact commands or package names). Example: "Step 1: Replace base image — Change FROM python:3.11 to FROM registry.access.redhat.com/ubi9/ubi-minimal"

2. **Package Mapping:** For EVERY system package installed via apt/apk in the upstream Dockerfile, provide:
   - The upstream package name (e.g., `libgomp1`)
   - The RPM equivalent in UBI9 (e.g., `libgomp`)
   - Whether it is available in UBI9 repos (true/false)
   - Notes on version differences or alternatives
   If the upstream Dockerfile installs no system packages, state that explicitly.

3. **Sample UBI Dockerfile:** Write a COMPLETE, buildable Dockerfile starting from `registry.access.redhat.com/ubi9/ubi-minimal` that:
   - Installs all required system dependencies via microdnf
   - Installs Python and pip
   - Installs the project's Python/Go/Rust dependencies
   - Sets a non-root USER
   - Exposes the correct port
   - Has a proper ENTRYPOINT/CMD
   This must be a real Dockerfile someone could copy and `podman build`, not a sketch.

4. **Image Size Estimates:** Estimate the image size at each layer:
   - Base ubi-minimal (~95MB)
   - + Python runtime
   - + Project dependencies
   - Final compressed estimate

5. **Build Commands:** Exact `podman build` or `docker build` commands to build the image, including any build args.

6. **Verification Commands:** Commands to verify the built image works:
   - `podman run --rm <image> --version` or equivalent health check
   - `podman run --rm --user 1001:0 <image>` to verify rootless execution
   - Any smoke test commands

7. **Known Blockers:** For each blocker, provide:
   - What the blocker is
   - Severity (critical/high/medium/low)
   - Workaround or mitigation

8. **Per-Architecture Analysis:** For both x86_64 and aarch64:
   - Is the port feasible? (true/false with explanation)
   - Has it been tested? (true/false)
   - Architecture-specific notes (e.g., CUDA only on x86_64, ARM wheel availability)

**Sources to check:** Dockerfile, Dockerfile.*, docker-compose.yml, Makefile build targets, CI build scripts, UBI 9 package list

---

## Section 6: Operator Integration

- Check if the project has its own Kubernetes operator
- If yes, assess: Is it OLM-compatible? Does it use operator-sdk? What CRDs does it define?
- Design DSC (DataScienceCluster) CR mapping strategy: How would this component be managed by the RHOAI operator?
- Document RBAC requirements: What ServiceAccount, Role, RoleBinding, ClusterRole are needed?
- Assess OLM packaging feasibility: Can this be packaged as a CSV? What install modes are needed?

**Sources to check:** operator/ directory, CRD definitions, RBAC manifests (role.yaml, rolebinding.yaml), ClusterServiceVersion examples, Operator SDK docs

---

## Section 7: Security (DEEP ANALYSIS REQUIRED)

### 7.1 CVE Analysis
- Search NVD (nvd.nist.gov) for CVEs matching the project name and its key dependencies
- Search GitHub Security Advisories for the repository
- Search Red Hat CVE database (access.redhat.com/security/cve/) for related CVEs
- For each CVE found: record CVE ID, severity (CVSS), affected versions, fix status
- Assess overall CVE risk: are there unpatched critical/high CVEs?

### 7.2 Rootless Execution
- Check Dockerfile for `USER` directive (does it run as non-root?)
- Check if the process binds to privileged ports (<1024)
- Check for volume mount requirements that need root (e.g., /var/run/docker.sock)
- Check for capabilities requirements (NET_ADMIN, SYS_PTRACE, etc.)
- Assess feasibility under OpenShift restricted-v2 SCC

### 7.3 FIPS Compliance
- Identify ALL crypto libraries used (OpenSSL, BoringSSL, Go crypto, Python hashlib, PyCryptodome, etc.)
- Determine if FIPS-validated providers can be substituted (OpenSSL with FIPS module, Go FIPS mode)
- Check for hardcoded crypto algorithms that aren't FIPS-approved
- Search for TLS/SSL configuration points

### 7.4 Air-Gap Readiness
- Grep source code for hardcoded external URLs (HTTP/HTTPS calls)
- Check for package manager calls at runtime (pip install, npm install, go get)
- Check for telemetry/analytics endpoints (phone-home behavior)
- Check for model download from external sources at startup
- Document each external dependency and whether it can be pre-loaded

### 7.5 Supply Chain Security
- Check for SECURITY.md or security policy
- Check for signed releases (GPG, Sigstore/cosign)
- Check for SBOM generation (SPDX, CycloneDX)
- Check for vulnerability disclosure process

**Sources to check:** NVD, GitHub Security Advisories, Red Hat CVE DB, Dockerfile, source code grep, SECURITY.md, Sigstore/cosign signatures

### 7.6 Code Security Scan (LLM-Derived — SCAN THE SOURCE CODE)
**Do not just check for published CVEs.** Scan the actual source code for security anti-patterns. This is open source — you have full access.

- **Dangerous deserialization:** Search for:
  - `pickle.load`, `pickle.loads`, `cloudpickle`, `dill.load` — arbitrary code execution risk
  - `yaml.load` without `Loader=SafeLoader` or `yaml.safe_load` — code injection via YAML
  - `marshal.loads`, `shelve` — unsafe deserialization
  - `torch.load` without `weights_only=True` — pickle-based model loading
- **Code injection:** Search for:
  - `eval()`, `exec()`, `compile()` — arbitrary code execution
  - `__import__()` with user input — dynamic import injection
  - `subprocess` with `shell=True` — shell injection
  - `os.system()`, `os.popen()` — command injection
- **Hardcoded URLs (air-gap risk):** Grep for `http://` and `https://` in source files:
  - Categorize each URL: model download, API endpoint, package registry, documentation
  - Check if each URL can be overridden via environment variable or config
  - This directly impacts RHOAI air-gap/disconnected deployment capability
- **TLS/crypto issues:**
  - Search for `verify=False` in HTTP requests — disabled TLS verification
  - Search for deprecated crypto algorithms (MD5, SHA1 for security purposes, DES)
  - Check if TLS configuration is hardcoded or configurable
- **Input validation:** Analyze public API entry points:
  - Are function parameters validated (type checking, range checking, sanitization)?
  - Are file paths validated before use (directory traversal risk)?
  - Are user-supplied model names/URLs validated?
- **Dependency risk analysis:** Parse dependency files:
  - Count direct and transitive dependencies
  - Flag dependencies known to have had critical vulnerabilities
  - Identify abandoned dependencies (no release in 2+ years)
  - Assess overall supply chain risk

Fill in the `code_security_scan` sub-section under `security_analysis` with ALL findings. **Be specific** — include exact file paths and line references where patterns are found.

---

## Section 8: Hardware & MLOps

- **GPU Operator Compatibility:** Check if the project works with NVIDIA GPU Operator for device allocation via `nvidia.com/gpu` resource requests
- **Prometheus Metrics:** Check for `/metrics` endpoint, Prometheus client library usage, custom metrics
- **S3 Storage:** Check for S3-compatible storage support (AWS S3, MinIO), model loading from object storage
- Document specific GPU types supported (A100, H100, T4, etc.)
- Check for model registry integration (MLflow, KServe Model Registry)

**Sources to check:** Metrics endpoint code, Prometheus client imports, S3 client configuration, GPU documentation, MLOps integration guides

---

## Section 9: Model Ecosystem

This section maps the project's model compatibility for RHOAI serving runtime integration.

### 9.1 Supported Model Formats
- Identify ALL model formats the project can load and serve (ONNX, SafeTensors, GGUF, PyTorch .pt/.bin, TensorFlow SavedModel, JAX, etc.)
- For each format, determine if support is native (built-in) or requires a plugin/adapter
- Check documentation and source code for format-specific loading code

### 9.2 Model Categories
- Determine which model categories are supported: LLM, Vision, Tabular, TimeSeries, Multimodal, Embedding, Audio, Reinforcement Learning
- For each supported category, note key capabilities (e.g., "LLM: supports causal LM and seq2seq")

### 9.3 Compatible Open-Source Models
- List specific open-source models known to work: Llama 3, Mistral, BERT, GPT-NeoX, Stable Diffusion, Whisper, etc.
- For each model, record the format used and whether compatibility has been verified (in docs, CI tests, or community reports)
- Focus on models relevant to RHOAI customers (enterprise LLMs, embedding models, vision models)

### 9.4 Model Registry Integration
- Check for integration with model registries: HuggingFace Hub, MLflow Model Registry, custom registries
- For each registry, determine integration type: Native (first-class support), Plugin (via extension), Manual (user must configure), Not supported
- Check for `huggingface_hub` imports, MLflow client usage, S3 model store patterns

### 9.5 Model Loading Mechanism
- How does the project load models? Local filesystem, S3/object storage, HTTP download, registry API, Git LFS
- Does the model download at container startup? (impacts cold start time and air-gap readiness)
- Can models be pre-loaded / baked into the container image?
- Check for PVC mount support (Kubernetes PersistentVolumeClaim)
- This directly impacts RHOAI model serving architecture — document thoroughly

### 9.6 Quantization Support
- Does the project support quantized models? Which quantization methods?
- Check for: GPTQ, AWQ, bitsandbytes (int8/int4), GGML/GGUF quantization, native fp16/bf16
- Quantized model support is critical for RHOAI GPU efficiency — smaller models = more models per GPU

### 9.7 RHOAI Serving Compatibility
- What `modelFormat` name should be used in the KServe ServingRuntime CR?
- Is this a custom ServingRuntime or does it extend an existing one (OpenVINO, Caikit, vLLM, TGI)?
- Can it serve multiple models in a single instance (multi-model serving)?
- Note: ModelMesh is REMOVED in RHOAI 3.0 — do not assess ModelMesh compatibility

**Sources to check:** README.md model support sections, documentation pages, source code model loading functions, `requirements.txt`/`pyproject.toml` for ML framework dependencies, example configs, CI test fixtures with model files, HuggingFace integration code

---

## Section 10: Ecosystem Intelligence

Perform a deep ecosystem analysis beyond basic community health metrics. This section helps identify strategic collaboration opportunities, competitive landscape, and contribution entry points.

### 10.1 Fork Analysis
- Scan the project's notable forks on GitHub (sort by most recently updated or most stars)
- For each notable fork (especially those by companies/organizations), document:
  - Fork owner and organizational affiliation
  - Purpose of the fork (custom features, production deployment, research)
  - Activity level and last commit date
  - Any notable divergences from upstream (added features, patches, integrations)
- Focus on forks by major companies, cloud providers, or ML infrastructure teams — these signal industry interest and potential collaboration

### 10.2 Upstream Collaboration Signals
- Search the project's own issue tracker for issues/PRs/discussions related to: Kubernetes, OpenShift, KServe, containers, OCI, serving, deployment
- Search related project repos for compatibility work:
  - KServe repo (github.com/kserve/kserve): issues mentioning this project
  - Kubernetes repo: issues about this project's integration
  - Other RHOAI runtime repos for precedent
- For each signal, categorize the opportunity: Collaborate (joint work), Contribute (we can help), Adopt (existing work we can use), Monitor (watch for progress)

### 10.3 Issue Demand Analysis
- Analyze the project's GitHub issues to understand user demand:
  - Count feature requests vs bugs (use labels if available, otherwise classify by title/content)
  - Identify the most-requested features (by thumbs-up reactions or comment count)
  - Break down bugs by severity (critical/high/medium/low)
  - Assess overall code quality based on bug patterns (frequent crashes, memory issues, API instability, etc.)
- Highlight features and bugs relevant to RHOAI integration (containers, serving, GPU, security)

### 10.4 Low-Hanging Fruits / Good First Issues
- Find issues tagged with: "good first issue", "help wanted", "easy", "beginner", "contributions welcome"
- Filter for issues relevant to Red Hat's interests: Kubernetes support, container packaging, security fixes, serving infrastructure, OpenShift compatibility
- For each, estimate effort (Small/Medium/Large) and explain RHOAI relevance
- These are strategic contribution entry points that build upstream influence

**Sources to check:** GitHub fork list (sorted by stars/activity), GitHub issue search with label filters, KServe issue tracker, project's GitHub Discussions, reaction counts on issues, "good first issue" label

---

## Output Requirements

After completing research, update:
1. `artifacts/Research-Findings-gRPC.yaml` — Fill in EVERY field with real data
2. `artifacts/Research-Findings-gRPC.md` — Will be auto-rendered from the template

For EVERY `*_detail` block, provide:
- `finding`: 2-4 sentence detailed explanation
- `evidence`: List of real, verified URLs
- `guidance`: Specific actionable recommendation for the RHOAI team
- `confidence`: "high" / "medium" / "low"
