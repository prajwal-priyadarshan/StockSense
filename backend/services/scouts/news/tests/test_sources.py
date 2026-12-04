from datetime import UTC, datetime, timedelta

import pytest
from stocksense_news_scout.rss import parse_rss
from stocksense_news_scout.sources import FeedSource, parse_feeds, retry_after

NOW = datetime(2026, 12, 4, 10, 0, tzinfo=UTC)


def test_feeds_are_read_from_one_setting() -> None:
    feeds = parse_feeds(
        "exchange|filings|https://example.com/announcements.xml; "
        "paper|news|https://example.com/markets.xml"
    )
    assert feeds == [
        FeedSource("exchange", "filings", "https://example.com/announcements.xml"),
        FeedSource("paper", "news", "https://example.com/markets.xml"),
    ]


@pytest.mark.parametrize("setting", [None, "", "  "])
def test_no_feeds_are_configured_by_default(setting: str | None) -> None:
    assert parse_feeds(setting) == []


@pytest.mark.parametrize(
    "setting",
    [
        "exchange|https://example.com/a.xml",
        "exchange|gossip|https://example.com/a.xml",
        "exchange|filings|http://example.com/a.xml",
        "a|news|https://example.com/1;a|news|https://example.com/2",
    ],
)
def test_a_feed_that_cannot_be_trusted_as_written_is_refused(setting: str) -> None:
    with pytest.raises(ValueError):
        parse_feeds(setting)


def test_a_failing_feed_is_left_alone_for_longer_each_time_up_to_a_limit() -> None:
    waits = [retry_after(failures, NOW) - NOW for failures in (1, 2, 3, 20)]
    assert waits == [
        timedelta(minutes=5),
        timedelta(minutes=10),
        timedelta(minutes=20),
        timedelta(hours=6),
    ]


def test_an_exchange_feed_dated_in_ist_with_a_byte_order_mark_is_read() -> None:
    xml = (
        "﻿<?xml version='1.0' encoding='utf-8'?><rss version='2.0'><channel><item>"
        "<title>Infosys Limited</title><link>https://example.com/a.pdf</link>"
        "<description>Infosys Limited has informed the Exchange.</description>"
        "<pubDate>04-Dec-2026 14:35:21</pubDate></item></channel></rss>"
    )
    (item,) = parse_rss(xml)
    assert item.published_at == datetime(2026, 12, 4, 9, 5, 21, tzinfo=UTC)
