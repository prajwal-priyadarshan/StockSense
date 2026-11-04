import math
import random

import pytest
from stocksense_quant import (
    conformal_interval,
    conformity_scores,
    split_conformal_adjustment,
)


def test_conformity_scores_sign_convention() -> None:
    assert conformity_scores([5.0], [3.0], [4.0]) == [1.0]  # above the upper bound
    assert conformity_scores([3.5], [3.0], [4.0]) == [-0.5]  # inside: negative
    assert conformity_scores([2.0], [3.0], [4.0]) == [1.0]  # below the lower bound


def test_split_adjustment_uses_finite_sample_rank() -> None:
    # n = 9, alpha = 0.2: rank = ceil(10 * 0.8) = 8, so the 8th smallest score is returned.
    assert split_conformal_adjustment([float(i) for i in range(1, 10)], alpha=0.2) == 8.0


def test_split_adjustment_is_infinite_when_too_few_scores() -> None:
    # n = 3, alpha = 0.1: rank = ceil(4 * 0.9) = 4 > 3 cannot be certified.
    assert split_conformal_adjustment([0.1, 0.2, 0.3], alpha=0.1) == math.inf


def test_conformal_interval_widens_and_validates() -> None:
    assert conformal_interval(-1.0, 1.0, 0.5) == (-1.5, 1.5)
    with pytest.raises(ValueError):
        conformal_interval(1.0, -1.0, 0.0)


def test_cqr_restores_marginal_coverage_on_exchangeable_data() -> None:
    # Deliberately too-narrow intervals [-0.5, 0.5] for N(0, 1) outcomes. After calibration on
    # held-out data, coverage on fresh data should be at least 1 - alpha = 0.9 (small tolerance
    # for sampling noise on 4000 test points).
    rng = random.Random(7)
    calib = [rng.gauss(0.0, 1.0) for _ in range(500)]
    test = [rng.gauss(0.0, 1.0) for _ in range(4000)]

    scores = conformity_scores(calib, [-0.5] * len(calib), [0.5] * len(calib))
    qhat = split_conformal_adjustment(scores, alpha=0.1)
    hits = 0
    for y in test:
        lo, hi = conformal_interval(-0.5, 0.5, qhat)
        hits += lo <= y <= hi
    assert hits / len(test) >= 0.87
