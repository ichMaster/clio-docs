"""Checking the password, with a growing delay after wrong ones (ACCESS.md §User session)."""

import math
import threading
from dataclasses import dataclass
from datetime import datetime, timedelta

from server.clock import Clock
from server.services.passwords import verify_password

ATTEMPTS_WITHOUT_DELAY = 5
FIRST_DELAY = timedelta(minutes=1)
LONGEST_DELAY = timedelta(hours=1)
FORGET_AFTER = timedelta(days=1)


class WrongPassword(Exception):
    pass


class TooManyAttempts(Exception):
    def __init__(self, retry_after: int) -> None:
        super().__init__(f"next attempt in {retry_after} s")
        self.retry_after = retry_after


@dataclass
class _Attempts:
    last: datetime
    failures: int = 0
    blocked_until: datetime | None = None


class SignIn:
    """The attempts are counted for each network address, in memory: a restart forgets them."""

    def __init__(self, password_hash: str, clock: Clock) -> None:
        self._password_hash = password_hash
        self._clock = clock
        self._lock = threading.Lock()
        self._attempts: dict[str, _Attempts] = {}

    def check(self, address: str, password: str) -> None:
        # The attempt counts as a failure before the slow check of the password. Otherwise many
        # requests sent at the same time would all pass the limit.
        self._count_failure(address)
        if not verify_password(password, self._password_hash):
            raise WrongPassword
        with self._lock:
            self._attempts.pop(address, None)

    def _count_failure(self, address: str) -> None:
        with self._lock:
            now = self._clock()
            self._forget_old(now)
            attempts = self._attempts.setdefault(address, _Attempts(last=now))
            if attempts.blocked_until and attempts.blocked_until > now:
                wait = (attempts.blocked_until - now).total_seconds()
                raise TooManyAttempts(math.ceil(wait))
            attempts.last = now
            attempts.failures += 1
            delays = attempts.failures - ATTEMPTS_WITHOUT_DELAY
            if delays >= 0:
                # The exponent is limited so that the number cannot grow without end.
                delay = min(FIRST_DELAY * 2 ** min(delays, 10), LONGEST_DELAY)
                attempts.blocked_until = now + delay

    def _forget_old(self, now: datetime) -> None:
        old = [key for key, value in self._attempts.items() if now - value.last > FORGET_AFTER]
        for address in old:
            del self._attempts[address]
