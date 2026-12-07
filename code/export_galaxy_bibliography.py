"""Resolve the atlas's journal/venue and DOI using only saved OpenAlex records."""
import argparse
import csv
from collections import Counter, defaultdict
import hashlib
from pathlib import Path
import re
import sqlite3
import zlib

import duckdb
import orjson
import pyarrow as pa
import pyarrow.parquet as pq


def short(value):
    return (value or "").rstrip("/").rsplit("/", 1)[-1] or None


def doi_url(value):
    if not value:
        return None
    value = re.sub(
        r"^https?://(?:dx\.)?doi\.org/|^doi:\s*", "", value.strip(), flags=re.I
    )
    return (
        "https://doi.org/" + value
        if re.fullmatch(r"10\.\d{4,9}/[^\s]+", value, re.I)
        else None
    )


def each(path, sql):
    if not path.exists():
        return
    c = sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)
    try:
        for (blob,) in c.execute(sql):
            packet = orjson.loads(zlib.decompress(blob, 47))
            for item in packet["results"] if isinstance(packet, dict) else packet:
                if isinstance(item, dict):
                    yield item
    finally:
        c.close()


def refreshed(path):
    """Read a complete census; match only exact IDs and documented OpenAlex merges."""
    if not path.exists():
        return
    c = sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)
    try:
        if not c.execute(
            "select 1 from audit where stage='complete' limit 1"
        ).fetchone():
            raise ValueError("The new source lookup is still in progress")
        seen = set()
        for requested, digest, blob in c.execute(
            "select requested,sha,body from page order by requested"
        ):
            if hashlib.sha256(blob).hexdigest() != digest:
                raise ValueError("Source cache checksum mismatch")
            dto = orjson.loads(zlib.decompress(blob))
            items = {short(w["id"]): w for w in dto["results"]}
            wanted = set(requested.split("|"))
            if seen & wanted:
                raise ValueError("Duplicate requested ID")
            seen.update(wanted)
            merged = dto["meta"].get("merged_ids") or {}
            aliases = (
                {short(a): short(b) for a, b in merged.items()}
                if isinstance(merged, dict)
                else {}
            )
            for wid in sorted(wanted):
                canonical = wid if wid in items else aliases.get(wid)
                yield wid, canonical, items.get(canonical)
        assert len(seen) == c.execute("select count(*) from seed").fetchone()[0]
    finally:
        c.close()


