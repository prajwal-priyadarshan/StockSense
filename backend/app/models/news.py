from __future__ import annotations

from pydantic import BaseModel, Field


class NewsArticleSchema(BaseModel):
    source: str = Field(..., description="Human-readable source name")
    url: str = Field(..., description="Canonical article URL")
    title: str = Field(...)
    published_at: str | None = Field(default=None)
    summary: str | None = Field(default=None)
    content: str | None = Field(default=None)
    stock_symbols: list[str] = Field(default_factory=list)
    sentiment: float | None = Field(default=None, ge=-1.0, le=1.0)
    collected_from: str = Field(default="rss")

    class Config:
        json_schema_extra = {
            "example": {
                "source": "Moneycontrol",
                "url": "https://example.com/article",
                "title": "Markets rise on strong banking stocks",
                "published_at": "2026-05-07T08:30:00Z",
                "summary": "Indian markets opened higher...",
                "content": "Full article text...",
                "stock_symbols": ["RELIANCE.NS", "HDFCBANK.NS"],
                "sentiment": 0.62,
                "collected_from": "rss",
            }
        }
