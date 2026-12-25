"""Signed-in devices. The database stores only a hash of a session's token.

The hash includes the address of the service where the device signed in, so a token that was read
from the unencrypted connection in the home network is worthless at the other address.
"""

import hashlib
import secrets
from dataclasses import dataclass
from datetime import datetime, timedelta

from sqlalchemy import delete, select, update

from server.clock import Clock
from server.database import Database
from server.models import UserSession

EXPIRES_AFTER = timedelta(days=30)
# The time of the last use is written at most this often, not on every request.
RENEW_EVERY = timedelta(minutes=1)


@dataclass(frozen=True)
class CurrentSession:
    id: int
    renewed: bool


@dataclass(frozen=True)
class Device:
    id: int
    device_name: str
    created_at: datetime
    last_used_at: datetime


def _hash(token: str, address: str) -> str:
    return hashlib.sha256(f"{address} {token}".encode()).hexdigest()


class Sessions:
    def __init__(self, database: Database, clock: Clock) -> None:
        self._database = database
        self._clock = clock

    def create(self, device_name: str, address: str) -> str:
        """Start a session and return its token, which is not stored anywhere."""
        token = secrets.token_urlsafe(32)
        now = self._clock()
        with self._database.write() as db:
            db.execute(delete(UserSession).where(UserSession.last_used_at <= now - EXPIRES_AFTER))
            db.add(
                UserSession(
                    token_hash=_hash(token, address),
                    device_name=device_name,
                    created_at=now,
                    last_used_at=now,
                )
            )
        return token

    def find(self, token: str, address: str) -> CurrentSession | None:
        """The valid session with this token at this address. Finding it is a use of the device."""
        now = self._clock()
        with self._database.read() as db:
            token_hash = _hash(token, address)
            row = db.scalar(select(UserSession).where(UserSession.token_hash == token_hash))
            if row is None or now - row.last_used_at >= EXPIRES_AFTER:
                return None
            session_id, unused_for = row.id, now - row.last_used_at
        if unused_for < RENEW_EVERY:
            return CurrentSession(session_id, renewed=False)
        with self._database.write() as db:
            renewed = db.execute(
                update(UserSession).where(UserSession.id == session_id).values(last_used_at=now)
            )
            # The session can have been ended since it was read.
            return CurrentSession(session_id, renewed=True) if renewed.rowcount else None

    def is_valid(self, session_id: int) -> bool:
        """Whether the session has not ended. Asking is not a use of the device."""
        with self._database.read() as db:
            row = db.get(UserSession, session_id)
            return row is not None and self._clock() - row.last_used_at < EXPIRES_AFTER

    def list(self) -> list[Device]:
        with self._database.read() as db:
            rows = db.scalars(
                select(UserSession)
                .where(UserSession.last_used_at > self._clock() - EXPIRES_AFTER)
                .order_by(UserSession.last_used_at.desc(), UserSession.id.desc())
            )
            return [
                Device(row.id, row.device_name, row.created_at, row.last_used_at) for row in rows
            ]

    def end(self, session_id: int) -> bool:
        with self._database.write() as db:
            ended = db.execute(delete(UserSession).where(UserSession.id == session_id))
            return ended.rowcount > 0

    def end_all(self) -> None:
        with self._database.write() as db:
            db.execute(delete(UserSession))