def export(root, galaxy):
    base = root / "stemm_1990_2025"
    annual = {
        r["wid"]: r["year"]
        for r in pq.read_table(
            base / "models/m1/with_conf/work_axes.parquet",
            columns=["wid", "year"],
            filters=[("year", ">=", 2014)],
        ).to_pylist()
    }
    pairs = {w: [None, None, None, None] for w in annual}
    original_types = {}
    lookup_status = {}
    recent_types = {}
    linked_ids = {}
    latest_raw = {}
    catalog = defaultdict(Counter)
    conflicts = Counter()

    def add(w, doi=None, sid=None, name=None, typ=None):
        sid = short(sid)
        if sid and not re.fullmatch(r"S\d+", sid):
            sid = None
        if sid and (name or typ):
            catalog[sid][(name, typ)] += 1
        if w not in pairs:
            return
        row = pairs[w]
        u = doi_url(doi)
        if u and row[0] and u.lower() != row[0].lower():
            conflicts["doi"] += 1
        if u and not row[0]:
            row[0] = u
        if row[1] and sid and row[1] != sid:
            conflicts["primary_source"] += 1
            return
        if sid:
            row[1] = sid
        if name and not row[2]:
            row[2] = name
        if typ and not row[3]:
            row[3] = typ

    def from_works(records):
        for w in records:
            loc = (w.get("primary_location") or {}).get("source") or {}
            add(
                short(w.get("id")),
                w.get("doi"),
                loc.get("id"),
                loc.get("display_name"),
                loc.get("type"),
            )

    # Most recent direct work->primary source observations first. Never load
    # researcher identity outputs, and keep only bibliographic fields.
    wp = root / "stemm_mobility_1990_2025/world/pages.sqlite"
    from_works(each(wp, "SELECT body FROM page ORDER BY batch,n"))
    phys = root / "stemm_2014_2026/review_2026/physics_atlas"
    for f, sql in [
        (
            phys / "source/references.sqlite",
            "select documents from batches order by utc desc",
        ),
        (
            phys / "affiliation_recovery/source/references.sqlite",
            "select documents from batches order by utc desc",
        ),
        (
            phys / "specialization_comparison/latency/source/references.sqlite",
            "select data from responses where status=200",
        ),
    ]:
        from_works(each(f, sql))
    history = root / "stemm_history_1990_2025/sources/derived/conference"
    for year in range(2014, 2026):
        for r in pq.read_table(
            history / f"{year}.parquet",
            columns=["wid", "doi", "source_id", "source_name", "source_type", "type"],
        ).to_pylist():
            add(r["wid"], r["doi"], r["source_id"], r["source_name"], r["source_type"])
            if r["wid"] in annual:
                original_types[r["wid"]] = r["type"]
    # The conference flags have work->source IDs even where the name was not kept.
    for r in pq.read_table(
        base / "conference_flags.parquet",
        columns=["wid", "source_id", "source_type", "work_type"],
        filters=[("year", ">=", 2014)],
    ).to_pylist():
        add(r["wid"], sid=r["source_id"], typ=r["source_type"])
        if r["wid"] in annual:
            original_types.setdefault(r["wid"], r["work_type"])
    db = duckdb.connect(str(root / "stemm_2014_2026/stemm.duckdb"), read_only=True)
    for w, d, old_type in db.execute(
        "select wid,doi,work_type from papers where year between 2014 and 2025"
    ).fetchall():
        if w in pairs:
            add(w, doi=d)
            original_types[w] = old_type
    db.close()
    for wid, canonical, work in refreshed(base / "lookup/venue_pages.sqlite"):
        if wid not in pairs:
            raise ValueError("Work outside original frame")
        if work is None:
            lookup_status[wid] = "unreturned"
            continue
        loc = work.get("primary_location") or {}
        source = loc.get("source") or {}
        lookup_status[wid] = "merged" if canonical != wid else "matched"
        linked_ids[wid] = canonical
        recent_types[wid] = work.get("type")
        latest_raw[wid] = loc.get("raw_type")
        add(
            wid,
            work.get("doi"),
            source.get("id"),
            source.get("display_name"),
            source.get("type"),
        )
    flags = set(
        r["wid"]
        for r in pq.read_table(
            base / "models/m1/without_conf/work_axes.parquet",
            columns=["wid", "year"],
            filters=[("year", ">=", 2014)],
        ).to_pylist()
    )
    records = []
    by_year = defaultdict(lambda: defaultdict(dict))
    for w, year in annual.items():
        doi, sid, name, typ = pairs[w]
        if sid and sid in catalog:
            observed = catalog[sid]
            if not name:
                names = {n for n, t in observed if n}
                if len(names) == 1:
                    name = names.pop()
            if not typ:
                types = {t for n, t in observed if t}
                if len(types) == 1:
                    typ = types.pop()
        records.append(
            dict(
                wid=w,
                year=year,
                doi=doi,
                source_id=sid,
                source_name=name,
                source_type=typ,
                is_conference=w not in flags,
                original_work_type=original_types.get(w),
                refreshed_work_type=recent_types.get(w),
                refreshed_raw_type=latest_raw.get(w),
                refreshed_id=linked_ids.get(w),
                refresh_status=lookup_status.get(w, "local"),
            )
        )
        if doi or name:
            by_year[year][int(w[-2:]) % 16][w] = [doi, name]
    out = galaxy / "bibliography"
    out.mkdir(parents=True, exist_ok=True)
    for year in sorted(set(annual.values())):
        for shard in range(16):
            p = out / f"{year}-{shard}.json"
            tmp = p.with_suffix(".tmp")
            tmp.write_bytes(orjson.dumps(by_year[year][shard]))
            tmp.replace(p)
    path = base / "lookup/galaxy_bibliography.parquet"
    tmp = path.with_suffix(".partial.parquet")
    tab = pa.Table.from_pylist(records)
    pq.write_table(tab, tmp, compression="zstd")
    tmp.replace(path)
    with (base / "lookup/galaxy_bibliography_by_year.csv").open(
        "w", encoding="utf-8", newline=""
    ) as f:
        cols = [
            "year",
            "unique_works",
            "known_doi",
            "known_source_name",
            "known_source_type",
            "journal_source",
            "conference_policy",
            "conference_and_journal_source",
            "conference_only",
            "nonconference_journal",
            "nonconference_other_source",
            "nonconference_source_unknown",
        ]
        writer = csv.DictWriter(f, fieldnames=cols)
        writer.writeheader()
        count_by_year = defaultdict(Counter)
        for r in records:
            c = count_by_year[r["year"]]
            c["unique_works"] += 1
            c["known_doi"] += bool(r["doi"])
            c["known_source_name"] += bool(r["source_name"])
            c["known_source_type"] += bool(r["source_type"])
            journal = r["source_type"] == "journal"
            is_conf = r["is_conference"]
            c["journal_source"] += journal
            c["conference_policy"] += is_conf
            c["conference_and_journal_source"] += journal and is_conf
            c["conference_only"] += is_conf and not journal
            c["nonconference_journal"] += not is_conf and journal
            c["nonconference_other_source"] += bool(
                not is_conf and r["source_type"] and not journal
            )
            c["nonconference_source_unknown"] += not is_conf and not r["source_type"]
        for year, c in sorted(count_by_year.items()):
            assert (
                c["unique_works"]
                == c["conference_policy"]
                + c["nonconference_journal"]
                + c["nonconference_other_source"]
                + c["nonconference_source_unknown"]
            )
            writer.writerow(dict(year=year, **c))
    result = {
        k: len(records) - tab[k].null_count
        for k in ["doi", "source_id", "source_name", "source_type"]
    }
    result["papers"] = len(records)
    result["conflicts"] = dict(conflicts)
    result["yearRange"] = [2014, 2025]
    result["refreshedRecords"] = dict(Counter(lookup_status.values()))
    result["sourceTypes"] = dict(
        Counter(r["source_type"] or "unknown" for r in records)
    )
    result["workTypeChanges"] = sum(
        bool(
            r["original_work_type"]
            and r["refreshed_work_type"]
            and r["original_work_type"] != r["refreshed_work_type"]
        )
        for r in records
    )
    (out / "coverage.json").write_bytes(orjson.dumps(result))
    print(result, flush=True)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("research_alignment", type=Path)
    p.add_argument("galaxy", type=Path)
    args = p.parse_args()
    export(args.research_alignment, args.galaxy)
