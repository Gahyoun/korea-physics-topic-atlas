"""Build annual public bibliography files for the physics-only citation waves.

From a checkout of the public atlas, run:
    python code/citation_waves/build_paper_index.py --research-root /path/to/research_alignment

Requires PyArrow. The read-only inputs live below the research_alignment Drive directory
in stemm_2014_2026/review_2026/physics_atlas:
  citation_waves/assignments.parquet      final physics-only work-to-cluster assignments
  school_trends/school_work_units.parquet direct author-address-to-physics lineage evidence
  text.parquet                           cached OpenAlex bibliographic title and DOI
  journal_trends/work_journals.parquet    reviewed work-to-journal mapping and DOI

Only physics addresses determine which schools to show. A paper can have a separate physics
education address in the private data; that address does not establish physics membership.
Each unique OpenAlex work appears once in its year, with only the schools used by the
physics counts. DOI is not a deduplication key. In this snapshot three DOI identifiers
are shared by two source work records each; retaining these records preserves published counts.
A public row consists of the cluster ID (or "missing"), a list of school display names,
title, journal (null when unobserved), and normalized DOI identifier (null when unobserved).
The DOI field has no URL prefix. Resolve with https://doi.org/ and a URL-encoded DOI path.
Publish titles and journal names as text, retaining literal scientific symbols.
"""
import argparse
from collections import Counter, defaultdict
import json
from pathlib import Path
import re
from urllib.parse import unquote

import pyarrow.parquet as pq


SITE = Path(__file__).resolve().parents[2] / "docs/citation-waves"
DOI_PREFIX = re.compile(r"^(?:(?:https?://(?:dx\.)?doi\.org/)|doi:\s*)", re.I)
DOI_SHAPE = re.compile(r"10\.\d{4,9}/[^\s\x00-\x1f\x7f\\]+\Z", re.I)


def text_or_none(value):
    return (" ".join(value.split()) or None) if value else None


def doi(value):
    if not value:
        return None
    # OpenAlex can store DOI resolver URLs with percent-encoded DOI punctuation.
    candidate = unquote(DOI_PREFIX.sub("", value.strip())).lower()
    return candidate if DOI_SHAPE.fullmatch(candidate) else None


def records(path, columns):
    return pq.read_table(path, columns=columns).to_pylist()


def unique_by_work(path, columns, requested):
    rows = {}
    for row in records(path, columns):
        wid = row["wid"]
        if wid in requested:
            if wid in rows:
                raise ValueError(f"Repeated work in {path.name}")
            rows[wid] = row
    if set(rows) != requested:
        raise ValueError(f"Missing {len(requested - rows.keys())} work records in {path.name}")
    return rows


def verify_years(index, waves):
    """Count the actual public rows, including unclassified works and registered zeros."""
    counts = defaultdict(Counter)
    school_names = {item["school"] for item in waves["schools"]}
    topics = [*waves["topics"], "missing"]
    assert set(index) == set(waves["years"])
    for year, rows in index.items():
        for cluster, schools, title, journal, identifier in rows:
            assert cluster in topics and schools and schools == sorted(set(schools))
            assert set(schools) <= school_names
            assert isinstance(title, str) and title.strip() and (journal is None or isinstance(journal, str))
            assert identifier is None or DOI_SHAPE.fullmatch(identifier)
            counts[year, None][cluster] += 1
            for school in schools:
                counts[year, school][cluster] += 1

    def check(school, points):
        assert [point["year"] for point in points] == waves["years"]
        for point in points:
            hits = counts[point["year"], school]
            if point["total"] is None:
                assert not hits and not point["registered"] and point["counts"] is None
                continue
            assert sum(hits.values()) == point["total"], (school, point["year"])
            assert [hits[k] for k in waves["topics"]] == point["counts"]
            assert hits["missing"] == point["missing"]
            assert sum(hits.values()) - hits["missing"] == point["classified"]

    check(None, waves["national"]["rows"])
    for entry in waves["schools"]:
        check(entry["school"], entry["rows"])


def build(research_root, wave_file, output):
    atlas = research_root / "stemm_2014_2026/review_2026/physics_atlas"
    waves = json.loads(wave_file.read_text(encoding="utf-8"))
    topics = set(waves["topics"])
    assignment_rows = records(atlas / "citation_waves/assignments.parquet", ["wid", "year", "cluster"])
    assignments = {row["wid"]: row for row in assignment_rows}
    assert len(assignments) == len(assignment_rows)
    wanted = set(assignments)
    memberships = defaultdict(set)
    links = pq.read_table(atlas / "school_trends/school_work_units.parquet",
                          columns=["wid", "year", "school", "track"], filters=[("track", "=", "physics")])
    for row in links.to_pylist():
        wid = row["wid"]
        assert wid in assignments and assignments[wid]["year"] == row["year"]
        memberships[wid].add(row["school"])
    assert memberships.keys() == wanted

    titles = unique_by_work(atlas / "text.parquet", ["wid", "year", "title", "doi"], wanted)
    journals = unique_by_work(atlas / "journal_trends/work_journals.parquet",
                              ["wid", "year", "journal_title", "doi"], wanted)
    index = {year: [] for year in waves["years"]}
    stats = Counter()
    # Break otherwise tied bibliography entries deterministically. Work identifiers stay private.
    ordered = sorted(wanted, key=lambda w: ((text_or_none(titles[w]["title"]) or "").casefold(), w))
    for wid in ordered:
        a, t, j = assignments[wid], titles[wid], journals[wid]
        assert a["year"] == t["year"] == j["year"]
        cluster = a["cluster"] if a["cluster"] is not None else "missing"
        assert cluster == "missing" or cluster in topics
        title = text_or_none(t["title"])
        journal = text_or_none(j["journal_title"])
        identifiers = {v for v in (doi(t["doi"]), doi(j["doi"])) if v is not None}
        if len(identifiers) > 1:
            raise ValueError("The two cached bibliographic sources report inconsistent DOI identifiers")
        identifier = next(iter(identifiers), None)
        stats["title_fallback"] += title is None
        stats["journal_missing"] += journal is None
        stats["doi_missing"] += identifier is None
        stats["doi_present_unusable"] += identifier is None and bool(t["doi"] or j["doi"])
        stats["doi_percent_decoded"] += bool(identifier and "%" in (j["doi"] or t["doi"] or ""))
        stats["unclassified"] += cluster == "missing"
        index[a["year"]].append([cluster, sorted(memberships[wid]), title or "제목 미제공", journal, identifier])

    verify_years(index, waves)
    output.mkdir(parents=True, exist_ok=True)
    for year, rows in index.items():
        target = output / f"{year}.json"
        tmp = target.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(rows, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8")
        tmp.replace(target)
    verify_years({year: json.loads((output / f"{year}.json").read_text(encoding="utf-8")) for year in index}, waves)
    stats.update(unique_works=len(wanted), school_links=sum(map(len, memberships.values())),
                 schools=len(waves["schools"]), years=len(waves["years"]), classified=len(wanted)-stats["unclassified"],
                 school_year_cells=len(waves["schools"])*len(waves["years"]))
    print(json.dumps(stats, ensure_ascii=False, sort_keys=True))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--research-root", type=Path, required=True)
    parser.add_argument("--waves", type=Path, default=SITE / "waves.json")
    parser.add_argument("--output", type=Path, default=SITE / "papers")
    args = parser.parse_args()
    build(args.research_root, args.waves, args.output)
