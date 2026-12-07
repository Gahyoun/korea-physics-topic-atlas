"""Relate journals to citation communities, work-level OpenAlex topics, and interpreted KPS fields.

Usage: python code/citation_waves/build_journal_map.py --research-root /path/to/research_alignment
Requires PyArrow. Cached OpenAlex primary_topic and topics are read from saved national/pages/YYYY.sqlite.
The project collection script retained each work's primary topic ID/name/subfield/field and all topics'
IDs plus scores. The bibliography and journal identity use physics_atlas/journal_trends/work_journals.parquet;
the existing assignments.parquet, labels.json and kps-fields.json under physics_atlas/citation_waves
supply the physics-only corpus, reference communities and KPS crosswalk. No individual record is published.
The official OpenAlex Topics API dictionary was snapshotted on 2026-12-07 KST. To rebuild,
pass --fetch-taxonomy once, or use the preserved Drive cache. A SHA-256 check ensures the exact historical
dictionary is restored. Differences with the earlier official GitHub model dictionary motivated using the
API version. The 2026 publication-year sample is partial. Person names and work identifiers are excluded.
"""
import argparse
from collections import Counter, defaultdict
import hashlib
import json
from pathlib import Path
import time
from urllib.parse import urlencode
import sqlite3
from urllib.request import urlopen
import zlib

import pyarrow.parquet as pq

SITE = Path(__file__).resolve().parents[2] / "docs/citation-waves"
TAXONOMY_URL = "https://api.openalex.org/topics"
TAXONOMY_SHA = "523b3999aa605b1bead38800c08119f67b2c70ed3adcc241bb60261536ce7fe1"


def fetch_topics(cache, target):
    pages = cache / "api-pages"
    pages.mkdir(exist_ok=True)
    topics = {}
    page = 1
    while True:
        query = urlencode(
            {
                "per_page": 100,
                "page": page,
                "select": "id,display_name,subfield,field,domain",
                "sort": "id:asc",
            }
        )
        saved = pages / f"page-{page:02d}.json"
        if not saved.exists():
            for attempt in range(4):
                try:
                    with urlopen(f"{TAXONOMY_URL}?{query}", timeout=35) as response:
                        content = response.read()
                    assert "results" in json.loads(content)
                    part = saved.with_suffix(".part")
                    part.write_bytes(content)
                    part.replace(saved)
                    break
                except OSError:
                    if attempt == 3:
                        raise
                    time.sleep(1 + attempt)
        data = json.loads(saved.read_bytes())
        for r in data["results"]:
            topic_id = r["id"].rsplit("/", 1)[-1]
            assert topic_id not in topics
            topics[topic_id] = {"id": topic_id, "display_name": r["display_name"]}
            for level in ["subfield", "field", "domain"]:
                value = r[level]
                topics[topic_id][level] = {
                    "id": value["id"].rsplit("/", 1)[-1],
                    "display_name": value["display_name"],
                }
        if len(topics) >= data["meta"]["count"]:
            break
        assert data["results"]
        page += 1
    assert len(topics) == data["meta"]["count"]
    ordered = [topics[i] for i in sorted(topics)]
    content = (
        json.dumps(ordered, ensure_ascii=False, separators=(",", ":")) + "\n"
    ).encode()
    if hashlib.sha256(content).hexdigest() != TAXONOMY_SHA:
        raise ValueError(
            "OpenAlex dictionary has changed. Restore the archived 2026-12-07 dictionary from Drive."
        )
    part = target.with_suffix(".part")
    part.write_bytes(content)
    part.replace(target)


def list_rows(path, columns):
    return pq.read_table(path, columns=columns).to_pylist()


def read_topics(source, wanted):
    try:
        from orjson import loads
    except ImportError:
        loads = json.loads
    found = {}
    by_year = defaultdict(set)
    for wid, year in wanted.items():
        by_year[year].add(wid)
    for year, keys in sorted(by_year.items()):
        rawfile = source / f"{year}.sqlite"
        with sqlite3.connect(rawfile.resolve().as_uri() + "?mode=ro", uri=True) as c:
            for blob_sha, blob in c.execute(
                "select sha256_zlib,body_zlib from page order by month,page_num"
            ):
                assert hashlib.sha256(blob).hexdigest() == blob_sha
                for item in loads(zlib.decompress(blob)):
                    wid = item[0]
                    if wid not in keys or wid in found:
                        continue
                    assert item[3] == year and len(item[7]) == 4
                    primary = item[7]
                    additional = {
                        t[0]: t[1] for t in item[8] if t[0] and t[0] != primary[0]
                    }
                    other = tuple(sorted(additional))
                    zero = sum(score == 0 for score in additional.values())
                    no_score = sum(score is None for score in additional.values())
                    found[wid] = (primary, other, zero, no_score)
        assert keys <= found.keys(), (year, len(keys - found.keys()))
    assert set(found) == wanted.keys()
    return found


