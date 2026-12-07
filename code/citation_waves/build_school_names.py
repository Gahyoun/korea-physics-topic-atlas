"""Attach same-year AcademyInfo school names and campuses to published physics-wave units.

Run from any working directory with Python 3 and PyArrow. Point the argument at the
research_alignment directory on the project's Google Drive:

    python code/citation_waves/build_school_names.py --research-root /path/to/research_alignment

The disclosure database names/departments.sqlite is read-only. Original physical-science
registry records are linked by record_id, not by a fuzzy match between school names.
The 58 public selection labels stay constant across time; old school names are values
under the appropriate selection label. The source physics registry, paper links and
citation assignments are under stemm_2014_2026/review_2026/physics_atlas.
"""
import argparse
from collections import Counter, defaultdict
import json
from pathlib import Path
import sqlite3

import pyarrow.parquet as pq


SITE = Path(__file__).resolve().parents[2] / "docs/citation-waves"


def load_registry(atlas, database):
    columns = ["lineage", "year", "school", "track", "campus", "branch", "names_ko", "record_ids"]
    units = pq.read_table(atlas / "years.parquet", columns=columns, filters=[("track", "=", "physics")]).to_pylist()
    ids = [int(i) for unit in units for i in unit["record_ids"]]
    assert len(ids) == len(set(ids)), "A registry record was assigned to multiple physics units"
    with sqlite3.connect(database.resolve().as_uri() + "?mode=ro", uri=True) as connection:
        connection.row_factory = sqlite3.Row
        source = {}
        for offset in range(0, len(ids), 500):
            batch = ids[offset:offset + 500]
            markers = ",".join("?" for _ in batch)
            query = f"""SELECT record_id, year, school_ko, school_code, branch, dept_area_detail, dept_ko, present
                           FROM department_year WHERE record_id IN ({markers})"""
            source.update((r["record_id"], r) for r in connection.execute(query, batch))
    assert len(source) == len(ids), "A registry record could not be found in the source database"

    grouped = defaultdict(lambda: defaultdict(dict))
    by_unit_year = {}
    source_counts = Counter()
    for unit in units:
        year, school = unit["year"], unit["school"]
        key = (unit["lineage"], year)
        assert key not in by_unit_year
        by_unit_year[key] = school
        linked_names = set()
        for i in unit["record_ids"]:
            row = source[i]
            assert row["present"] and row["year"] == year
            assert (row["school_code"], row["branch"]) == (unit["campus"], unit["branch"])
            assert row["school_ko"] and row["dept_ko"]
            # Preserve the year-specific school name, even if the selected parent school changed.
            # A missing municipality stays missing. Later campus locations are never backfilled.
            local = (row["dept_area_detail"] or "").strip()
            branch = (row["branch"] or "").strip()
            raw_key = (row["school_ko"], row["school_code"], branch, local)
            depts = grouped[school][year].setdefault(raw_key, [])
            if row["dept_ko"] not in depts:
                depts.append(row["dept_ko"])
            linked_names.add(row["dept_ko"])
            source_counts["raw"] += 1
            source_counts["no_locality"] += int(not local)
        assert linked_names == set(unit["names_ko"])
    return grouped, by_unit_year, source_counts


def verify_counts(atlas, published, by_unit_year):
    # Count distinct works within each display school, retaining cross-school coauthorship.
    papers = pq.read_table(atlas / "papers.parquet", columns=["wid", "year", "lineage", "track"],
                           filters=[("track", "=", "physics")]).to_pylist()
    members = defaultdict(set)
    all_year = defaultdict(set)
    for p in papers:
        school = by_unit_year[(p["lineage"], p["year"])]
        members[(school, p["year"])].add(p["wid"])
        all_year[p["year"]].add(p["wid"])
    assn = pq.read_table(atlas / "citation_waves/assignments.parquet", columns=["wid", "year", "cluster"]).to_pylist()
    cluster = {a["wid"]: a["cluster"] for a in assn}
    assert len(cluster) == len(assn)
    assert set(cluster) == set.union(*all_year.values())
    assert all(row["wid"] in all_year[row["year"]] for row in assn)

    def check(row, works):
        hits = Counter(cluster[wid] for wid in works)
        assert row["total"] == len(works)
        assert row["missing"] == hits[None] and row["classified"] == len(works) - hits[None]
        assert row["counts"] == [hits[topic] for topic in published["topics"]]

    for row in published["national"]["rows"]:
        check(row, all_year[row["year"]])
    for selected in published["schools"]:
        for row in selected["rows"]:
            works = members[(selected["school"], row["year"])]
            if row["total"] is None:
                assert not works and not row["registered"]
                assert row["classified"] is None and row["counts"] is None
            else:
                check(row, works)
    return sum(map(len, members.values())), len(cluster)


def build(research_root, wave_path, output):
    atlas = research_root / "stemm_2014_2026/review_2026/physics_atlas"
    published = json.loads(wave_path.read_text(encoding="utf-8"))
    rows, by_unit_year, source_counts = load_registry(atlas, research_root / "names/departments.sqlite")
    assert set(rows) == {unit["school"] for unit in published["schools"]}
    out = {}
    observed = 0
    split = 0
    for entry in published["schools"]:
        school = entry["school"]
        lookup = {}
        assert [r["year"] for r in entry["rows"]] == published["years"]
        for r in entry["rows"]:
            affiliations = []
            for (original, code, branch, locality), depts in sorted(rows[school].get(r["year"], {}).items()):
                affiliations.append({"school": original, "campus": " · ".join(filter(None, (branch, locality))),
                                     "campus_code": code, "departments": depts})
            assert {dept for a in affiliations for dept in a["departments"]} == set(r["labels"]), (school, r["year"])
            assert bool(affiliations) == r["registered"]
            lookup[str(r["year"])] = affiliations
            observed += bool(affiliations)
            split += len(affiliations) > 1
        out[school] = lookup
    matched, unique = verify_counts(atlas, published, by_unit_year)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(out, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8")
    print(f"{len(out)} school labels, {observed} registered school-years, {len(by_unit_year)} unit-years, "
          f"{source_counts['raw']} disclosure rows, {split} school-years with multiple historical names/campuses, "
          f"{source_counts['no_locality']} rows without a contemporary municipality. "
          f"Verified {unique} unique works and {matched} school-work affiliations.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--research-root", required=True, type=Path)
    parser.add_argument("--waves", type=Path, default=SITE / "waves.json")
    parser.add_argument("--output", type=Path, default=SITE / "school-names.json")
    args = parser.parse_args()
    build(args.research_root, args.waves, args.output)
