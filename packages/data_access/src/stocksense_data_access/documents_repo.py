"""Persistence for the document pipeline: `docs.documents`, `docs.document_chunks` (PHASE-05
§6.2, V11).

Embeddings are passed in as plain `list[float]` and formatted to pgvector's text literal here,
rather than depending on `stocksense_documents` for it - this package stays independent of the
packages that know what an embedding model or a news scout is, the same way `belief_repo.py`
stays independent of `stocksense_belief`.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime

from stocksense_data_access.postgres import PostgresPool


def _pgvector_literal(embedding: list[float]) -> str:
    return "[" + ",".join(repr(v) for v in embedding) + "]"


@dataclass(frozen=True)
class DocumentRow:
    document_id: str
    source: str  # 'news' | 'filings'
    source_name: str
    content_hash: str
    title: str
    raw_text: str
    fetched_at: datetime
    url: str | None = None
    symbols: tuple[str, ...] = ()
    published_at: datetime | None = None


@dataclass(frozen=True)
class ChunkRow:
    chunk_id: str
    document_id: str
    chunk_index: int
    chunk_text: str
    embedding_model: str
    embedding: list[float]


@dataclass(frozen=True)
class SimilarChunk:
    chunk_id: str
    document_id: str
    chunk_text: str
    distance: float  # cosine distance; 0 is identical, 2 is opposite
    title: str
    url: str | None
    symbols: tuple[str, ...] = field(default_factory=tuple)


class DocumentsRepository:
    def __init__(self, pool: PostgresPool) -> None:
        self._pool = pool

    async def insert_document(self, row: DocumentRow) -> bool:
        """True if this is a new document; False when `(source_name, content_hash)` already
        exists - the caller should then skip chunking/embedding it again."""
        query = (
            "INSERT INTO docs.documents (document_id, source, source_name, content_hash, title, "
            "url, symbols, published_at, fetched_at, raw_text) VALUES "
            "($1, $2, $3, $4, $5, $6, $7, $8, $9, $10) "
            "ON CONFLICT (source_name, content_hash) DO NOTHING RETURNING document_id"
        )
        async with self._pool.connection() as conn:
            found = await conn.fetchrow(
                query,
                row.document_id,
                row.source,
                row.source_name,
                row.content_hash,
                row.title,
                row.url,
                list(row.symbols),
                row.published_at,
                row.fetched_at,
                row.raw_text,
            )
        return found is not None

    async def insert_chunks(self, rows: list[ChunkRow]) -> None:
        if not rows:
            return
        query = (
            "INSERT INTO docs.document_chunks (chunk_id, document_id, chunk_index, chunk_text, "
            "embedding_model, embedding) VALUES ($1, $2, $3, $4, $5, $6::vector) "
            "ON CONFLICT (document_id, chunk_index) DO NOTHING"
        )
        async with self._pool.connection() as conn:
            await conn.executemany(
                query,
                [
                    (
                        r.chunk_id,
                        r.document_id,
                        r.chunk_index,
                        r.chunk_text,
                        r.embedding_model,
                        _pgvector_literal(r.embedding),
                    )
                    for r in rows
                ],
            )

    async def similar_chunks(
        self,
        embedding: list[float],
        *,
        embedding_model: str,
        limit: int = 10,
        symbol: str | None = None,
    ) -> list[SimilarChunk]:
        """Nearest chunks by cosine distance, optionally restricted to documents tagged with
        `symbol`. Only compares vectors from the same `embedding_model` - vectors from different
        models are not in the same space and a distance between them would be meaningless."""
        where = "c.embedding_model = $2"
        params: list[object] = [_pgvector_literal(embedding), embedding_model]
        if symbol is not None:
            where += " AND $3 = ANY(d.symbols)"
            params.append(symbol)
        params.append(limit)
        query = (
            "SELECT c.chunk_id, c.document_id, c.chunk_text, c.embedding <=> $1::vector AS "
            "distance, d.title, d.url, d.symbols FROM docs.document_chunks c "
            "JOIN docs.documents d ON d.document_id = c.document_id "
            f"WHERE {where} ORDER BY distance ASC LIMIT ${len(params)}"
        )
        async with self._pool.connection() as conn:
            rows = await conn.fetch(query, *params)
        return [
            SimilarChunk(
                chunk_id=row["chunk_id"],
                document_id=row["document_id"],
                chunk_text=row["chunk_text"],
                distance=float(row["distance"]),
                title=row["title"],
                url=row["url"],
                symbols=tuple(row["symbols"]),
            )
            for row in rows
        ]

    async def document_exists(self, source_name: str, content_hash: str) -> bool:
        async with self._pool.connection() as conn:
            row = await conn.fetchrow(
                "SELECT 1 FROM docs.documents WHERE source_name = $1 AND content_hash = $2",
                source_name,
                content_hash,
            )
        return row is not None
