#!/usr/bin/env bash
set -euo pipefail

if [[ $# -lt 1 ]]; then
    echo "Usage: $0 <project-name>" >&2
    exit 1
fi

PROJECT_NAME="$1"
NAMESPACE="spike-test-${PROJECT_NAME}"
UBI_IMAGE="registry.access.redhat.com/ubi9/ubi-minimal"

cleanup() {
    echo "Tearing down namespace ${NAMESPACE}..."
    oc delete project "${NAMESPACE}" --ignore-not-found --wait=false 2>/dev/null || true
}
trap cleanup EXIT

echo "Creating ephemeral namespace ${NAMESPACE}..."
if oc new-project "${NAMESPACE}" --skip-config-write 2>/dev/null; then
    echo "Namespace ${NAMESPACE} created."
else
    echo "SCC_CHECK [FAIL]"
    echo "UBI_CHECK [FAIL]"
    exit 1
fi

echo "Applying restricted-v2 SCC to default service account..."
if oc adm policy add-scc-to-user restricted-v2 -z default -n "${NAMESPACE}" 2>/dev/null; then
    echo "SCC_CHECK [PASS]"
else
    echo "SCC_CHECK [FAIL]"
    echo "UBI_CHECK [FAIL]"
    exit 1
fi

echo "Deploying UBI minimal image..."
if oc run ubi-test \
    --image="${UBI_IMAGE}" \
    --restart=Never \
    --command -- sleep 10 \
    -n "${NAMESPACE}" 2>/dev/null; then

    echo "Waiting for pod readiness..."
    if oc wait --for=condition=Ready pod/ubi-test \
        -n "${NAMESPACE}" \
        --timeout=120s 2>/dev/null; then
        echo "UBI_CHECK [PASS]"
    else
        echo "UBI_CHECK [FAIL]"
    fi
else
    echo "UBI_CHECK [FAIL]"
fi