def build(research, output, fetch=False):
    atlas = research / "stemm_2014_2026/review_2026/physics_atlas"
    root = atlas / "citation_waves"
    cache = root / "journal_map"
    cache.mkdir(parents=True, exist_ok=True)
    registry_file = cache / "openalex-topics-api-2026-12-07.json"
    if fetch and not registry_file.exists():
        fetch_topics(cache, registry_file)
    registry_bytes = registry_file.read_bytes()
    assert hashlib.sha256(registry_bytes).hexdigest() == TAXONOMY_SHA
    vocabulary = {r["id"]: r for r in json.loads(registry_bytes)}
    assignments = list_rows(root / "assignments.parquet", ["wid", "year", "cluster"])
    wanted = {r["wid"]: r["year"] for r in assignments}
    assert len(wanted) == len(assignments) == 29113
    features = read_topics(research / "national/pages", wanted)
    data = pq.read_table(
        atlas / "journal_trends/work_journals.parquet",
        columns=[
            "wid",
            "year",
            "journal_key",
            "journal_title",
            "source_id",
            "source_title",
            "source_type",
            "issn_l",
            "issn_list",
            "journal_basis",
            "legacy_slug",
        ],
    ).to_pylist()
    venues = {r["wid"]: r for r in data if r["wid"] in wanted}
    assert len(venues) == len(wanted)
    kps_fields = json.loads((root / "kps-fields.json").read_text())
    kps = {}
    for field in kps_fields:
        for a in field["assignments"]:
            assert a["cluster"] not in kps
            kps[a["cluster"]] = {"primary": field["id"], "secondary": a["secondary"]}
    assert len(kps) == 58
    journal_meta = {}
    source_meta = defaultdict(dict)
    missing_reasons = Counter()
    groups = Counter()
    catalog = {}
    topics_seen = set()
    count = Counter()
    topic_meta = defaultdict(Counter)
    for r in assignments:
        wid = r["wid"]
        primary, other, zero, no_score = features[wid]
        topic = primary[0]
        journal = venues[wid]
        assert journal["year"] == r["year"]
        key = journal["journal_key"] or "missing"
        cluster = r["cluster"] or "missing"
        if cluster != "missing":
            assert cluster in kps
        if key not in journal_meta:
            journal_meta[key] = {
                "id": key,
                "title": journal["journal_title"] or "학술지 미관측",
                "works": 0,
                "classified": 0,
                "source_ids": set(),
                "issn_l": set(),
                "issns": set(),
                "clusters": Counter(),
            }
        j = journal_meta[key]
        assert j["title"] == (journal["journal_title"] or "학술지 미관측")
        j["works"] += 1
        j["clusters"][cluster] += 1
        j["classified"] += cluster != "missing"
        sid = journal["source_id"]
        if sid:
            sm = source_meta[key].setdefault(
                sid,
                {
                    "id": sid,
                    "title": journal["source_title"],
                    "type": journal["source_type"],
                    "works": 0,
                    "issn_l": set(),
                    "issns": set(),
                },
            )
            sm["works"] += 1
            assert (sm["title"], sm["type"]) == (
                journal["source_title"],
                journal["source_type"],
            )
            if journal["issn_l"]:
                sm["issn_l"].add(journal["issn_l"])
            sm["issns"].update(journal["issn_list"] or [])
        if key != "missing":
            j["source_ids"].update(
                [journal["source_id"]] if journal["source_id"] else []
            )
            j["issn_l"].update([journal["issn_l"]] if journal["issn_l"] else [])
            j["issns"].update(journal["issn_list"] or [])
            j["issns"].update([journal["issn_l"]] if journal["issn_l"] else [])
        if topic:
            topic_meta[topic][tuple(primary[1:])] += 1
            topics_seen.add(topic)
        topics_seen.update(other)
        groups[key, cluster, topic, other] += 1
        count["with_journal"] += key != "missing"
        count["with_primary"] += topic is not None
        count["with_secondary"] += bool(other)
        count["secondary_assignments"] += len(other)
        count["secondary_zero_score"] += zero
        count["secondary_no_score"] += no_score
        count["works_with_positive_secondary_score"] += len(other) > zero + no_score
        count["classified"] += cluster != "missing"
        count["works"] += 1
        if cluster != "missing" and kps[cluster]["primary"] == "stat":
            count["stat_primary_cluster_works"] += 1
            count["stat_primary_cluster_in_pre_physica_a"] += journal[
                "legacy_slug"
            ] in ("pre", "physica-a")
        if key == "missing":
            missing_reasons[journal["journal_basis"]] += 1
    hierarchy = {level: {} for level in ["subfield", "field", "domain"]}
    for row in vocabulary.values():
        for level in hierarchy:
            v = row[level]
            hierarchy[level][v["id"]] = v["display_name"]
    used = {level: set() for level in hierarchy}
    mismatch = {}
    assert topics_seen <= vocabulary.keys(), sorted(topics_seen - vocabulary.keys())
    for topic in sorted(topics_seen):
        row = vocabulary[topic]
        label = row["display_name"]
        sub, field, domain = [row[level]["id"] for level in hierarchy]
        if topic in topic_meta:
            actual = topic_meta[topic]
            expected = (
                label,
                row["subfield"]["display_name"],
                row["field"]["display_name"],
            )
            if set(actual) != {expected}:
                mismatch[topic] = {
                    "official_api": list(expected),
                    "collection": [[list(k), n] for k, n in actual.items()],
                }
        catalog[topic] = {
            "label": label,
            "subfield": sub,
            "field": field,
            "domain": domain,
        }
        used["subfield"].add(sub)
        used["field"].add(field)
        used["domain"].add(domain)
    details = [
        [j, c, t, list(others), n]
        for (j, c, t, others), n in sorted(
            groups.items(),
            key=lambda pair: (pair[0][0], pair[0][1], pair[0][2] or "", pair[0][3]),
        )
    ]
    journals = sorted(
        journal_meta.values(),
        key=lambda j: (j["id"] == "missing", -j["works"], j["id"]),
    )
    for j in journals:
        sources = sorted(
            source_meta[j["id"]].values(), key=lambda v: (-v["works"], v["id"])
        )
        for v in sources:
            v["issn_l"] = sorted(v["issn_l"])
            v["issns"] = sorted(v["issns"])
        j["sources"] = sources
        j["clusters"] = [
            list(x) for x in sorted(j["clusters"].items(), key=lambda x: (-x[1], x[0]))
        ]
        for field in ["source_ids", "issn_l", "issns"]:
            j[field] = sorted(j[field])
    count.update(
        journals_observed=len(journals) - int("missing" in journal_meta),
        distinct_topics=len(catalog),
        observed_topic_registry_differences=len(mismatch),
        groups=len(groups),
    )
    manifest = {
        "meta": dict(
            count,
            years=[2014, 2026],
            topic_registry_url=TAXONOMY_URL,
            topic_registry_sha256=TAXONOMY_SHA,
            topic_registry_date="2026-12-07",
            missing_journal_reasons=dict(missing_reasons),
            openalex_topic_docs="https://help.openalex.org/data/topics/",
            source_metadata_scope="cached primary OpenAlex source and linked journal identity; non-journal primary sources are retained within the missing journal count",
            primary="one cached OpenAlex primary_topic per work when observed",
            secondary="unique additional topics listed by OpenAlex including zero score, excluding primary; multiple topic memberships; not confidence weighted",
            cluster="fixed reference community, missing when unassigned",
            kps="interpretive primary/secondary field mapping of a reference community",
            group_columns=[
                "journal",
                "cluster",
                "primary_topic",
                "secondary_topics",
                "works",
            ],
        ),
        "journals": journals,
        "topics": catalog,
        "subfields": {k: hierarchy["subfield"][k] for k in sorted(used["subfield"])},
        "fields": {k: hierarchy["field"][k] for k in sorted(used["field"])},
        "domains": {k: hierarchy["domain"][k] for k in sorted(used["domain"])},
        "kps": kps,
        "groups": details,
    }
    assert (
        sum(d[4] for d in details) == len(wanted) == sum(j["works"] for j in journals)
    )
    src_cl = Counter(a["cluster"] or "missing" for a in assignments)
    verified = Counter()
    verified_j = defaultdict(Counter)
    for j, c, t, others, n in details:
        assert (
            (t is None or t in catalog)
            and len(set(others)) == len(others)
            and t not in others
        )
        assert all(o in catalog for o in others)
        verified[c] += n
        verified_j[j][c] += n
    assert verified == src_cl and all(
        verified_j[j["id"]] == dict(j["clusters"]) for j in journals
    )
    output.parent.mkdir(parents=True, exist_ok=True)
    tmp = output.with_suffix(".json.tmp")
    tmp.write_text(
        json.dumps(manifest, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
        + "\n",
        encoding="utf-8",
    )
    tmp.replace(output)
    (cache / "registry_differences.json").write_text(
        json.dumps(mismatch, ensure_ascii=False, indent=2) + "\n"
    )
    print(json.dumps(count, ensure_ascii=False), output.stat().st_size)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--research-root", type=Path, required=True)
    parser.add_argument("--output", type=Path, default=SITE / "journal-map.json")
    parser.add_argument("--fetch-taxonomy", action="store_true")
    args = parser.parse_args()
    build(args.research_root, args.output, args.fetch_taxonomy)
