"""Story clustering (REMAINING-WORK F-16): the same story reported by several outlets is one story.

Two stories count as the same when their embeddings are close and they were published near each
other in time. A cluster's size says how often it was repeated; its number of *independent
sources* says how many separate outlets reported it, which is what corroboration means. The belief
engine uses the cluster as the evidence's `cluster_id` (so a story repeated five times counts as
about one and a half items, not five) and the Skeptic uses the source count to downweight a claim
only one outlet made.

Deterministic: items are processed in `(published_at, doc_id)` order, a cluster id is derived from
its first document, and ties go to the older cluster.
"""

from __future__ import annotations

import hashlib
import math
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta

SIMILARITY_THRESHOLD = 0.55  # cosine similarity of the hashed bag-of-words vectors
WINDOW = timedelta(hours=48)


@dataclass(frozen=True)
class StoryItem:
    doc_id: str
    source: str  # the outlet or feed, e.g. "economictimes" or "bse"
    published_at: datetime
    vector: Sequence[float]
    symbols: frozenset[str] = frozenset()


@dataclass(frozen=True)
class StoryStats:
    cluster_id: str
    size: int
    independent_sources: int


def _cosine(a: Sequence[float], b: Sequence[float]) -> float:
    dot = sum(x * y for x, y in zip(a, b, strict=True))
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(y * y for y in b))
    return dot / (na * nb) if na and nb else 0.0


class _Cluster:
    def __init__(self, first: StoryItem) -> None:
        self.cluster_id = hashlib.sha256(f"story|{first.doc_id}".encode()).hexdigest()[:32]
        self.sum = list(first.vector)
        self.latest = first.published_at
        self.symbols = set(first.symbols)
        self.members = [first]

    def add(self, item: StoryItem) -> None:
        self.sum = [a + b for a, b in zip(self.sum, item.vector, strict=True)]
        self.latest = max(self.latest, item.published_at)
        self.symbols |= item.symbols
        self.members.append(item)


def cluster_stories(
    items: Iterable[StoryItem],
    *,
    threshold: float = SIMILARITY_THRESHOLD,
    window: timedelta = WINDOW,
) -> dict[str, str]:
    """`doc_id -> cluster_id`. A document joins the most similar open cluster inside the time
    window that shares at least one symbol (or has none to compare), else starts its own."""
    clusters: list[_Cluster] = []
    assignment: dict[str, str] = {}
    for item in sorted(items, key=lambda i: (i.published_at, i.doc_id)):
        best: tuple[float, _Cluster] | None = None
        for cluster in clusters:  # oldest first, so a tie keeps the older cluster
            if item.published_at - cluster.latest > window:
                continue
            if item.symbols and cluster.symbols and not (item.symbols & cluster.symbols):
                continue
            similarity = _cosine(item.vector, cluster.sum)
            if similarity >= threshold and (best is None or similarity > best[0]):
                best = (similarity, cluster)
        if best is None:
            cluster = _Cluster(item)
            clusters.append(cluster)
        else:
            cluster = best[1]
            cluster.add(item)
        assignment[item.doc_id] = cluster.cluster_id
    return assignment


def story_stats(items: Iterable[StoryItem], assignment: Mapping[str, str]) -> dict[str, StoryStats]:
    """Size and independent-source count per cluster. Repeats from one outlet are one source."""
    members: dict[str, list[StoryItem]] = {}
    for item in items:
        members.setdefault(assignment[item.doc_id], []).append(item)
    return {
        cluster_id: StoryStats(cluster_id, len(group), len({i.source for i in group}))
        for cluster_id, group in sorted(members.items())
    }
