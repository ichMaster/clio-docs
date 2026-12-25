"""Print the value for CLIO_PASSWORD_HASH: `python -m server.hash_password`.

The password is typed twice without being shown, or read from standard input.
"""

import getpass
import sys

from server.services.passwords import hash_password

MIN_LENGTH = 8


def read_password() -> str:
    if not sys.stdin.isatty():
        return sys.stdin.readline().rstrip("\r\n")
    password = getpass.getpass("Password: ")
    if getpass.getpass("The same password again: ") != password:
        sys.exit("The passwords differ.")
    return password


def main() -> None:
    password = read_password()
    if len(password) < MIN_LENGTH:
        sys.exit(f"The password must have at least {MIN_LENGTH} characters.")
    print(f"CLIO_PASSWORD_HASH={hash_password(password)}")


if __name__ == "__main__":
    main()
