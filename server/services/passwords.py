"""The hash of the user's password.

The format is `scrypt:N:r:p:salt:hash`. It has no `$`, because Docker Compose replaces `$` in the
values of an environment file.
"""

import base64
import hashlib
import hmac
import secrets

COST = 2**15  # about 32 MB of memory for one check
BLOCK_SIZE = 8
PARALLELISM = 3
MEMORY_LIMIT = 128 * 1024 * 1024


def _derive(password: str, salt: bytes, n: int, r: int, p: int) -> bytes:
    return hashlib.scrypt(
        password.encode(), salt=salt, n=n, r=r, p=p, maxmem=MEMORY_LIMIT, dklen=32
    )


def hash_password(password: str, *, cost: int = COST) -> str:
    salt = secrets.token_bytes(16)
    digest = _derive(password, salt, cost, BLOCK_SIZE, PARALLELISM)
    encoded = [base64.urlsafe_b64encode(value).decode() for value in (salt, digest)]
    return ":".join(["scrypt", str(cost), str(BLOCK_SIZE), str(PARALLELISM), *encoded])


def _parse(password_hash: str) -> tuple[int, int, int, bytes, bytes]:
    name, n, r, p, salt, digest = password_hash.split(":")
    if name != "scrypt":
        raise ValueError("unknown kind of hash")
    parsed_salt, parsed_digest = (base64.urlsafe_b64decode(value) for value in (salt, digest))
    if len(parsed_salt) != 16 or len(parsed_digest) != 32:
        raise ValueError("wrong length")
    return int(n), int(r), int(p), parsed_salt, parsed_digest


def verify_password(password: str, password_hash: str) -> bool:
    n, r, p, salt, digest = _parse(password_hash)
    return hmac.compare_digest(_derive(password, salt, n, r, p), digest)


def is_password_hash(value: str) -> bool:
    """Whether the server can check a password against this value."""
    try:
        verify_password("", value)
    except ValueError:
        return False
    return True
