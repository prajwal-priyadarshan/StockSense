from datetime import UTC, datetime, timedelta

from stocksense_documents.clustering import StoryItem, cluster_stories, story_stats
from stocksense_documents.embedding import embed

T0 = datetime(2026, 11, 17, 6, 0, tzinfo=UTC)


def item(
    doc: str, text: str, source: str, hours: float = 0, symbols: tuple[str, ...] = ("INFY",)
) -> StoryItem:
    return StoryItem(doc, source, T0 + timedelta(hours=hours), embed(text), frozenset(symbols))


ORDER = "Infosys wins a USD 1.2 billion digital transformation contract from a large European bank"
ORDER2 = "Infosys wins USD 1.2 billion contract from a European bank for digital transformation"
RESULT = "Infosys reports quarterly profit up nine percent with operating margin of 21 percent"


def test_the_same_story_from_two_outlets_is_one_cluster_with_two_sources() -> None:
    items = [
        item("a", ORDER, "et"),
        item("b", ORDER2, "bse", hours=1),
        item("c", RESULT, "et", hours=2),
    ]
    assignment = cluster_stories(items)
    assert assignment["a"] == assignment["b"] != assignment["c"]
    stats = story_stats(items, assignment)
    assert stats[assignment["a"]].independent_sources == 2 and stats[assignment["c"]].size == 1


def test_a_repeat_from_one_outlet_is_one_source() -> None:
    items = [item("a", ORDER, "et"), item("b", ORDER2, "et", hours=1)]
    assignment = cluster_stories(items)
    assert story_stats(items, assignment)[assignment["a"]].independent_sources == 1


def test_the_time_window_and_symbols_separate_similar_stories() -> None:
    far = [item("a", ORDER, "et"), item("b", ORDER2, "bse", hours=72)]
    assert len(set(cluster_stories(far).values())) == 2  # three days apart: a new story
    other = [
        item("a", ORDER, "et", symbols=("INFY",)),
        item("b", ORDER2, "bse", hours=1, symbols=("TCS",)),
    ]
    assert len(set(cluster_stories(other).values())) == 2  # about a different company


def test_clustering_is_deterministic_whatever_the_input_order() -> None:
    items = [
        item("a", ORDER, "et"),
        item("b", ORDER2, "bse", hours=1),
        item("c", RESULT, "et", hours=2),
    ]
    assert cluster_stories(items) == cluster_stories(list(reversed(items)))
