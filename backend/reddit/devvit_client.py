from __future__ import annotations

from typing import Any

import requests


class RedditSearchClient:
    def __init__(self, base_url: str, user_agent: str = "StockSenseAI/1.0") -> None:
        self.base_url = base_url.rstrip("/")
        self.user_agent = user_agent

    def _headers(self) -> dict[str, str]:
        return {"Content-Type": "application/json", "User-Agent": self.user_agent}

    def search(self, query: str, subreddits: list[str], limit: int = 25) -> dict[str, Any]:
        response = requests.post(
            f"{self.base_url}/reddit/search",
            json={"query": query, "subreddits": subreddits, "limit": limit, "userAgent": self.user_agent},
            headers=self._headers(),
            timeout=20,
        )
        response.raise_for_status()
        return response.json()
