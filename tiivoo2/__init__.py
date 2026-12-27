"""Unofficial Tiivoo-2 host SDK."""

from .codec import SIZE, encode, fit
from .display import (
    Display,
    DisplayError,
    Receipt,
    SourcePaused,
    Status,
    connect,
    discover,
)

__version__ = "0.1.0"
__all__ = [
    "SIZE",
    "Display",
    "DisplayError",
    "Receipt",
    "SourcePaused",
    "Status",
    "connect",
    "discover",
    "encode",
    "fit",
]
