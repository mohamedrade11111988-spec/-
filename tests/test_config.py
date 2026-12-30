import pytest
from pydantic import SecretStr, ValidationError

from app.core.config import Settings


def test_defaults_to_paper_trading() -> None:
    settings = Settings(_env_file=None)
    assert settings.trading_mode == "paper"
    assert settings.live_trading_enabled is False


def test_database_url_must_be_postgresql() -> None:
    with pytest.raises(ValidationError):
        Settings(_env_file=None, database_url=SecretStr("sqlite:///local.db"))


def test_secret_values_are_not_exposed_in_repr() -> None:
    settings = Settings(
        _env_file=None,
        bitget_api_secret=SecretStr("do-not-print-this"),
    )
    assert "do-not-print-this" not in repr(settings)
