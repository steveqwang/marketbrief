from marketbrief.providers.base import Bar, NewsItem, Provider, UnknownSymbolError
from marketbrief.providers.live import LiveProvider
from marketbrief.providers.snapshot import SnapshotProvider


def get_provider(name: str, **kwargs) -> Provider:
    if name == "snapshot":
        return SnapshotProvider(**kwargs)
    if name == "live":
        return LiveProvider(**kwargs)
    raise ValueError(f"unknown provider {name!r} (expected 'snapshot' or 'live')")


__all__ = [
    "Bar",
    "LiveProvider",
    "NewsItem",
    "Provider",
    "SnapshotProvider",
    "UnknownSymbolError",
    "get_provider",
]
