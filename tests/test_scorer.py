from spike_executor.scorer import (
    calculate_final_score,
    calculate_domain_scores,
    DOMAIN_WEIGHTS,
    _check_security_gate,
)


ALL_CHECKS_PASS = {
    "ubi_base_image": 3, "ubi_package_deps": 3, "ubi_multi_arch": 3, "ubi_dockerfile": 3,
    "operator_dsc_cr": 3, "operator_rbac": 3, "operator_olm": 3,
    "sec_rootless": 3, "sec_cve_scan": 3, "sec_fips_crypto": 3, "sec_airgap": 3,
    "hw_gpu_alloc": 3, "hw_prometheus": 3, "hw_s3_storage": 3,
}

ALL_CHECKS_FAIL = {k: 0 for k in ALL_CHECKS_PASS}

ALL_CHECKS_PASS_BOOL = {k: True for k in ALL_CHECKS_PASS}
ALL_CHECKS_FAIL_BOOL = {k: False for k in ALL_CHECKS_PASS}


class TestCalculateDomainScores:
    def test_all_pass_full_weights(self):
        scores = calculate_domain_scores(ALL_CHECKS_PASS)
        assert scores["ubi"]["weighted_score"] == 25.0
        assert scores["operator"]["weighted_score"] == 20.0
        assert scores["security"]["weighted_score"] == 30.0
        assert scores["hardware"]["weighted_score"] == 25.0

    def test_all_fail_zero_scores(self):
        scores = calculate_domain_scores(ALL_CHECKS_FAIL)
        for domain in scores.values():
            assert domain["weighted_score"] == 0.0

    def test_partial_ubi(self):
        results = {**ALL_CHECKS_FAIL, "ubi_base_image": 3, "ubi_package_deps": 3}
        scores = calculate_domain_scores(results)
        assert scores["ubi"]["raw_score"] == 6
        assert scores["ubi"]["max_score"] == 12
        assert scores["ubi"]["weighted_score"] == 12.5

    def test_partial_security(self):
        results = {**ALL_CHECKS_FAIL, "sec_rootless": 3, "sec_cve_scan": 3}
        scores = calculate_domain_scores(results)
        assert scores["security"]["raw_score"] == 6
        assert scores["security"]["max_score"] == 12
        assert scores["security"]["weighted_score"] == 15.0

    def test_missing_keys_default_zero(self):
        scores = calculate_domain_scores({"ubi_base_image": 3})
        assert scores["ubi"]["raw_score"] == 3
        assert scores["operator"]["raw_score"] == 0

    def test_empty_dict(self):
        scores = calculate_domain_scores({})
        for domain in scores.values():
            assert domain["raw_score"] == 0
            assert domain["weighted_score"] == 0.0

    def test_returns_all_domains(self):
        scores = calculate_domain_scores({})
        assert set(scores.keys()) == {"ubi", "operator", "security", "hardware"}

    def test_rubric_levels_in_checks(self):
        scores = calculate_domain_scores({"ubi_base_image": 2, "sec_rootless": 1})
        ubi_checks = {c["name"]: c for c in scores["ubi"]["checks"]}
        assert ubi_checks["ubi_base_image"]["score"] == 2
        assert ubi_checks["ubi_base_image"]["level"] == "Partial"
        sec_checks = {c["name"]: c for c in scores["security"]["checks"]}
        assert sec_checks["sec_rootless"]["score"] == 1
        assert sec_checks["sec_rootless"]["level"] == "Minimal"

    def test_boolean_backward_compat(self):
        scores = calculate_domain_scores(ALL_CHECKS_PASS_BOOL)
        assert scores["ubi"]["weighted_score"] == 25.0
        assert scores["security"]["weighted_score"] == 30.0

    def test_domain_level_full_pass(self):
        scores = calculate_domain_scores(ALL_CHECKS_PASS)
        assert scores["ubi"]["level"] == "Full Pass"

    def test_domain_level_fail(self):
        scores = calculate_domain_scores(ALL_CHECKS_FAIL)
        assert scores["ubi"]["level"] == "Fail"

    def test_checks_contain_descriptions(self):
        scores = calculate_domain_scores(ALL_CHECKS_PASS)
        for check in scores["ubi"]["checks"]:
            assert "description" in check
            assert len(check["description"]) > 0


class TestCheckSecurityGate:
    def test_no_gate_when_all_pass(self):
        scores = calculate_domain_scores(ALL_CHECKS_PASS)
        assert _check_security_gate(scores) is False

    def test_gate_triggers_on_zero(self):
        results = {**ALL_CHECKS_PASS, "sec_rootless": 0}
        scores = calculate_domain_scores(results)
        assert _check_security_gate(scores) is True

    def test_no_gate_on_partial(self):
        results = {**ALL_CHECKS_PASS, "sec_rootless": 1}
        scores = calculate_domain_scores(results)
        assert _check_security_gate(scores) is False

    def test_gate_on_any_security_zero(self):
        for check in ["sec_rootless", "sec_cve_scan", "sec_fips_crypto", "sec_airgap"]:
            results = {**ALL_CHECKS_PASS, check: 0}
            scores = calculate_domain_scores(results)
            assert _check_security_gate(scores) is True, f"Gate should trigger for {check}=0"


class TestCalculateFinalScore:
    def test_all_pass_returns_go(self):
        score, decision = calculate_final_score(ALL_CHECKS_PASS)
        assert score == 100
        assert decision == "GO"

    def test_all_fail_returns_nogo(self):
        score, decision = calculate_final_score(ALL_CHECKS_FAIL)
        assert score == 0
        assert decision == "NO-GO"

    def test_go_boundary(self):
        score, _ = calculate_final_score(ALL_CHECKS_PASS)
        assert score >= 80

    def test_pivot_range(self):
        results = {**ALL_CHECKS_PASS}
        results["sec_rootless"] = 0
        results["sec_cve_scan"] = 0
        results["sec_fips_crypto"] = 0
        results["sec_airgap"] = 0
        score, decision = calculate_final_score(results)
        assert 55 <= score < 80
        assert decision == "PIVOT"

    def test_security_gate_blocks_go(self):
        results = {**ALL_CHECKS_PASS, "sec_rootless": 0}
        score, decision = calculate_final_score(results)
        assert decision != "GO"

    def test_nogo_below_55(self):
        results = {"ubi_base_image": 3, "ubi_package_deps": 3}
        score, decision = calculate_final_score(results)
        assert score < 55
        assert decision == "NO-GO"

    def test_empty_dict(self):
        score, decision = calculate_final_score({})
        assert score == 0
        assert decision == "NO-GO"

    def test_returns_tuple(self):
        result = calculate_final_score({})
        assert isinstance(result, tuple)
        assert len(result) == 2
        assert isinstance(result[0], int)
        assert isinstance(result[1], str)

    def test_weights_sum_to_100(self):
        total = sum(d["weight"] for d in DOMAIN_WEIGHTS.values())
        assert total == 100

    def test_boolean_backward_compat(self):
        score, decision = calculate_final_score(ALL_CHECKS_PASS_BOOL)
        assert score == 100
        assert decision == "GO"
