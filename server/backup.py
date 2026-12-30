"""Portable, logical offline backups to a protected volume. Quiesce writes first."""

import argparse
import json
import os
import zipfile
from pathlib import Path

from sqlalchemy import func, insert, inspect, select, text
from sqlalchemy.orm import sessionmaker

from .db import (
    MODE,
    PG,
    Base,
    Control,
    Part,
    Permit,
    Photo,
    Report,
    Session,
    canonical,
    digest,
    engine,
    stamp,
)
from .evidence import put, read


def checks(db):
    records = {p.id: p.sha for p in db.scalars(select(Photo))}
    reports = {r.id: r.checksum for r in db.scalars(select(Report))}
    return dict(photos=records, reports=reports)


def objects(db):
    for sha in db.scalars(select(Photo.sha)):
        yield "original/" + sha, sha
    for row in db.scalars(select(Part).join(Permit).where(Permit.used.is_(None))):
        yield "parts/" + row.permit + "/" + row.sha, row.sha


def snapshot(file):
    with (
        Session.begin() as db,
        zipfile.ZipFile(file, "x", compression=zipfile.ZIP_DEFLATED) as z,
    ):
        if PG:
            db.execute(
                text("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY")
            )
        manifest = {
            "created": stamp(),
            "mode": MODE,
            "schema": 1,
            "counts": {},
            "objects": {},
            "checks": checks(db),
        }
        for table in Base.metadata.sorted_tables:
            if table.name == "token":
                continue
            count = 0
            q = select(table)
            if table.name == "report":
                q = q.order_by(Report.version)
            with z.open(table.name + ".jsonl", "w", force_zip64=True) as out:
                for row in db.execute(q).mappings():
                    out.write(canonical(dict(row)) + b"\n")
                    count += 1
            manifest["counts"][table.name] = count
        for key, sha in objects(db):
            if key in manifest["objects"]:
                continue
            buf = read(key)
            if digest(buf) != sha:
                raise ValueError("Source digest mismatch")
            z.writestr(key, buf)
            manifest["objects"][key] = sha
        z.writestr("manifest.json", canonical(manifest))
    return manifest["counts"]


def restore(file, target=engine):
    if inspect(target).has_table("control"):
        raise ValueError("Restore requires a fresh isolated database")
    with zipfile.ZipFile(file) as z:
        manifest = json.loads(z.read("manifest.json"))
        if manifest["mode"] != MODE or manifest["schema"] != 1:
            raise ValueError("Wrong environment")
        with target.begin() as c:
            if target.dialect.name == "postgresql":
                c.execute(text("CREATE EXTENSION IF NOT EXISTS postgis"))
            Base.metadata.create_all(c)
            if target.dialect.name == "postgresql":
                c.exec_driver_sql(
                    Path(__file__).with_name("001_spatial.sql").read_text()
                )
        with sessionmaker(target).begin() as db:
            for table in Base.metadata.sorted_tables:
                if table.name == "token":
                    continue
                with z.open(table.name + ".jsonl") as stream:
                    batch = []
                    for line in stream:
                        batch.append(json.loads(line))
                        if len(batch) >= 250:
                            db.execute(insert(table), batch)
                            batch = []
                    if batch:
                        db.execute(insert(table), batch)
                if (
                    db.scalar(select(func.count()).select_from(table))
                    != manifest["counts"][table.name]
                ):
                    raise ValueError("Table mismatch")
            for key, sha in objects(db):
                if ".." in key or "\\" in key or digest(z.read(key)) != sha:
                    raise ValueError("Invalid object")
                put(key, z.read(key))
                if digest(read(key)) != sha:
                    raise ValueError("Restore digest mismatch")
            if checks(db) != manifest["checks"]:
                raise ValueError("Report or photo mismatch")
            db.execute(Control.__table__.delete().where(Control.id == "worker"))
    return manifest["counts"]


if __name__ == "__main__":
    a = argparse.ArgumentParser()
    a.add_argument("operation", choices=["snapshot", "restore"])
    a.add_argument("file", type=Path)
    args = a.parse_args()
    if args.operation == "restore" and os.getenv("ISOLATED_RESTORE") != "yes":
        raise ValueError("Point to an empty isolated database and bucket first")
    print((snapshot if args.operation == "snapshot" else restore)(args.file))
