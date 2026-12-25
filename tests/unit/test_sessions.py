from concurrent.futures import ThreadPoolExecutor

import pytest
from sqlalchemy import select

from server.database import Database
from server.models import UserSession
from server.services.sessions import Sessions
from tests.conftest import FakeClock

ADDRESS = "https://docs.example.com"


@pytest.fixture
def sessions(database: Database, clock: FakeClock) -> Sessions:
    return Sessions(database, clock)


def test_the_database_does_not_contain_the_token(sessions: Sessions, database: Database) -> None:
    token = sessions.create("Mac, Safari", ADDRESS)
    with database.read() as db:
        row = db.scalars(select(UserSession)).one()
    assert token not in (row.token_hash, row.device_name)
    assert len(token) >= 43  # 32 random bytes


def test_a_session_expires_after_30_days_without_use(sessions: Sessions, clock: FakeClock) -> None:
    token = sessions.create("Mac, Safari", ADDRESS)
    clock.advance(days=30, seconds=-1)
    assert sessions.find(token, ADDRESS) is not None  # this is a use, so the 30 days start again
    clock.advance(days=30, seconds=-1)
    assert sessions.find(token, ADDRESS) is not None
    clock.advance(days=30)
    assert sessions.find(token, ADDRESS) is None
    assert sessions.list() == []


def test_the_last_use_is_written_at_most_once_a_minute(
    sessions: Sessions, clock: FakeClock
) -> None:
    token = sessions.create("Mac, Safari", ADDRESS)
    created = clock()
    clock.advance(seconds=59)
    session = sessions.find(token, ADDRESS)
    assert session is not None and not session.renewed
    assert sessions.list()[0].last_used_at == created
    clock.advance(seconds=1)
    session = sessions.find(token, ADDRESS)
    assert session is not None and session.renewed
    assert sessions.list()[0].last_used_at == clock()
    assert sessions.list()[0].created_at == created


def test_ending_one_session_keeps_the_others(sessions: Sessions, clock: FakeClock) -> None:
    lost = sessions.create("iPhone, Safari", ADDRESS)
    clock.advance(minutes=1)
    kept = sessions.create("Mac, Safari", ADDRESS)
    assert [device.device_name for device in sessions.list()] == ["Mac, Safari", "iPhone, Safari"]
    assert sessions.end(sessions.list()[1].id)
    assert sessions.find(lost, ADDRESS) is None
    assert sessions.find(kept, ADDRESS) is not None


def test_ending_an_unknown_session(sessions: Sessions) -> None:
    assert not sessions.end(12345)


def test_ending_all_sessions(sessions: Sessions) -> None:
    tokens = [sessions.create("Mac, Safari", ADDRESS), sessions.create("iPhone, Safari", ADDRESS)]
    sessions.end_all()
    assert [sessions.find(token, ADDRESS) for token in tokens] == [None, None]


def test_expired_sessions_are_removed_at_the_next_sign_in(
    sessions: Sessions, database: Database, clock: FakeClock
) -> None:
    sessions.create("iPhone, Safari", ADDRESS)
    clock.advance(days=30)
    sessions.create("Mac, Safari", ADDRESS)
    with database.read() as db:
        assert len(db.scalars(select(UserSession)).all()) == 1


def test_many_requests_of_one_device_at_the_same_time(sessions: Sessions, clock: FakeClock) -> None:
    token = sessions.create("Mac, Safari", ADDRESS)
    clock.advance(minutes=5)
    with ThreadPoolExecutor(10) as pool:
        assert all(pool.map(lambda _: sessions.find(token, ADDRESS), range(50)))
