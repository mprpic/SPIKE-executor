from spike_executor.scorer import calculate_final_score


class TestCalculateFinalScore:
    def test_all_pass_returns_go(self):
        results = {
            "rootless_execution": True,
            "ubi_compatible": True,
            "gpu_allocation": True,
            "license": True,
        }
        score, decision = calculate_final_score(results)
        assert score == 100
        assert decision == "GO"

    def test_all_fail_returns_nogo(self):
        results = {
            "rootless_execution": False,
            "ubi_compatible": False,
            "gpu_allocation": False,
            "license": False,
        }
        score, decision = calculate_final_score(results)
        assert score == 0
        assert decision == "NO-GO"

    def test_pivot_boundary_low(self):
        # ubi_compatible(25) + gpu_allocation(25) + license(20) = 70
        results = {
            "rootless_execution": False,
            "ubi_compatible": True,
            "gpu_allocation": True,
            "license": True,
        }
        score, decision = calculate_final_score(results)
        assert score == 70
        assert decision == "PIVOT"

    def test_go_boundary(self):
        # rootless(30) + ubi(25) + gpu(25) + license(20) = 100
        # rootless(30) + ubi(25) + gpu(25) = 80 -> not enough
        # rootless(30) + ubi(25) + license(20) = 75 -> PIVOT
        # rootless(30) + gpu(25) + license(20) = 75 -> PIVOT
        # all true = 100 -> GO
        results = {
            "rootless_execution": True,
            "ubi_compatible": True,
            "gpu_allocation": True,
            "license": True,
        }
        score, decision = calculate_final_score(results)
        assert score >= 85
        assert decision == "GO"

    def test_nogo_boundary(self):
        # rootless(30) + license(20) = 50 -> NO-GO
        results = {
            "rootless_execution": True,
            "ubi_compatible": False,
            "gpu_allocation": False,
            "license": True,
        }
        score, decision = calculate_final_score(results)
        assert score == 50
        assert decision == "NO-GO"

    def test_missing_keys_default_false(self):
        results = {"rootless_execution": True}
        score, decision = calculate_final_score(results)
        assert score == 30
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

    def test_pivot_range_upper(self):
        # rootless(30) + ubi(25) + gpu(25) = 80 -> PIVOT
        results = {
            "rootless_execution": True,
            "ubi_compatible": True,
            "gpu_allocation": True,
            "license": False,
        }
        score, decision = calculate_final_score(results)
        assert score == 80
        assert decision == "PIVOT"
