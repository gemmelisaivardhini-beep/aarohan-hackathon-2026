import os

from sqlalchemy.orm import sessionmaker

from server import backup
from server.db import (
    Assignment,
    Base,
    Control,
    Device,
    Permit,
    Photo,
    Report,
    Site,
    User,
    create_engine,
    digest,
    migrate,
    stamp,
    today,
    uid,
    week,
)


def test_restore_isolated(monkeypatch):
    import io

    migrate()
    # Opaque transport bytes, not evidence. Replace only object IO for the exercise.
    objects = {}
    source = create_engine("sqlite://")
    Base.metadata.create_all(source)
    sessions = sessionmaker(source)
    with sessions.begin() as db:
        db.add(Control(id="schema", info={"mode": "test", "version": 1}))
        user = User(id=uid(), role="EA", name=uid(), login=uid(), password="disabled")
        site = Site(id=uid(), kind="work", name=uid())
        db.add_all([user, site])
        db.flush()
        assignment = Assignment(
            id=uid(),
            start=str(today()),
            site=site.id,
            user=user.id,
            name=uid(),
            role="EA",
            source=uid(),
        )
        device = Device(id=uid(), key=uid(), user=user.id)
        db.add_all([assignment, device])
        db.flush()
        permit = Permit(
            id=uid(),
            assignment=assignment.id,
            device=device.id,
            end=stamp(),
            used=uid(),
        )
        report = Report(
            id=uid(),
            work=site.id,
            user=user.id,
            week=str(week()),
            kind="weekly",
            version=1,
            status="submitted",
            checksum=uid(),
        )
        db.add_all([permit, report])
        db.flush()
        raw = os.urandom(256)
        sha = digest(raw)
        objects["original/" + sha] = raw
        db.add(
            Photo(
                id=permit.used,
                report=report.id,
                permit=permit.id,
                sha=sha,
                signature=uid(),
                fingerprint=uid(),
            )
        )
    monkeypatch.setattr(backup, "Session", sessions)
    monkeypatch.setattr(backup, "read", objects.__getitem__)
    monkeypatch.setattr(backup, "put", objects.__setitem__)
    saved = io.BytesIO()
    before = backup.snapshot(saved)
    objects.clear()
    target = create_engine("sqlite://")
    assert backup.restore(saved, target) == before
    assert (
        before["report"] == before["photo"] == 1
        and digest(objects["original/" + sha]) == sha
    )
    import pytest

    with pytest.raises(ValueError):
        backup.restore(saved, target)
