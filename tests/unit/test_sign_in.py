from concurrent.futures import ThreadPoolExecutor

import pytest

from server.services.sign_in import SignIn, TooManyAttempts, WrongPassword
from tests.conftest import PASSWORD, PASSWORD_HASH, FakeClock

HOME, OTHER = "100.64.0.1", "100.64.0.2"


@pytest.fixture
def sign_in(clock: FakeClock) -> SignIn:
    return SignIn(PASSWORD_HASH, clock)


def fail(sign_in: SignIn, times: int = 1, address: str = HOME) -> None:
    for _ in range(times):
        with pytest.raises(WrongPassword):
            sign_in.check(address, "wrong")


def wait_time(sign_in: SignIn, address: str = HOME) -> int:
    with pytest.raises(TooManyAttempts) as error:
        sign_in.check(address, PASSWORD)
    return error.value.retry_after


def test_after_five_wrong_passwords_even_the_right_one_waits(
    sign_in: SignIn, clock: FakeClock
) -> None:
    fail(sign_in, 5)
    assert wait_time(sign_in) == 60
    clock.advance(seconds=59.5)
    assert wait_time(sign_in) == 1
    clock.advance(seconds=0.5)
    sign_in.check(HOME, PASSWORD)


def test_the_delay_doubles_up_to_an_hour(sign_in: SignIn, clock: FakeClock) -> None:
    fail(sign_in, 5)
    minutes = []
    for _ in range(9):
        delay = wait_time(sign_in)
        minutes.append(delay // 60)
        clock.advance(seconds=delay)
        fail(sign_in)
    assert minutes == [1, 2, 4, 8, 16, 32, 60, 60, 60]


def test_attempts_during_the_delay_do_not_make_it_longer(sign_in: SignIn) -> None:
    fail(sign_in, 5)
    assert [wait_time(sign_in) for _ in range(10)] == [60] * 10


def test_another_address_is_not_affected(sign_in: SignIn) -> None:
    fail(sign_in, 5)
    sign_in.check(OTHER, PASSWORD)
    assert wait_time(sign_in) == 60


def test_the_right_password_forgets_earlier_mistakes(sign_in: SignIn) -> None:
    fail(sign_in, 4)
    sign_in.check(HOME, PASSWORD)
    fail(sign_in, 4)
    sign_in.check(HOME, PASSWORD)


def test_mistakes_are_forgotten_after_a_day(sign_in: SignIn, clock: FakeClock) -> None:
    fail(sign_in, 5)
    clock.advance(days=1, seconds=1)
    fail(sign_in, 4)
    sign_in.check(HOME, PASSWORD)


def test_requests_at_the_same_time_do_not_pass_the_limit(sign_in: SignIn) -> None:
    def attempt(_: int) -> str:
        try:
            sign_in.check(HOME, "wrong")
        except (WrongPassword, TooManyAttempts) as error:
            return type(error).__name__
        return "signed in"

    with ThreadPoolExecutor(20) as pool:
        results = list(pool.map(attempt, range(40)))
    assert results.count("WrongPassword") == 5
    assert results.count("TooManyAttempts") == 35
