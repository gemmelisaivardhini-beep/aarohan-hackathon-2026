"""Read only source files. Never dereference KML links or execute content."""

import argparse
import collections
import html
import json
import math
import os
import re
import uuid
from pathlib import Path

import openpyxl
from defusedxml import ElementTree as XML
from sqlalchemy import insert, select, update

from .db import (
    MODE,
    Batch,
    Session,
    Site,
    Snapshot,
    Stage,
    User,
    audit,
    canonical,
    digest,
    migrate,
)

HAB = "Mandal_GP_Habitations"
SCREEN = "Habitations_No_Road"


def norm(x):
    return re.sub(r"[\W_]+", "", str(x or "").casefold())


def admin(x):
    name = re.sub(r"^\s*\d+[.)]\s*", "", str(x))
    return norm(
        re.sub(
            r"(?i)\s*(?:mandal|gram panchayat|gp|village)\s*(?:\(\d+h?\))?\s*$",
            "",
            name,
        )
    )


def distance(a, b):
    dx = (a[0] - b[0]) * math.cos(math.radians(a[1]))
    return math.hypot(dx, a[1] - b[1]) * 111195


def coord(p):
    x, y, *z = map(float, p)
    if not (
        -180 <= x <= 180
        and -90 <= y <= 90
        and len(z) <= 1
        and all(map(math.isfinite, z))
    ):
        raise ValueError("Invalid WGS84")
    return [x, y, *z]


def parse_kml(path):
    def walk(n, folders):
        for e in n:
            t = e.tag.split("}")[-1]
            name = e.findtext("{*}name", "")
            if t in ("Folder", "Document"):
                yield from walk(e, folders + [name])
            if t != "Placemark":
                continue
            desc = e.findtext("{*}description", "")
            raw = dict(
                name=name,
                folders=folders,
                id=e.get("id"),
                description=html.unescape(re.sub("<[^>]+>", " ", desc)).strip(),
                archive=re.findall(r"""(?i)src\s*=\s*["']([^"']+)""", desc),
                geom=None,
            )
            try:
                for typ in ("Point", "LineString", "Polygon"):
                    g = e.find("{*}" + typ)
                    if g is None:
                        continue
                    rings = [
                        [coord(p.split(",")) for p in (c.text or "").split()]
                        for c in g.findall(".//{*}coordinates")
                    ]
                    if typ == "LineString" and len(rings[0]) < 2:
                        raise ValueError("Short line")
                    raw["geom"] = dict(
                        type=typ,
                        coordinates=rings
                        if typ == "Polygon"
                        else rings[0]
                        if typ == "LineString"
                        else rings[0][0],
                    )
            except (IndexError, ValueError, TypeError):
                raw["error"] = "Invalid coordinates"
            yield raw

    yield from walk(XML.parse(path).getroot(), [])


def compatible(site, k):
    folders = [admin(x) for x in k["folders"]]
    m, g = admin(site["mandal"]), admin(site["gp"])
    from difflib import SequenceMatcher

    # Allow spelling variants only alongside exact GP, type, identifier and geometry.
    if (
        not m
        or not g
        or not any(
            (a == m or SequenceMatcher(None, a, m).ratio() >= 0.84)
            and g in folders[i + 1 :]
            for i, a in enumerate(folders[1:3], 1)
        )
    ):
        return False
    a = k["geom"]["coordinates"]
    if site["kind"] == "road":
        b = site["info"]["endpoints"]
        return any(
            max(distance(r[0], b[0]), distance(r[-1], b[1])) < 5 for r in (a, a[::-1])
        )
    return distance(a, site["geom"]["coordinates"]) < 5


def value(c):
    v = c.value
    if isinstance(v, int) and re.fullmatch("0+", c.number_format or ""):
        return str(v).zfill(len(c.number_format))
    return v.isoformat() if hasattr(v, "isoformat") else v


