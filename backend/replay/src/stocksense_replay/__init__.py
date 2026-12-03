"""StockSense replay/backtest harness (PHASE-01 §6.10)."""

from stocksense_replay.comparator import LedgerRow, diff_runs
from stocksense_replay.isolation import isolated_schema, isolated_topic, validate_run_id
from stocksense_replay.player import Manifest, ManifestTopic, dump_manifest, load_manifest, play
from stocksense_replay.recorder import record_topic
from stocksense_replay.session_recorder import SESSION_TOPICS, record_session
from stocksense_replay.tracking import default_tracking_uri, log_calibration_reports

__version__ = "0.1.0"

__all__ = [
    "SESSION_TOPICS",
    "LedgerRow",
    "Manifest",
    "ManifestTopic",
    "default_tracking_uri",
    "diff_runs",
    "dump_manifest",
    "isolated_schema",
    "isolated_topic",
    "load_manifest",
    "log_calibration_reports",
    "play",
    "record_session",
    "record_topic",
    "validate_run_id",
]
