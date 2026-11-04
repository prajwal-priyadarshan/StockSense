"""Gaussian HMM regime model (PHASE-03 §6.4).

Fitting uses hmmlearn on a feature matrix such as (log return, realised volatility). States are
then relabelled by their mean volatility, so "calm" is always the lowest-volatility state. The
label mapping is stored with the fitted model, so it stays stable across refits.

`filter_regime_probs` is the online forward filter. It uses only observations up to each bar, as
the stream engine needs. It is not hmmlearn's smoothed posterior, which conditions on future data.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any

import numpy as np
from hmmlearn.hmm import GaussianHMM
from scipy.special import logsumexp
from scipy.stats import multivariate_normal

VOL_COLUMN = 1
LABELS_BY_STATE_COUNT: dict[int, tuple[str, ...]] = {
    2: ("calm", "stressed"),
    3: ("calm", "trending", "stressed"),
    4: ("calm", "trending", "choppy", "stressed"),
}


@dataclass(frozen=True)
class RegimeModel:
    """A fitted HMM with states ordered by mean volatility, `labels[i]` naming state `i`."""

    labels: tuple[str, ...]
    startprob: np.ndarray[Any, np.dtype[np.float64]]
    transmat: np.ndarray[Any, np.dtype[np.float64]]
    means: np.ndarray[Any, np.dtype[np.float64]]
    covars: np.ndarray[Any, np.dtype[np.float64]]


def fit_regime_model(
    features: Sequence[Sequence[float]], n_states: int, seed: int = 0
) -> RegimeModel:
    """Fit a full-covariance Gaussian HMM and relabel states by ascending mean volatility."""
    if n_states not in LABELS_BY_STATE_COUNT:
        raise ValueError(f"n_states must be one of {sorted(LABELS_BY_STATE_COUNT)}")
    x = np.asarray(features, dtype=np.float64)
    if x.ndim != 2 or x.shape[1] <= VOL_COLUMN:
        raise ValueError("features must be a 2-D array with a volatility column")
    if len(x) < 10 * n_states:
        raise ValueError("too few observations to fit the HMM")

    hmm = GaussianHMM(
        n_components=n_states, covariance_type="full", n_iter=200, random_state=seed
    ).fit(x)

    order = np.argsort(hmm.means_[:, VOL_COLUMN])
    return RegimeModel(
        labels=LABELS_BY_STATE_COUNT[n_states],
        startprob=np.asarray(hmm.startprob_, dtype=np.float64)[order],
        transmat=np.asarray(hmm.transmat_, dtype=np.float64)[np.ix_(order, order)],
        means=np.asarray(hmm.means_, dtype=np.float64)[order],
        covars=np.asarray(hmm.covars_, dtype=np.float64)[order],
    )


def filter_regime_probs(
    model: RegimeModel, features: Sequence[Sequence[float]]
) -> np.ndarray[Any, np.dtype[np.float64]]:
    """Forward-filtered state probabilities, one row per bar, columns in `model.labels` order.

    Row t is P(state_t | observations 0..t), computed in log space for numerical stability.
    """
    x = np.asarray(features, dtype=np.float64)
    log_emit = np.stack(
        [
            multivariate_normal.logpdf(
                x, mean=model.means[k], cov=model.covars[k], allow_singular=True
            )
            for k in range(len(model.labels))
        ],
        axis=1,
    )
    log_trans = np.log(np.clip(model.transmat, 1e-300, None))

    out = np.empty_like(log_emit)
    log_alpha = np.log(np.clip(model.startprob, 1e-300, None)) + log_emit[0]
    out[0] = _normalise(log_alpha)
    for t in range(1, len(x)):
        log_alpha = logsumexp(log_alpha[:, None] + log_trans, axis=0) + log_emit[t]
        out[t] = _normalise(log_alpha)
    return out


def _normalise(
    log_alpha: np.ndarray[Any, np.dtype[np.float64]],
) -> np.ndarray[Any, np.dtype[np.float64]]:
    probs = np.exp(log_alpha - logsumexp(log_alpha))
    return np.asarray(probs, dtype=np.float64)
