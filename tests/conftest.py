import os

os.environ.update(ATLAS_MODE="test", DATABASE_URL="sqlite://", ALLOW_LOCAL_VISION="no")
os.environ.pop("S3_ENDPOINT", None)
import pytest


@pytest.fixture(autouse=True)
def isolated_database():
    from server.db import MODE, URL, engine

    assert MODE == "test" and URL == "sqlite://"
    engine.dispose()
    yield
    engine.dispose()
