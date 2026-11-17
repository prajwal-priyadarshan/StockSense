import random

import numpy as np
import pytest
from stocksense_quant.regime import filter_regime_probs, fit_regime_model


def _two_regime_series(n: int, seed: int) -> tuple[list[list[float]], list[int]]:
    """Sticky two-state series: state 0 is calm (vol 0.005), state 1 is stressed (vol 0.03)."""
    rng = random.Random(seed)
    state = 0
    states: list[int] = []
    features: list[list[float]] = []
    returns: list[float] = []
    for _ in range(n):
        if rng.random() < 0.02:
            state = 1 - state
        sigma = 0.005 if state == 0 else 0.03
        returns.append(rng.gauss(0.0, sigma))
        # Rolling realised vol over the last 10 bars is not an exact function of the return,
        # so the feature covariance stays well conditioned (|r| made it singular).
        window = returns[-10:]
        vol = (sum(x * x for x in window) / len(window)) ** 0.5
        features.append([returns[-1], vol])
        states.append(state)
    return features, states


def test_states_are_labelled_by_ascending_volatility() -> None:
    features, _ = _two_regime_series(800, seed=4)
    model = fit_regime_model(features, n_states=2, seed=0)
    assert model.labels == ("calm", "stressed")
    assert model.means[0, 1] < model.means[1, 1]


def test_filtered_probs_are_distributions() -> None:
    features, _ = _two_regime_series(400, seed=5)
    model = fit_regime_model(features, n_states=2, seed=0)
    probs = filter_regime_probs(model, features)
    assert probs.shape == (400, 2)
    assert np.allclose(probs.sum(axis=1), 1.0)
    assert np.all(probs >= 0.0)


def test_last_filtered_row_matches_hmm_posterior_on_same_prefix() -> None:
    # With no future data, the smoothed posterior at the last bar equals the filtered one.
    from hmmlearn.hmm import GaussianHMM

    features, _ = _two_regime_series(300, seed=6)
    model = fit_regime_model(features, n_states=2, seed=0)
    x = np.asarray(features)

    hmm = GaussianHMM(n_components=2, covariance_type="full", n_iter=1, random_state=0)
    hmm.startprob_ = model.startprob
    hmm.transmat_ = model.transmat
    hmm.means_ = model.means
    hmm.covars_ = model.covars
    expected = hmm.predict_proba(x)[-1]

    filtered = filter_regime_probs(model, features)[-1]
    assert filtered == pytest.approx(expected, abs=1e-6)


def test_filter_tracks_the_true_regime_after_burn_in() -> None:
    features, states = _two_regime_series(1500, seed=7)
    model = fit_regime_model(features, n_states=2, seed=0)
    probs = filter_regime_probs(model, features)
    predicted = probs.argmax(axis=1)
    accuracy = float(np.mean(predicted[50:] == np.asarray(states)[50:]))
    assert accuracy > 0.85


def test_filter_uses_only_past_observations() -> None:
    """Changing observations after t must not change the filtered probability at t."""
    features, _ = _two_regime_series(300, seed=8)
    model = fit_regime_model(features, n_states=2, seed=0)
    base = filter_regime_probs(model, features)
    mutated = features[:150] + [[0.5, 0.5]] * 150
    changed = filter_regime_probs(model, mutated)
    assert np.allclose(base[:150], changed[:150])


def test_fit_rejects_unsupported_state_count() -> None:
    features, _ = _two_regime_series(100, seed=9)
    with pytest.raises(ValueError):
        fit_regime_model(features, n_states=5)
