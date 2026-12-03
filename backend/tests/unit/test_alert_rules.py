"""The Prometheus alert rules (infra/prometheus/alerts.yml) must be well formed and may only
reference metrics that code actually defines, so a renamed metric cannot silently kill an alert."""

from __future__ import annotations

import re
from pathlib import Path

import yaml
from stocksense_observability.metrics import REGISTRY

REPO_ROOT = Path(__file__).resolve().parents[3]
RULES_FILE = REPO_ROOT / "infra" / "prometheus" / "alerts.yml"
PROMETHEUS_FILE = REPO_ROOT / "infra" / "prometheus" / "prometheus.yml"
SUFFIXES = ("_total", "_bucket", "_count", "_sum", "_created")


def _load_metric_modules() -> None:
    # Importing a module registers its metrics in the shared registry.
    import stocksense_agents.skeptic  # noqa: F401
    import stocksense_data_access.postgres  # noqa: F401
    import stocksense_gateway.routers.calibration  # noqa: F401
    import stocksense_llm_client.gateway  # noqa: F401
    import stocksense_push.relay  # noqa: F401
    import stocksense_trading.risk  # noqa: F401


def _defined_families() -> set[str]:
    _load_metric_modules()
    return {family.name for family in REGISTRY.collect()}


def _strip(name: str) -> str:
    for suffix in SUFFIXES:
        if name.endswith(suffix):
            return name[: -len(suffix)]
    return name


def _rules() -> list[dict[str, object]]:
    doc = yaml.safe_load(RULES_FILE.read_text())
    return [rule for group in doc["groups"] for rule in group["rules"]]


def test_every_rule_has_a_name_expression_and_severity() -> None:
    rules = _rules()
    assert rules
    names = [str(r["alert"]) for r in rules]
    assert len(names) == len(set(names)), "alert names must be unique"
    for rule in rules:
        assert str(rule["expr"]).strip()
        assert rule["labels"]["severity"] in {"warning", "critical"}  # type: ignore[index]


def test_every_metric_in_a_rule_is_defined_by_code() -> None:
    families = _defined_families()
    for rule in _rules():
        used = set(re.findall(r"stocksense_[a-z0-9_]+", str(rule["expr"])))
        assert used, f"{rule['alert']} references no stocksense metric"
        for metric in used:
            assert _strip(metric) in families or metric in families, (
                f"{rule['alert']} uses {metric}, which no code defines"
            )


def test_prometheus_loads_the_rules_file() -> None:
    config = yaml.safe_load(PROMETHEUS_FILE.read_text())
    assert "/etc/prometheus/alerts.yml" in config["rule_files"]