def profile(book, kml):
    wb = openpyxl.load_workbook(book, read_only=True, data_only=True, keep_links=False)
    sheets = {}
    for s in wb:
        rows = s.iter_rows(min_row=3)
        keys = [c.value for c in next(rows)]
        sheets[s.title] = [
            (i, dict(zip(keys, map(value, r))))
            for i, r in enumerate(rows, 4)
            if any(c.value is not None for c in r)
            and norm(r[0].value) not in ("subtotal", "total", "grandtotal")
        ]
    wb.close()
    names = {r["Sheet"]: r["Rows"] for _, r in sheets["Index"]}
    ks = list(parse_kml(kml))
    byname = collections.defaultdict(list)
    bypos = collections.defaultdict(list)
    stages = []
    sites = []
    seen = collections.Counter()
    refs = collections.defaultdict(list)
    for i, k in enumerate(ks):
        geom = k["geom"]
        if geom:
            byname[(geom["type"], norm(k["name"]))].append(i)
            if geom["type"] == "Point":
                bypos[tuple(round(v, 4) for v in geom["coordinates"][:2])].append(i)
    counts = collections.Counter()
    errors = []
    for sheet, rows in sheets.items():
        if sheet in ("Index", SCREEN) or sheet.endswith("_Summary"):
            continue
        for n, r in rows:
            kind = (
                "habitation"
                if sheet == HAB
                else "road"
                if "Road ID" in r
                else "building"
            )
            if kind != "habitation" and not str(r.get("S.No.", "")).isdigit():
                continue
            code = str(r.get("Asset code") or r.get("Road ID") or "").strip()
            name = (
                r.get("Road name")
                or r.get("Building name")
                or (r["Habitation"] if kind == "habitation" else None)
            )
            info = dict(sheet=sheet, row=n, observation=r)
            site = dict(
                kind=kind,
                name=str(name or code or sheet.replace("_", " ")),
                code=code or None,
                mandal=r["Mandal"],
                gp=r["Gram Panchayat"],
                department=r.get("Department"),
                category=r.get("Road type") or r.get("Building type") or sheet,
                geom=None,
                info=info,
            )
            counts[kind] += 1
            reason = None
            try:
                if kind == "road":
                    info["endpoints"] = [
                        coord([r[p + " longitude"], r[p + " latitude"]])
                        for p in ("Start", "End")
                    ]
                    candidates = byname["LineString", norm(code)] if code else []
                else:
                    point = coord([r["Longitude"], r["Latitude"]])
                    site["geom"] = dict(type="Point", coordinates=point)
                    candidates = (
                        bypos[tuple(round(v, 4) for v in point)]
                        if kind == "habitation"
                        else byname["Point", norm(code)]
                        if code
                        else []
                    )
                matches = [
                    i
                    for i in candidates
                    if compatible(site, ks[i])
                    and (kind != "habitation" or admin(ks[i]["name"]) == admin(name))
                ]
            except (TypeError, ValueError, KeyError):
                matches = []
                reason = "Missing or invalid coordinates"
            # Exclude sheet row numbers from identity. Never join on an unqualified name.
            key = [
                kind,
                norm(code),
                norm(site["mandal"]),
                norm(site["gp"]),
                norm(r["Habitation"]),
                info.get("endpoints", site["geom"]),
            ]
            base = digest(canonical(key))
            seen[base] += 1
            site["id"] = str(
                uuid.uuid5(uuid.NAMESPACE_URL, base + "#" + str(seen[base]))
            )
            if seen[base] > 1:
                reason = "Duplicate identity, review crosswalk"
            if kind == "habitation" and site["geom"]:
                refs[tuple(key[2:5]) + tuple(point)].append(site)
            stages.append(
                dict(
                    sheet=sheet,
                    row=n,
                    raw=r,
                    entity=site["id"],
                    error=reason,
                    match={"key": key, "candidates": [ks[i]["id"] for i in matches]},
                )
            )
            sites.append((site, matches))
    use = collections.Counter(i for _, matches in sites for i in matches)
    matched = {}
    for site, matches in sites:
        info = site["info"]
        if len(matches) == 1 and use[matches[0]] == 1:
            k = ks[matches[0]]
            matched[matches[0]] = site["id"]
            info["placemark"] = k["id"]
            info["folders"] = k["folders"]
            info["rawName"] = k["name"]
            if site["kind"] == "road":
                site["geom"] = k["geom"]
        else:
            info["review"] = "Ambiguous" if matches else "Unmatched"
    for i, k in enumerate(ks):
        stages.append(
            dict(
                sheet="KML",
                row=i + 1,
                raw=k,
                entity=matched.get(i),
                error=k.get("error"),
                match={"status": "linked" if i in matched else "review"},
            )
        )
    for n, r in sheets[SCREEN]:
        key = tuple(norm(r[f]) for f in ["Mandal", "Gram Panchayat", "Habitation"]) + (
            r["Longitude"],
            r["Latitude"],
        )
        options = refs[key]
        if len(options) == 1:
            options[0]["info"]["screen"] = {
                "category": r["What is on the map within 500 m"],
                "distanceKm": list(r.values())[-1],
                "row": n,
            }
        stages.append(
            dict(
                sheet=SCREEN,
                row=n,
                raw=r,
                entity=options[0]["id"] if len(options) == 1 else None,
                error=None if len(options) == 1 else "Ambiguous or missing habitation",
                match={},
            )
        )
    inventory = [s for s, _ in sites]
    gp = collections.Counter(
        (s["mandal"], s["gp"]) for s in inventory if s["kind"] == "habitation"
    )
    index = {s: len(rows) for s, rows in sheets.items() if s in names}
    index["Road_Summary"] = sum(
        r.get("Total roads") is not None
        for _, r in sheets["Road_Summary"]
        if isinstance(r.get("Total roads"), int)
    )
    for sheet, total in names.items():
        if index.get(sheet) != total:
            errors.append([sheet, "Index", total, index.get(sheet)])
    for kind, summary, col in [
        ("road", "Road_Summary", "Total roads"),
        ("building", "Building_Summary", "Total"),
    ]:
        actual = [
            len(rows)
            for s, rows in sheets.items()
            if rows and ("Road ID" if kind == "road" else "Asset code") in rows[0][1]
        ]
        declared = [r[col] for _, r in sheets[summary][: len(actual)]]
        if actual != declared:
            errors.append([summary, declared, actual])
        counts[kind + "Sheets"] = len(actual)
    for kind, col in [
        ("habitation", "Habitations"),
        ("road", "Total roads"),
        ("building", "Total buildings"),
    ]:
        if sum(r[col] for _, r in sheets["GP_Summary"]) != counts[kind]:
            errors.append(["GP_Summary", col])
    summary = dict(
        counts=counts,
        mandals=len({m for m, g in gp}),
        mandalGP=len(gp),
        blankRoadIDs=sum(s["kind"] == "road" and not s["code"] for s in inventory),
        screen=collections.Counter(
            r["What is on the map within 500 m"] for _, r in sheets[SCREEN]
        ),
        screenLinked=sum("screen" in s["info"] for s in inventory),
        unformed=len(sheets.get("Unformed_Roads", [])),
        kml=len(ks),
        geometry=collections.Counter(
            (k["geom"] or {}).get("type", "missing") for k in ks
        ),
        matched=len(matched),
        unmapped=collections.Counter(s["kind"] for s in inventory if not s["geom"]),
        crosswalkReview=len(ks) - len(matched),
        rowErrors=sum(bool(r["error"]) for r in stages),
        controlErrors=errors,
    )
    return inventory, stages, summary


