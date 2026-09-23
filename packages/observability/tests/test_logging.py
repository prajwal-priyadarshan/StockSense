import json
import logging

from stocksense_observability.logging import _JsonFormatter, bind_context


def _make_record(msg: str = "hello") -> logging.LogRecord:
    return logging.LogRecord(
        name="test.logger",
        level=logging.INFO,
        pathname=__file__,
        lineno=1,
        msg=msg,
        args=(),
        exc_info=None,
    )


def test_json_formatter_emits_service_and_env() -> None:
    formatter = _JsonFormatter(service="sample", env="local")
    doc = json.loads(formatter.format(_make_record()))
    assert doc["service"] == "sample"
    assert doc["env"] == "local"
    assert doc["message"] == "hello"
    assert doc["level"] == "INFO"


def test_bind_context_injects_and_restores_fields() -> None:
    formatter = _JsonFormatter(service="sample", env="local")

    with bind_context(correlation_id="c-1", symbol="INFY", snapshot_id="s-1", trace_id="t-1"):
        doc = json.loads(formatter.format(_make_record()))
        assert doc["correlation_id"] == "c-1"
        assert doc["symbol"] == "INFY"
        assert doc["snapshot_id"] == "s-1"
        assert doc["trace_id"] == "t-1"

    doc_after = json.loads(formatter.format(_make_record()))
    assert "correlation_id" not in doc_after


def test_bind_context_nests_correctly() -> None:
    formatter = _JsonFormatter(service="sample", env="local")
    with bind_context(correlation_id="outer"):
        with bind_context(correlation_id="inner"):
            doc = json.loads(formatter.format(_make_record()))
            assert doc["correlation_id"] == "inner"
        doc = json.loads(formatter.format(_make_record()))
        assert doc["correlation_id"] == "outer"
