# Reddit Integration for StockSense AI

## Why this approach

This backend now uses Reddit's public search endpoint directly for sentiment sampling, so you do not need a separate Reddit bridge or Reddit OAuth credentials just to score posts.

## Architecture

### Split responsibilities

- Python backend: stock scoring, pipeline orchestration, storage, API delivery.
- Reddit public endpoints: subreddit search sampling for sentiment extraction.
- Shared contract: HTTP requests from the backend to Reddit.

### Recommended folder layout

```text
backend/
  reddit/
    __init__.py
    reddit_client.py
    reddit_integration.md
  data/
    sentiment_fetcher.py
  signals/
    aggregator.py
  pipeline/
    runner.py
  api/
    v1/
      endpoints/
        reddit.py
```

## Backend contract

The backend should use these env vars:

```env
REDDIT_DEFAULT_SUBREDDITS="stocks,investing,wallstreetbets"
REDDIT_USER_AGENT="StockSenseAI/1.0"
```

The user agent should identify your app clearly when calling Reddit.

## Core API flow

### Read flow

```mermaid
flowchart LR
  A[Pipeline runner] --> B[Signal aggregator]
  B --> C[Python Reddit adapter]
  C --> D[Reddit public search]
  D --> E[Reddit platform]
  E --> D
  D --> C
  C --> B
  B --> F[Signal context]
  F --> G[AI scorer]
```

### Write flow

```mermaid
flowchart LR
  A[AI scoring output] --> B[Decision gate]
  B --> C[Python Reddit adapter]
  C --> D[Reddit API client]
  D --> E[optional posting flow]
  E --> F[Reddit]
```

## Implementation steps

### 1. Use Thing IDs correctly

- `t1_` = comments
- `t2_` = users
- `t3_` = posts
- `t4_` = messages
- `t5_` = subreddits

### 2. Build reusable service modules

- `data/sentiment_fetcher.py` for Reddit sentiment extraction
- `signals/aggregator.py` for combining Reddit + price + fundamentals
- `ai/` or `agent/` for using Reddit trends in prompts
- `utils/mention_parser.py` for stock symbol extraction from titles and comments

### 3. Wire the Python backend

Use the existing sentiment layer to:

- fetch posts by query and subreddit list
- compute sentiment over titles and comments
- compute trend intensity by mention frequency and score velocity
- store snapshots in the database

### 5. Add controlled posting automation

Only enable post/comment creation if you explicitly want automation and have moderation rules. This should be gated by configuration and rate-limited.

## Production considerations

- Keep Reddit posting behind explicit feature flags.
- Log every Reddit action with timestamp, subreddit, and target Thing ID.
- Add deduplication for repeated search results.
- Rate-limit comment and post creation.
- Store only the minimum Reddit content required for scoring.
- Treat Reddit text as untrusted input and sanitize before passing into prompts.
- Use retry + backoff logic around Reddit requests.

## Good defaults for StockSense AI

- Search subreddits: `stocks`, `investing`, `wallstreetbets`
- Query pattern: stock symbol + company name + ticker aliases
- Sentiment model: VADER compound score for quick signal, LLM summary for context
- Trend score: mention count weighted by recency and upvotes
- Automation: disabled by default until moderation rules are in place
