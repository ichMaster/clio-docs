import pytest

from server.services.devices import device_name

MAC = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7)"
IPHONE = "Mozilla/5.0 (iPhone; CPU iPhone OS 19_2 like Mac OS X)"
WEBKIT = "AppleWebKit/605.1.15 (KHTML, like Gecko)"
CHROME = "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/150.0.0.0 Safari/537.36"


@pytest.mark.parametrize(
    ("user_agent", "name"),
    [
        (f"{MAC} {WEBKIT} Version/19.2 Safari/605.1.15", "Mac, Safari"),
        (f"{MAC} {CHROME}", "Mac, Chrome"),
        (f"{IPHONE} {WEBKIT} Version/19.2 Mobile/15E148 Safari/604.1", "iPhone, Safari"),
        (f"{IPHONE} {WEBKIT} CriOS/150.0 Mobile/15E148 Safari/604.1", "iPhone, Chrome"),
        (f"Mozilla/5.0 (Linux; Android 16) {CHROME}", "Android, Chrome"),
        (f"Mozilla/5.0 (Windows NT 10.0; Win64; x64) {CHROME} Edg/150.0", "Windows, Edge"),
        (
            "Mozilla/5.0 (X11; Linux x86_64; rv:140.0) Gecko/20100101 Firefox/140.0",
            "Linux, Firefox",
        ),
        (f"{MAC} {WEBKIT}", "Mac"),
        ("", "Unknown device"),
    ],
)
def test_the_name_says_the_device_and_the_browser(user_agent: str, name: str) -> None:
    assert device_name(user_agent) == name
