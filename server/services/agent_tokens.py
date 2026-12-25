"""Tokens of external agents (ACCESS.md §Agent tokens). The database stores only a hash of each."""

import hashlib
import secrets
from dataclasses import dataclass
from datetime import datetime, timedelta

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from server.clock import Clock
from server.database import Database
from server.models import AgentToken
from server.services.errors import NotFound

PREFIX = "clio_"
# The built-in agent has no token here, and nobody else may write under its name.
TIRO = "Tiro"
# The time of the last use is written at most this often, not on every request.
USED_EVERY = timedelta(minutes=1)


@dataclass(frozen=True)
class TokenItem:
    id: int
    name: str
    created_at: datetime
    last_used_at: datetime | None


@dataclass(frozen=True)
class Caller:
    """Who calls a tool of the MCP server."""

    name: str
    run_id: int | None = None  # of Tiro


class NameTaken(Exception):
    """Another agent has this name. Two agents with one name could not be told apart."""


class AgentTokens:
    def __init__(self, database: Database, clock: Clock) -> None:
        self._database = database
        self._clock = clock

    def create(self, name: str) -> tuple[TokenItem, str]:
        """The token itself is returned only here; it is not stored anywhere."""
        token = PREFIX + secrets.token_urlsafe(32)
        with self._database.write() as session:
            taken = {row.name.casefold() for row in _valid(session)} | {TIRO.casefold()}
            if name.casefold() in taken:
                raise NameTaken
            row = AgentToken(name=name, token_hash=_hash(token), created_at=self._clock())
            session.add(row)
            session.flush()
            return _item(row), token

    def list(self) -> list[TokenItem]:
        with self._database.read() as session:
            return [_item(row) for row in _valid(session)]

    def revoke(self, token_id: int) -> None:
        with self._database.write() as session:
            row = session.get(AgentToken, token_id)
            if row is None or row.revoked_at is not None:
                raise NotFound
            row.revoked_at = self._clock()

    def agent(self, token: str) -> str | None:
        """The name of the agent with this token. Asking for it is a use of the token."""
        now = self._clock()
        valid = (AgentToken.token_hash == _hash(token)) & AgentToken.revoked_at.is_(None)
        with self._database.read() as session:
            row = session.scalar(select(AgentToken).where(valid))
            if row is None:
                return None
            name, used = row.name, row.last_used_at
        if used is None or now - used >= USED_EVERY:
            with self._database.write() as session:
                session.execute(update(AgentToken).where(valid).values(last_used_at=now))
        return name


def _hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def _valid(session: Session) -> list[AgentToken]:
    rows = select(AgentToken).where(AgentToken.revoked_at.is_(None)).order_by(AgentToken.id)
    return list(session.scalars(rows))


def _item(row: AgentToken) -> TokenItem:
    return TokenItem(row.id, row.name, row.created_at, row.last_used_at)
