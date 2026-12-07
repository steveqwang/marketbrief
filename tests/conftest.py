import pytest

from marketbrief.providers import SnapshotProvider


@pytest.fixture(scope="session")
def provider() -> SnapshotProvider:
    return SnapshotProvider()
