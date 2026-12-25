import io
import sys

import pytest

from server import hash_password as command
from server.services.passwords import COST, hash_password, is_password_hash, verify_password


def test_only_the_same_password_matches() -> None:
    stored = hash_password("пароль 🔑 secret", cost=16)
    assert verify_password("пароль 🔑 secret", stored)
    assert not verify_password("пароль 🔑 Secret", stored)
    assert not verify_password("", stored)


def test_the_same_password_gets_different_hashes() -> None:
    assert hash_password("one password", cost=16) != hash_password("one password", cost=16)


def test_the_hash_survives_an_environment_file() -> None:
    stored = hash_password("one password", cost=16)
    assert not set("$#'\" \\") & set(stored)


@pytest.mark.parametrize("value", ["", "secret", "bcrypt:1:2:3:a:b", "scrypt:16:8:1:AAAA:AAAA"])
def test_other_values_are_not_hashes(value: str) -> None:
    assert not is_password_hash(value)


def test_the_command_prints_a_working_hash(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(sys, "stdin", io.StringIO("a long password\n"))
    command.main()
    name, _, value = capsys.readouterr().out.strip().partition("=")
    assert name == "CLIO_PASSWORD_HASH"
    assert value.startswith(f"scrypt:{COST}:")
    assert verify_password("a long password", value)


def test_the_command_refuses_a_short_password(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(sys, "stdin", io.StringIO("short\n"))
    with pytest.raises(SystemExit, match="at least 8"):
        command.main()
