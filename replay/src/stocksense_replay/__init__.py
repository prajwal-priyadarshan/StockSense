"""StockSense replay/backtest harness (PHASE-01 §6.10)."""

from stocksense_replay.comparator import LedgerRow, diff_runs
from stocksense_replay.isolation import isolated_schema, isolated_topic, validate_run_id
from stocksense_replay.player import Manifest, ManifestTopic, load_manifest, play
from stocksense_replay.recorder import record_topic

__version__ = "0.1.0"

__all__ = [
    "LedgerRow",
    "Manifest",
    "ManifestTopic",
    "diff_runs",
    "isolated_schema",
    "isolated_topic",
    "load_manifest",
    "play",
    "record_topic",
    "validate_run_id",
]
