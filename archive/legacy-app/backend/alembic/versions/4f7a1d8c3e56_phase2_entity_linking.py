"""phase 2 entity linking: ticker aliases, news mentions

Revision ID: 4f7a1d8c3e56
Revises: 7b3e5f1a9c26
Create Date: 2026-09-03 16:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '4f7a1d8c3e56'
down_revision: Union[str, Sequence[str], None] = '7b3e5f1a9c26'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column('news_articles', sa.Column('linked_at', sa.DateTime(timezone=True), nullable=True))
    op.create_index(op.f('ix_news_articles_linked_at'), 'news_articles', ['linked_at'], unique=False)

    op.create_table(
        'ticker_aliases',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('stock_id', sa.Integer(), nullable=False),
        sa.Column('alias', sa.String(length=255), nullable=False),
        sa.Column('alias_type', sa.String(length=16), nullable=False),
        sa.Column('is_ambiguous', sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.ForeignKeyConstraint(['stock_id'], ['stocks.id'], ),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('stock_id', 'alias', name='uq_stock_alias'),
    )
    op.create_index(op.f('ix_ticker_aliases_id'), 'ticker_aliases', ['id'], unique=False)
    op.create_index(op.f('ix_ticker_aliases_stock_id'), 'ticker_aliases', ['stock_id'], unique=False)
    op.create_index(op.f('ix_ticker_aliases_alias'), 'ticker_aliases', ['alias'], unique=False)

    op.create_table(
        'news_mentions',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('article_id', sa.Integer(), nullable=False),
        sa.Column('stock_id', sa.Integer(), nullable=False),
        sa.Column('confidence', sa.Float(), nullable=False),
        sa.Column('is_primary', sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column('matched_via', sa.String(length=16), nullable=False),
        sa.Column('matched_text', sa.String(length=255), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('(CURRENT_TIMESTAMP)'), nullable=False),
        sa.ForeignKeyConstraint(['article_id'], ['news_articles.id'], ),
        sa.ForeignKeyConstraint(['stock_id'], ['stocks.id'], ),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('article_id', 'stock_id', name='uq_article_stock_mention'),
    )
    op.create_index(op.f('ix_news_mentions_id'), 'news_mentions', ['id'], unique=False)
    op.create_index(op.f('ix_news_mentions_article_id'), 'news_mentions', ['article_id'], unique=False)
    op.create_index(op.f('ix_news_mentions_stock_id'), 'news_mentions', ['stock_id'], unique=False)


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index(op.f('ix_news_mentions_stock_id'), table_name='news_mentions')
    op.drop_index(op.f('ix_news_mentions_article_id'), table_name='news_mentions')
    op.drop_index(op.f('ix_news_mentions_id'), table_name='news_mentions')
    op.drop_table('news_mentions')

    op.drop_index(op.f('ix_ticker_aliases_alias'), table_name='ticker_aliases')
    op.drop_index(op.f('ix_ticker_aliases_stock_id'), table_name='ticker_aliases')
    op.drop_index(op.f('ix_ticker_aliases_id'), table_name='ticker_aliases')
    op.drop_table('ticker_aliases')

    op.drop_index(op.f('ix_news_articles_linked_at'), table_name='news_articles')
    op.drop_column('news_articles', 'linked_at')
