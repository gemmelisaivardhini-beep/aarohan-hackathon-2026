"""Launch only on loopback. No fixtures persist. Browser test child owns ephemeral credentials."""

import os

os.environ.update(ATLAS_MODE="test", DATABASE_URL="sqlite://")
import uvicorn

from server.db import Session, migrate, uid
from server.importer import load
from server.main import app
from server.security import account
from tests.test_snapshot import paths

if __name__ == "__main__":
    migrate()
    login_name = os.environ.pop("BROWSER_TEST_ID")
    with Session.begin() as db:
        data = account(uid(), "Data", "Data", uid())
        db.add(data)
        db.add(
            account(
                login_name,
                "District",
                "District",
                os.environ.pop("BROWSER_TEST_SECRET"),
            )
        )
    load(*paths(), {}, True, data.login)
    uvicorn.run(
        app,
        host="127.0.0.1",
        port=int(os.environ["BROWSER_TEST_PORT"]),
        access_log=False,
        log_level="warning",
    )
