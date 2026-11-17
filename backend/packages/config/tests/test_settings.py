from stocksense_config import ClockMode, Environment, Settings


def test_defaults_are_local_and_live(monkeypatch) -> None:
    monkeypatch.delenv("STOCKSENSE_ENV", raising=False)
    settings = Settings(_env_file=None)
    assert settings.stocksense_env == Environment.LOCAL
    assert settings.clock_mode == ClockMode.LIVE


def test_reads_from_environment_case_insensitively(monkeypatch) -> None:
    monkeypatch.setenv("STOCKSENSE_ENV", "paper")
    monkeypatch.setenv("kite_api_key", "abc123")
    monkeypatch.setenv("POSTGRES_RUNTIME_USER", "stocksense_worker")  # required outside local
    monkeypatch.setenv("POSTGRES_RUNTIME_PASSWORD", "runtime-password")
    monkeypatch.setenv("GATEWAY_JWT_SECRET", "j" * 40)
    monkeypatch.setenv("GATEWAY_LOGIN_PASSWORD", "a-private-password")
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


def test_runtime_login_replaces_the_admin_login_in_the_dsn() -> None:
    from pydantic import SecretStr
    from stocksense_config import Settings

    s = Settings(
        postgres_user="admin",
        postgres_password=SecretStr("adminpw"),
        postgres_runtime_user="stocksense_api",
        postgres_runtime_password=SecretStr("runtimepw"),
    )
    assert s.postgres_dsn.startswith("postgresql://stocksense_api:runtimepw@")
    assert "admin" not in s.postgres_dsn


def test_paper_and_live_refuse_to_start_without_a_runtime_login() -> None:
    import pytest
    from stocksense_config import Environment, Settings

    for env in (Environment.PAPER, Environment.LIVE):
        with pytest.raises(ValueError, match="row-level security"):
            Settings(stocksense_env=env)
    ok = Settings(
        stocksense_env=Environment.PAPER,
        postgres_runtime_user="stocksense_worker",
        postgres_runtime_password="x" * 12,  # type: ignore[arg-type]
        gateway_jwt_secret="j" * 40,  # type: ignore[arg-type]
        gateway_login_password="a-private-password",  # type: ignore[arg-type]
    )
    assert ok.postgres_runtime_user == "stocksense_worker"
    Settings(stocksense_env=Environment.LOCAL, _env_file=None)  # local keeps working without it


def test_dev_default_secrets_are_refused_outside_local() -> None:
    import pytest
    from stocksense_config import Environment, Settings

    runtime = {"postgres_runtime_user": "stocksense_worker", "postgres_runtime_password": "p" * 12}
    with pytest.raises(ValueError, match="GATEWAY_JWT_SECRET.*GATEWAY_LOGIN_PASSWORD"):
        Settings(stocksense_env=Environment.PAPER, _env_file=None, **runtime)  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="at least 32"):
        Settings(
            stocksense_env=Environment.LIVE,
            _env_file=None,
            gateway_jwt_secret="short",  # type: ignore[arg-type]
            gateway_login_password="a-private-password",  # type: ignore[arg-type]
            **runtime,  # type: ignore[arg-type]
        )
    Settings(
        stocksense_env=Environment.LOCAL, _env_file=None
    )  # the defaults still work for local development


def test_retired_jwt_secrets_default_to_none_and_are_secret() -> None:
    from stocksense_config import Settings

    s = Settings(gateway_jwt_retired_secrets=["old-secret-0123456789-0123456789-abcd"])  # type: ignore[list-item]
    assert "old-secret" not in repr(s)
    assert Settings().gateway_jwt_retired_secrets == []


def test_env_file_search_includes_repo_root_env() -> None:
    """Services run from backend/, so the root .env must be on the search path."""
    from stocksense_config.settings import _REPO_ENV_FILE

    files = Settings.model_config["env_file"]
    assert _REPO_ENV_FILE in files
    assert _REPO_ENV_FILE.parent.name != "backend"  # the repo root, not backend/
    assert (_REPO_ENV_FILE.parent / "backend" / "pyproject.toml").exists()