def activate(db, b):
    if b.active:
        return
    if MODE == "official" and not b.meta.get("approval"):
        raise ValueError("Confirm release first")
    incoming = {
        row.entity: row.record
        for row in db.scalars(select(Snapshot).where(Snapshot.batch == b.id))
    }
    existing = {
        s.id: s for s in db.scalars(select(Site).where(Site.batch.is_not(None)))
    }
    # Preserve foreign keys and verified history when the stable identity is unchanged.
    create = []
    for entity, record in incoming.items():
        if entity not in existing:
            create.append(dict(record, batch=b.id))
            continue
        s = existing[entity]
        verified = s.info.get("verified")
        for k, v in record.items():
            setattr(s, k, v)
        s.batch = b.id
        if verified:
            s.info = {**s.info, "verified": verified}
    if create:
        db.execute(insert(Site), create)
    db.execute(update(Batch).values(active=0))
    b.active = 1
    db.flush()


def load(book, kml, meta, apply=False, user=None):
    sources = [{"file": p.name, "sha256": digest(p.read_bytes())} for p in (book, kml)]
    batch = digest(canonical(sources))
    inventory, stages, summary = profile(book, kml)
    meta = dict(meta, sources=sources)
    if apply:
        if summary["controlErrors"]:
            raise ValueError(summary["controlErrors"])
        with Session.begin() as db:
            actor = db.scalar(select(User).filter_by(login=user, role="Data", active=1))
            if not actor or actor.mandal or actor.department:
                raise ValueError("District data administrator required")
            b = db.get(Batch, batch)
            if not b:
                b = Batch(id=batch, meta=meta, summary=summary)
                db.add(b)
                db.flush()
                db.execute(insert(Stage), [dict(r, batch=batch) for r in stages])
                db.execute(
                    insert(Snapshot),
                    [dict(batch=batch, entity=s["id"], record=s) for s in inventory],
                )
            elif meta.get("approval") and b.meta != meta:
                audit(db, actor, "release metadata", {"old": b.meta, "new": meta})
                b.meta = meta
            if MODE == "official" and not b.meta.get("approval"):
                raise ValueError("Release approval required")
            activate(db, b)
            audit(db, actor, "activate", {"batch": batch})
    return dict(id=batch, **meta, **summary)


if __name__ == "__main__":
    a = argparse.ArgumentParser()
    base = Path(os.getenv("INPUT_DIR", Path.home() / "Downloads"))
    a.add_argument(
        "--book", type=Path, default=base / "ASR_Mandal_GP_Habitation_Assets_Roads.xlsx"
    )
    a.add_argument("--kml", type=Path, default=base / "ITDA Paderu Atlas.kml")
    for k in ("version", "coverage", "cutoff", "approval", "user", "rollback"):
        a.add_argument("--" + k)
    a.add_argument("--apply", action="store_true")
    args = a.parse_args()
    if args.apply or args.rollback:
        from .security import check, getpass

        migrate()
        with Session() as db:
            actor = db.scalar(
                select(User).filter_by(
                    login=args.user, role="Data", active=1, mandal=None, department=None
                )
            )
            if not actor or not check(
                getpass.getpass("Data password: "), actor.password
            ):
                raise ValueError("District data administrator required")
    if args.rollback:
        with Session.begin() as db:
            actor = db.scalar(
                select(User).filter_by(
                    login=args.user, role="Data", active=1, mandal=None, department=None
                )
            )
            if not actor:
                raise ValueError("District data administrator required")
            activate(db, db.get(Batch, args.rollback))
            audit(db, actor, "rollback", {"id": args.rollback})
    else:
        print(
            json.dumps(
                load(
                    args.book,
                    args.kml,
                    {
                        k: getattr(args, k)
                        for k in ("version", "coverage", "cutoff", "approval")
                    },
                    args.apply,
                    args.user,
                ),
                indent=2,
            )
        )
