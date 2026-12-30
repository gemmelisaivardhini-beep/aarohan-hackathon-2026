"""Interactive, machine-local evaluation. Never provisions an official identity."""

import getpass
import os
from pathlib import Path

import uvicorn
from sqlalchemy import select

from .db import MODE, PG, Batch, Session, User, migrate
from .importer import load
from .security import account, check


def choose(role):
    with Session.begin() as db:
        existing = db.scalar(
            select(User).filter_by(role=role, active=1, mandal=None, department=None)
        )
        if existing:
            return existing
        print("Create your local evaluation account for", role)
        login = input("Username: ").strip()
        name = input("Your full name: ").strip()
        p = getpass.getpass("Private password (14+ characters): ")
        if getpass.getpass("Confirm: ") != p:
            raise ValueError("Password mismatch")
        u = account(login, name, role, p)
        db.add(u)
        return u


if __name__ == "__main__":
    if MODE != "evaluation" or PG or os.getenv("S3_ENDPOINT"):
        raise RuntimeError("Use the deployment guide for hosted systems")
    if not Path("dist/index.html").exists():
        raise RuntimeError("Run npm run build first")
    migrate()
    choose("District")
    with Session() as db:
        hasinventory = db.scalar(select(Batch).where(Batch.active == 1))
    if not hasinventory:
        folder = Path(os.getenv("INPUT_DIR", Path.home() / "Downloads"))
        paths = [
            folder / "ASR_Mandal_GP_Habitation_Assets_Roads.xlsx",
            folder / "ITDA Paderu Atlas.kml",
        ]
        if all(p.exists() for p in paths):
            print(
                "Importing the evaluation snapshot requires a named Data administrator."
            )
            admin = choose("Data")
            if not check(getpass.getpass("Data password to import: "), admin.password):
                raise ValueError("Access denied")
            summary = load(
                *paths,
                dict(version=None, coverage=None, cutoff=None, approval=None),
                True,
                admin.login,
            )
            print("Evaluation inventory", summary["counts"])
        else:
            print("Configure INPUT_DIR or use the import command for the register.")
    print("Open http://127.0.0.1:8000 on this computer. Press Ctrl+C to stop.")
    uvicorn.run("server.main:app", host="127.0.0.1", port=8000, access_log=False)
