"""A short name for a device from its `User-Agent`, for example "iPhone, Safari"."""

DEVICES = (
    ("iPhone", "iPhone"),
    ("iPad", "iPad"),
    ("Android", "Android"),
    ("Macintosh", "Mac"),
    ("Windows", "Windows"),
    ("Linux", "Linux"),
)
# The order matters: Edge and Opera also name Chrome, and Chrome also names Safari.
BROWSERS = (
    ("Edg", "Edge"),
    ("OPR/", "Opera"),
    ("Firefox/", "Firefox"),
    ("FxiOS/", "Firefox"),
    ("Chrome/", "Chrome"),
    ("CriOS/", "Chrome"),
    ("Safari/", "Safari"),
)


def device_name(user_agent: str) -> str:
    device = next((name for mark, name in DEVICES if mark in user_agent), "Unknown device")
    browser = next((name for mark, name in BROWSERS if mark in user_agent), None)
    return f"{device}, {browser}" if browser else device
