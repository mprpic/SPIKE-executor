WEIGHTS: dict[str, int] = {
    "rootless_execution": 30,
    "ubi_compatible": 25,
    "gpu_allocation": 25,
    "license": 20,
}


def calculate_final_score(results_dict: dict) -> tuple[int, str]:
    """Score boolean test results and return (score, decision).

    Decision bands:
      - GO:    score >= 85
      - PIVOT: score >= 65
      - NO-GO: score < 65
    """
    score = sum(
        weight
        for key, weight in WEIGHTS.items()
        if results_dict.get(key, False)
    )

    if score >= 85:
        decision = "GO"
    elif score >= 65:
        decision = "PIVOT"
    else:
        decision = "NO-GO"

    return score, decision
