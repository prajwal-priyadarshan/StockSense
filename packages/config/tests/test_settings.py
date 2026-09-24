from stocksense_config import ClockMode, Environment, Settings


def test_defaults_are_local_and_live(monkeypatch) -> None:
    monkeypatch.delenv("STOCKSENSE_ENV", raising=False)
    settings = Settings(_env_file=None)
    assert settings.stocksense_env == Environment.LOCAL
    assert settings.clock_mode == ClockMode.LIVE


def test_reads_from_environment_case_insensitively(monkeypatch) -> None:
    monkeypatch.setenv("STOCKSENSE_ENV", "paper")
    monkeypatch.setenv("kite_api_key", "abc123")
    settings = Settings(_env_file=None)
    assert settings.stocksense_env == Environment.PAPER
    assert settings.kite_api_key == "abc123"


def test_secrets_never_appear_in_repr_or_str(monkeypatch) -> None:
    monkeypatch.setenv("KITE_API_SECRET", "super-secret-value")
    monkeypatch.setenv("POSTGRES_PASSWORD", "another-secret")
    settings = Settings(_env_file=None)

    assert "super-secret-value" not in repr(settings)
    assert "super-secret-value" not in str(settings)
    assert "another-secret" not in repr(settings)
    # But the DSN (which callers deliberately need) still resolves it:
    assert "another-secret" in settings.postgres_dsn


def test_postgres_dsn_composes_from_parts(monkeypatch) -> None:
    monkeypatch.setenv("POSTGRES_HOST", "db.example")
    monkeypatch.setenv("POSTGRES_PORT", "6543")
    monkeypatch.setenv("POSTGRES_DB", "mydb")
    monkeypatch.setenv("POSTGRES_USER", "myuser")
    monkeypatch.setenv("POSTGRES_PASSWORD", "mypass")
    settings = Settings(_env_file=None)
    assert settings.postgres_dsn == "postgresql://myuser:mypass@db.example:6543/mydb"


def test_market_data_provider_defaults_to_free_angel_one(monkeypatch) -> None:
    from stocksense_config import MarketDataProvider

    monkeypatch.delenv("MARKET_DATA_PROVIDER", raising=False)
    assert Settings(_env_file=None).market_data_provider is MarketDataProvider.ANGELONE

    monkeypatch.setenv("MARKET_DATA_PROVIDER", "kite")
    assert Settings(_env_file=None).market_data_provider is MarketDataProvider.KITE


def test_angel_one_secrets_never_appear_in_repr(monkeypatch) -> None:
    monkeypatch.setenv("ANGEL_PIN", "pin-1234")
    monkeypatch.setenv("ANGEL_TOTP_SECRET", "totp-secret-value")
    settings = Settings(_env_file=None)
    assert "pin-1234" not in repr(settings)
    assert "totp-secret-value" not in repr(settings)
