from xml.etree.ElementTree import ParseError

import pytest
from stocksense_news_scout.rss import parse_rss

# A synthetic RSS 2.0 document in the generic shape, not copied from any real feed's content.
SAMPLE_RSS = """<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0">
<channel>
  <title>Example feed</title>
  <item>
    <title>Example Corp wins a large export order</title>
    <link>https://example.com/articles/1</link>
    <description>Example Corp Ltd announced it won a multi-year export order.</description>
    <pubDate>Mon, 12 Oct 2026 07:52:00 GMT</pubDate>
    <source url="https://example-news.com">Example News</source>
  </item>
  <item>
    <title>Second headline with no source tag</title>
    <link>https://example.com/articles/2</link>
    <description>Some other description.</description>
    <pubDate>Tue, 13 Oct 2026 08:00:00 GMT</pubDate>
  </item>
</channel>
</rss>
"""


def test_parse_rss_extracts_every_item() -> None:
    items = parse_rss(SAMPLE_RSS)
    assert len(items) == 2
    first = items[0]
    assert first.title == "Example Corp wins a large export order"
    assert first.link == "https://example.com/articles/1"
    assert first.source_name == "Example News"
    assert first.published_at is not None
    assert first.published_at.year == 2026 and first.published_at.month == 10


def test_parse_rss_handles_a_missing_source_element() -> None:
    items = parse_rss(SAMPLE_RSS)
    assert items[1].source_name is None


def test_parse_rss_returns_empty_list_for_a_feed_with_no_items() -> None:
    empty = "<rss version=\"2.0\"><channel><title>Empty</title></channel></rss>"
    assert parse_rss(empty) == []


def test_parse_rss_raises_on_malformed_xml() -> None:
    with pytest.raises(ParseError):
        parse_rss("<rss><channel><item><title>unterminated")
