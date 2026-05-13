# Research Validation Report: gRPC
**Date:** 2026-05-13

---

## 1. URL Reachability

**WARN:** 4 of 63 URLs unreachable:
- https://slack.cncf.io (#grpc channel, ~600 members) — HTTPSConnectionPool(host='slack.cncf.io%20(', port=443): Max retries exceeded wi
- https://nvd.nist.gov/vuln/search/results?query=grpc — HTTP 403
- https://twitter.com/grpcio — HTTP 403
- https://gophers.slack.com (#grpc channel, ~3,800 members) — HTTPSConnectionPool(host='gophers.slack.com%20(', port=443): Max retries exceede

## 2. Evidence-Backed Claims

**PASS:** All high-confidence claims have evidence URLs.

## 3. TBD Audit

**PASS:** 0 of 532 string fields (0.0%) still 'TBD'.

## 4. GitHub Metrics Cross-Reference

**WARN:** 1 metric discrepancies (>20% deviation):
- open_issues: research=710, GitHub=1319

## 5. Format Validation

**PASS:** SPDX identifier 'Apache-2.0' is valid.

## 6. Derived Coverage Consistency

**WARN:** derived_coverage reports 500 test files but test_coverage_percentage is 0/TBD.

## 7. Security Scan vs Assessment

**PASS:** No contradictions between security scan and assessment.

## 8. Air-Gap Validation

**PASS:** No air-gap contradictions.

## 9. FIPS Crypto Cross-Check

**PASS:** No FIPS crypto contradictions.

## 10. LLM-Derived Section Completeness

**PASS:** All LLM-derived sections have data.

## 11. KB Requirements Pre-Check

**PASS:** No obvious scoring risks from research data.

---

## Summary

**Total issues found:** 6
**Verdict:** REVIEW NEEDED — see issues above
