from pathlib import Path

import pytest

from server.config import ConfigError, load_settings
from tests.conftest import PASSWORD_HASH

VALUES = {
    "CLIO_PUBLIC_URL": "https://docs.example.com:8220",
    "CLIO_DATA_DIR": "/data",
    "CLIO_PASSWORD_HASH": PASSWORD_HASH,
}


def test_the_settings_are_read_from_the_environment() -> None:
    settings = load_settings(VALUES)
    assert settings.public_url == "https://docs.example.com:8220"
    assert settings.data_dir == Path("/data")
    assert PASSWORD_HASH not in repr(settings)


@pytest.mark.parametrize(
    ("value", "origin"),
    [
        ("https://Docs.Example.com/", "https://docs.example.com"),
        ("https://docs.example.com:443", "https://docs.example.com"),
        ("http://127.0.0.1:8220", "http://127.0.0.1:8220"),
        ("http://[::1]:8220", "http://[::1]:8220"),
    ],
)
def test_the_address_is_written_as_a_browser_writes_the_origin(value: str, origin: str) -> None:
    assert load_settings(VALUES | {"CLIO_PUBLIC_URL": value}).public_url == origin


@pytest.mark.parametrize(
    "value",
    [
        "docs.example.com",
        "ftp://docs.example.com",
        "https://docs.example.com/library",
        "https://user@docs.example.com",
        "https://docs.example.com:port",
        "http://docs.example.com",
    ],
)
def test_a_wrong_address_is_refused(value: str) -> None:
    with pytest.raises(ConfigError, match="CLIO_PUBLIC_URL"):
        load_settings(VALUES | {"CLIO_PUBLIC_URL": value})


def test_the_home_address_is_optional() -> None:
    assert load_settings(VALUES).home_url is None
    assert load_settings(VALUES | {"CLIO_HOME_URL": " "}).home_url is None


@pytest.mark.parametrize(
    ("value", "origin"),
    [
        ("http://192.168.1.10:8220/", "http://192.168.1.10:8220"),
        ("http://10.0.0.5:80", "http://10.0.0.5"),
        ("http://127.0.0.1:8221", "http://127.0.0.1:8221"),
    ],
)
def test_the_home_address_is_an_address_of_the_home_network(value: str, origin: str) -> None:
    assert load_settings(VALUES | {"CLIO_HOME_URL": value}).home_url == origin


@pytest.mark.parametrize(
    "value",
    [
        "http://8.8.8.8:8220",
        "http://0.0.0.0:8220",
        "http://docs.example.com:8220",
        "https://192.168.1.10:8220",
        "http://192.168.1.10:8220/library",
        "192.168.1.10:8220",
    ],
)
def test_a_wrong_home_address_is_refused(value: str) -> None:
    with pytest.raises(ConfigError, match="CLIO_HOME_URL"):
        load_settings(VALUES | {"CLIO_HOME_URL": value})


def test_all_missing_variables_are_named() -> None:
    with pytest.raises(ConfigError, match="CLIO_PUBLIC_URL, CLIO_DATA_DIR, CLIO_PASSWORD_HASH"):
        load_settings({"CLIO_DATA_DIR": " "})


def test_a_password_instead_of_its_hash_is_refused_and_not_repeated() -> None:
    with pytest.raises(ConfigError) as error:
        load_settings(VALUES | {"CLIO_PASSWORD_HASH": "my password"})
    assert "my password" not in str(error.value)


def test_backups_go_to_the_data_folder_unless_another_is_named() -> None:
    data_dir = Path(VALUES["CLIO_DATA_DIR"])
    assert load_settings(VALUES).backup_dir == data_dir / "backups"
    assert load_settings(VALUES | {"CLIO_BACKUP_DIR": "/disk"}).backup_dir == Path("/disk")
