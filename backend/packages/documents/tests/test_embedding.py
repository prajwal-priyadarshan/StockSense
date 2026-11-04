import math

from stocksense_documents import EMBEDDING_DIM, embed, to_pgvector_literal


def test_embed_returns_a_unit_vector_of_the_configured_dimension() -> None:
    vector = embed("Infosys wins a large order from a European client")
    assert len(vector) == EMBEDDING_DIM
    norm = math.sqrt(sum(v * v for v in vector))
    assert math.isclose(norm, 1.0, abs_tol=1e-9)


def test_embed_is_deterministic() -> None:
    assert embed("same text every time") == embed("same text every time")


def test_embed_of_empty_text_is_the_zero_vector() -> None:
    assert embed("") == [0.0] * EMBEDDING_DIM


def test_embed_similar_text_is_closer_than_unrelated_text() -> None:
    def cosine(a: list[float], b: list[float]) -> float:
        return sum(x * y for x, y in zip(a, b, strict=True))

    base = embed("Infosys wins a large multi-year outsourcing contract")
    similar = embed("Infosys wins a large multi-year outsourcing deal")
    unrelated = embed("Monsoon rainfall exceeds seasonal average in Kerala")

    assert cosine(base, similar) > cosine(base, unrelated)


def test_to_pgvector_literal_formats_as_a_bracketed_csv() -> None:
    assert to_pgvector_literal([0.5, -0.25, 1.0]) == "[0.5,-0.25,1.0]"
