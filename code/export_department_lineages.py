"""Match the pinned department-evolution alluvial edges to annual STEMM campus records."""
import argparse
import hashlib
import json
import re
from collections import Counter, defaultdict
from pathlib import Path

import pandas as pd

from export_stemm_atlas import YEARS, write_json

REVISION = "a98385013da6a117b87b6ea20d10b64ca3450e62"
TREE = "d94ba7ced4ad6639d80c40e9a1141eb7b6660b49"
SOURCE = f"https://github.com/Gahyoun/korea-university-department-evolution/tree/{REVISION}/alluvial"


def tree_hash(directory):
    def oid(kind, content):
        return hashlib.sha1(kind + b" " + str(len(content)).encode() + b"\0" + content).digest()

    entries = sorted(directory.glob("*.json"), key=lambda p: p.name.encode())
    return oid(
        b"tree",
        b"".join(b"100644 " + p.name.encode() + b"\0" + oid(b"blob", p.read_bytes()) for p in entries),
    ).hex()


def subject(name):
    word = re.sub(r"\s+", "", name)
    word = re.sub(r"(전공|계열|과정|[과부])$", "", word)
    return word[:-1] if len(word) >= 3 and word.endswith("학") else word


def export(source, alluvial, out):
    if tree_hash(alluvial) != TREE:
        raise ValueError(f"Expected the alluvial tree from {SOURCE}")
    data = source / "stemm_citation_names/data"
    roster = pd.read_parquet(
        data / "metric_units.parquet",
        columns=[
            "school_code",
            "year",
            "dept_ko",
            "canonical_school",
            "school_ko",
            "day_night",
            "degree",
            "status",
            "record_id",
            "dept_code",
            "sub_field",
        ],
    )
    roster = roster[roster.year.isin(YEARS)]
    history, at = defaultdict(set), defaultdict(dict)
    for (code, year, name), rows in roster.groupby(["school_code", "year", "dept_ko"]):
        year = int(year)
        history[code, name].add(year)
        for school in set(rows.canonical_school) | set(rows.school_ko):
            at[school, year, name][code] = rows
    verified = pd.read_csv(data / "verified_rename_years.csv")
    reviewed = set()
    for _, g in verified.groupby(["school", "topic", "event_year"]):
        for old in g.loc[g.offset.eq(-1), "record_id"].unique():
            for new in g.loc[g.offset.eq(0), "record_id"].unique():
                reviewed.add((old, new))

    edges = defaultdict(set)
    for item in json.loads((alluvial / "_index.json").read_text())["schools"]:
        doc = json.loads((alluvial.parent / item["file"]).read_text())
        nodes, links = doc["nodes"], doc["links"]
        outgoing = Counter(e[0] for e in links)
        incoming = Counter(e[1] for e in links)
        for i, j, kind, cross, cross_band in links:
            a, b = nodes[i], nodes[j]
            year = b[0]
            if (
                kind not in (0, 3)
                or cross
                or cross_band
                or a[7]
                or b[7]
                or a[4] != 1
                or b[4] != 1
                or b[5] & 6
                or a[0] + 1 != year
                or a[0] not in YEARS
                or year not in YEARS
                or outgoing[i] != 1
                or incoming[j] != 1
            ):
                continue
            old, new = (a[6] or [a[1]])[0], (b[6] or [b[1]])[0]
            if old == new:
                continue
            before = at.get((doc["school"], year - 1, old), {})
            after = at.get((doc["school"], year, new), {})
            codes = before.keys() & after.keys()
            if len(codes) != 1:
                continue
            (code,) = codes
            if year in history[code, old] or year - 1 in history[code, new]:
                continue
            r, s = before[code], after[code]
            if (
                s.status.str.contains("분리|통합").any()
                or set(r.day_night) != set(s.day_night)
                or set(r.degree) != set(s.degree)
            ):
                continue
            formal = any((x, y) in reviewed for x in r.record_id for y in s.record_id)
            same_code = bool((set(r.dept_code.dropna()) & set(s.dept_code.dropna())) - {""})
            clear = subject(old) == subject(new) or (kind == 0 and same_code)
            if not formal and not (clear and set(r.sub_field) == set(s.sub_field)):
                continue
            edges[code].add((year, old, new))
    campuses = {}
    for code, links in sorted(edges.items()):
        neighbors = defaultdict(set)
        for _, a, b in links:
            neighbors[a].add(b)
            neighbors[b].add(a)
        paths = []
        while neighbors:
            stack = [next(iter(neighbors))]
            names = set()
            while stack:
                name = stack.pop()
                if name not in names:
                    names.add(name)
                    stack.extend(neighbors.pop(name))
            annual = {}
            for name in names:
                for y in history[code, name]:
                    annual[y] = name if y not in annual else None
            years = sorted(annual)
            if None in annual.values() or len(years) != years[-1] - years[0] + 1:
                continue
            segments = []
            for y in years:
                name = annual[y]
                if not segments or name != segments[-1][2]:
                    if segments and (y, segments[-1][2], name) not in links:
                        break
                    segments.append([y, y, name])
                else:
                    segments[-1][1] = y
            else:
                paths.append(segments)
        if paths:
            campuses[code] = sorted(paths)
    # The atlas exposes Youngsan's official longitudinal campus IDs too. Propagate
    # a lineage only when another source campus cannot supply any of its names.
    aliases = json.loads((out / "trend-institutions.json").read_text())["institutions"]
    for school in aliases:
        for group in [*school["campuses"], school]:
            paths = []
            for code in group["sourceCodes"]:
                for seq in campuses.get(code, []):
                    if all(
                        (other, n) not in history
                        for other in group["sourceCodes"]
                        if other != code
                        for _, _, n in seq
                    ):
                        paths.append(seq)
            if paths:
                campuses[group["code"]] = sorted(paths)
    write_json(out / "department-lineages.json", dict(source=SOURCE, tree=TREE, campuses=campuses))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for name in ("source", "alluvial", "out"):
        p.add_argument(name, type=Path)
    args = p.parse_args()
    export(args.source, args.alluvial, args.out)
