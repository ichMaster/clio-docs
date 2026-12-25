"""What several service functions can refuse. REST turns it into a status (server/errors.py)."""


class NotFound(Exception):
    """The object does not exist or is in the trash."""


class FolderIntoItself(Exception):
    """A folder cannot be moved into itself or into a folder inside it."""
