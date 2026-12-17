"""Reader scope for one authenticated request or trusted job. Never default to the owner."""

import re
from contextlib import contextmanager
from contextvars import ContextVar

_current: ContextVar[str] = ContextVar("reader")


@contextmanager
def scope(reader_id):
    if not isinstance(reader_id, str) or not re.fullmatch("[0-9a-f]{32}", reader_id):
        raise PermissionError("Invalid reader")
    token = _current.set(reader_id)
    try:
        yield
    finally:
        _current.reset(token)


def current():
    try:
        return _current.get()
    except LookupError:
        raise PermissionError("Missing reader") from None


def partition(kind):
    return f"{kind}#{current()}"
