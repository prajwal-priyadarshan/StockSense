"""phase 1 news ingestion: source registry, dedup, discovery signals

Revision ID: 7b3e5f1a9c26
Revises: 23a82652c26c
Create Date: 2026-09-03 10:00:00.000000

"""
from datetime import timezone
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from dateutil import parser as dateutil_parser


# revision identifiers, used by Alembic.
revision: str = '7b3e5f1a9c26'
down_revision: Union[str, Sequence[str], None] = '23a82652c26c'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    # --- news_articles: Phase 1 columns (ENHANCEMENT_PLAN.md §4.5) ---
    op.add_column('news_articles', sa.Column('content_hash', sa.String(length=64), nullable=True))
    op.create_index(op.f('ix_news_articles_content_hash'), 'news_articles', ['content_hash'], unique=False)

    op.add_column('news_articles', sa.Column('source_key', sa.String(length=64), nullable=True))
    op.create_index(op.f('ix_news_articles_source_key'), 'news_articles', ['source_key'], unique=False)

    op.add_column('news_articles', sa.Column('source_tier', sa.Integer(), nullable=False, server_default='3'))
    op.add_column('news_articles', sa.Column('language', sa.String(length=8), nullable=False, server_default='en'))
    op.add_column('news_articles', sa.Column('processed_at', sa.DateTime(timezone=True), nullable=True))
    op.create_index(op.f('ix_news_articles_processed_at'), 'news_articles', ['processed_at'], unique=False)
    op.add_column('news_articles', sa.Column('corroboration', sa.Integer(), nullable=False, server_default='1'))

    # published_at: String(64) -> DateTime(timezone=True). Add the new
    # column, backfill from the old free-form string with dateutil, then
    # swap - never in-place ALTER a column other code reads while it might
    # hold values a plain type-cast can't parse (§4.5's migration note).
    op.add_column('news_articles', sa.Column('published_at_dt', sa.DateTime(timezone=True), nullable=True))

    connection = op.get_bind()
    rows = connection.execute(
        sa.text('SELECT id, published_at FROM news_articles WHERE published_at IS NOT NULL')
    ).fetchall()
    for row in rows:
        try:
            parsed = dateutil_parser.parse(row.published_at)
        except (ValueError, OverflowError, TypeError):
            continue
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=timezone.utc)
        connection.execute(
            sa.text('UPDATE news_articles SET published_at_dt = :dt WHERE id = :id'),
            {'dt': parsed, 'id': row.id},
        )

    op.drop_column('news_articles', 'published_at')
    op.alter_column('news_articles', 'published_at_dt', new_column_name='published_at')
    op.create_index(op.f('ix_news_articles_published_at'), 'news_articles', ['published_at'], unique=False)

    # --- new tables ---
    op.create_table(
        'news_article_sources',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('article_id', sa.Integer(), nullable=False),
        sa.Column('source_key', sa.String(length=64), nullable=False),
        sa.Column('url', sa.String(length=1024), nullable=False),
        sa.Column('seen_at', sa.DateTime(timezone=True), server_default=sa.text('(CURRENT_TIMESTAMP)'), nullable=False),
        sa.ForeignKeyConstraint(['article_id'], ['news_articles.id'], ),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('article_id', 'source_key', name='uq_article_source'),
    )
    op.create_index(op.f('ix_news_article_sources_id'), 'news_article_sources', ['id'], unique=False)
    op.create_index(op.f('ix_news_article_sources_article_id'), 'news_article_sources', ['article_id'], unique=False)

    op.create_table(
        'source_state',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('source_key', sa.String(length=64), nullable=False),
        sa.Column('etag', sa.String(length=255), nullable=True),
        sa.Column('last_modified', sa.String(length=255), nullable=True),
        sa.Column('last_polled_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('last_success_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('last_error', sa.Text(), nullable=True),
        sa.Column('consecutive_failures', sa.Integer(), nullable=False, server_default='0'),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index(op.f('ix_source_state_id'), 'source_state', ['id'], unique=False)
    op.create_index(op.f('ix_source_state_source_key'), 'source_state', ['source_key'], unique=True)

    op.create_table(
        'discovery_signals',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('symbol', sa.String(length=32), nullable=False),
        sa.Column('source_key', sa.String(length=64), nullable=False),
        sa.Column('signal_type', sa.String(length=32), nullable=False),
        sa.Column('rank', sa.Integer(), nullable=True),
        sa.Column('value', sa.Float(), nullable=True),
        sa.Column('detected_at', sa.DateTime(timezone=True), server_default=sa.text('(CURRENT_TIMESTAMP)'), nullable=False),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index(op.f('ix_discovery_signals_id'), 'discovery_signals', ['id'], unique=False)
    op.create_index(op.f('ix_discovery_signals_symbol'), 'discovery_signals', ['symbol'], unique=False)
    op.create_index(op.f('ix_discovery_signals_source_key'), 'discovery_signals', ['source_key'], unique=False)
    op.create_index(op.f('ix_discovery_signals_detected_at'), 'discovery_signals', ['detected_at'], unique=False)


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index(op.f('ix_discovery_signals_detected_at'), table_name='discovery_signals')
    op.drop_index(op.f('ix_discovery_signals_source_key'), table_name='discovery_signals')
    op.drop_index(op.f('ix_discovery_signals_symbol'), table_name='discovery_signals')
    op.drop_index(op.f('ix_discovery_signals_id'), table_name='discovery_signals')
    op.drop_table('discovery_signals')

    op.drop_index(op.f('ix_source_state_source_key'), table_name='source_state')
    op.drop_index(op.f('ix_source_state_id'), table_name='source_state')
    op.drop_table('source_state')

    op.drop_index(op.f('ix_news_article_sources_article_id'), table_name='news_article_sources')
    op.drop_index(op.f('ix_news_article_sources_id'), table_name='news_article_sources')
    op.drop_table('news_article_sources')

    op.drop_index(op.f('ix_news_articles_published_at'), table_name='news_articles')
    op.add_column('news_articles', sa.Column('published_at_str', sa.String(length=64), nullable=True))
    connection = op.get_bind()
    rows = connection.execute(
        sa.text('SELECT id, published_at FROM news_articles WHERE published_at IS NOT NULL')
    ).fetchall()
    for row in rows:
        # Raw sa.text() execution returns a native datetime on Postgres
        # (psycopg decodes TIMESTAMPTZ itself) but a plain str on SQLite
        # (which has no real datetime type) - handle both.
        value = row.published_at
        as_string = value.isoformat() if hasattr(value, "isoformat") else str(value)
        connection.execute(
            sa.text('UPDATE news_articles SET published_at_str = :s WHERE id = :id'),
            {'s': as_string, 'id': row.id},
        )
    op.drop_column('news_articles', 'published_at')
    op.alter_column('news_articles', 'published_at_str', new_column_name='published_at')

    op.drop_column('news_articles', 'corroboration')
    op.drop_index(op.f('ix_news_articles_processed_at'), table_name='news_articles')
    op.drop_column('news_articles', 'processed_at')
    op.drop_column('news_articles', 'language')
    op.drop_column('news_articles', 'source_tier')
    op.drop_index(op.f('ix_news_articles_source_key'), table_name='news_articles')
    op.drop_column('news_articles', 'source_key')
    op.drop_index(op.f('ix_news_articles_content_hash'), table_name='news_articles')
    op.drop_column('news_articles', 'content_hash')
    # ### end Alembic commands ###
