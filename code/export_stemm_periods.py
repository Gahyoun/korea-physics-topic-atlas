"""Test growth of each STEMM research axis against unique national works outside a unit.

Input is the frozen public STEMM atlas. The school and department analyses share
one BY family within each method and conference definition. No author data needed.
"""
import argparse
import json
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np
from scipy.special import digamma
from scipy.stats import hypergeom

from export_stemm_atlas import write_json


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def institution_roster(root):
    catalog = read(root / "schools.json")
    aliases = read(root / "trend-institutions.json")["institutions"]
    alias_ids = {s["school"]: s["code"] for s in aliases}
    groups = defaultdict(list)
    for campus in catalog:
        # The parenthetical suffix distinguishes a branch, location or disclosure type.
        groups[campus["school"].split("(")[0].strip()].append(campus)
    schools = {}
    owner = {}
    for name, campuses in groups.items():
        codes = sorted(c["code"] for c in campuses)
        identifier = codes[0] if len(codes) == 1 else alias_ids.get(name, "univ-" + codes[0])
        school = dict(code=identifier, school=campuses[0]["school"] if len(codes) == 1 else name,
                      years=defaultdict(list))
        schools[identifier] = school
        for campus in campuses:
            owner[campus["code"]] = identifier
            for row in campus["yearNames"]:
                school["years"][row["year"]].append(campus["code"])
    for event in read(root / "school-lifecycle.json")["events"]:
        for code in event["retiredCodes"]:
            before = schools[owner[code]]["years"]
            for year in list(before):
                if year < event["effectiveYear"] or code not in before[year]:
                    continue
                after, = {owner[c] for c in event["successorCodes"] if c in owner}
                before[year].remove(code)
                if not before[year]:
                    del before[year]
                schools[after]["years"][year].append(code)
    for school in schools.values():
        for codes in school["years"].values():
            codes.sort()
    return schools


def university_series(root, variant, schools, model):
    method, sample = variant.split("-", 1)
    galaxy = root / "galaxy"
    annual = defaultdict(list)
    for nat in model["annual"]:
        year = nat["year"]
        owners = {code: s["code"] for s in schools.values() for code in s["years"].get(year, [])}
        frame = read(galaxy / f"{sample}-{year}.json")
        works = frame["papers"]
        axes = (read(galaxy / f"keyword-axes-{sample}-{year}.json")["axes"]
                if method == "m2" else (w[1] for w in works))
        by_unit = [owners[unit[0]] for unit in frame["units"]]
        seen = set()
        national = Counter()
        counts = defaultdict(Counter)
        paper_totals = Counter()
        for work, axis in zip(works, axes, strict=True):
            wid = work[0]
            if wid in seen:
                raise ValueError(f"Repeated OpenAlex work in annual input: {year} {wid}")
            seen.add(wid)
            if axis > 0:
                national[axis] += 1
            for school in {by_unit[i] for i in work[5]}:
                paper_totals[school] += 1
                if axis > 0:
                    counts[school][axis] += 1
        if len(seen) != nat["papers"] or national != dict(nat["counts"]):
            raise ValueError(f"Paper-level assignments differ from the national series: {year} {variant}")
        for school in set(owners.values()):
            values = counts[school]
            annual[school].append(dict(year=year, papers=paper_totals[school], assigned=sum(values.values()),
                                       counts=sorted(values.items())))
    return annual


def collect_units(root, variant, schools, model):
    annual = university_series(root, variant, schools, model)
    for code, rows in sorted(annual.items()):
        yield ("school", code, schools[code]["school"], None, None), rows
    lineages = read(root / "department-lineages.json")["campuses"]
    directory = root / "schools"
    aliases = read(root / "trend-institutions.json")["institutions"]
    replaced = {code for school in aliases for code in school["sourceCodes"]}
    catalog = [r for r in read(root / "schools.json") if r["code"] not in replaced]
    for school in catalog + aliases:
        code = school["code"]
        data = read(directory / f"{code}-{variant}.json")
        campuses = school.get("campuses", [school])
        for campus in campuses:
            rows = data if campus is school else read(directory / f"{campus['code']}-{variant}.json")
            latest = {name: path[-1][2] for path in lineages.get(campus["code"], [])
                      for _, _, name in path}
            histories = defaultdict(list)
            for dept in rows["departments"]:
                histories[latest.get(dept["dept"], dept["dept"])].extend(dept["annual"])
            for name, history in histories.items():
                yield ("department", campus["code"], campus["school"], campus.get("branch"), name), history


def panel(rows, years, axes):
    matrix = np.zeros((len(years), len(axes)), dtype=np.int64)
    seen = np.zeros(len(years), dtype=bool)
    for row in rows:
        t = years.index(row["year"])
        if seen[t]:
            raise ValueError("Repeated year for same unit")
        seen[t] = True
        for axis, n in row["counts"]:
            matrix[t, axes[axis]] = n
        if matrix[t].sum() != row["assigned"]:
            raise ValueError("Research-axis counts disagree with assigned total")
    return matrix, seen


def adjusted_pvalues(values, family):
    # The remaining tests have an upper-tail probability exactly 1 (k=0).
    # Treat them as part of the complete family, including its harmonic number.
    order = np.argsort(values, kind="stable")
    ranks = np.arange(1, len(order) + 1, dtype=float)
    harmonic = digamma(family + 1) + np.euler_gamma
    raw = values[order] * (family * harmonic / ranks)
    q = np.empty(len(order))
    q[order] = np.minimum.accumulate(np.minimum(1, raw)[::-1])[::-1]
    return q


def export(root, variant, model, years, schools):
    method, sample = variant.split("-", 1)
    ids = [r["id"] for r in model["axes"]]
    labels = {r["id"]: r["label"] for r in model["axes"]}
    positions = {axis: i for i, axis in enumerate(ids)}
    national, _ = panel(model["annual"], years, positions)
    totals = np.vstack([national[t:t + 3].sum(axis=0) for t in range(len(years) - 2)])
    meta = {k: dict(units=0, eligibleTests=0, significantWindows=0, periods=0)
            for k in ("school", "department")}
    units, arrays = [], []
    for key, annual in collect_units(root, variant, schools, model):
        level = key[0]
        counts, seen = panel(annual, years, positions)
        if np.any(counts > national):
            raise ValueError(f"Unit exceeds national distinct work count: {key}")
        observed = np.vstack([counts[t:t + 3].sum(axis=0) for t in range(len(years) - 2)])
        other = totals - observed
        full = np.array([seen[t:t + 6].all() for t in range(len(years) - 5)])
        assigned = observed.sum(axis=1)
        # An entirely unobserved portfolio cannot establish a zero for this axis.
        comparable = full & (assigned[:-3] > 0) & (assigned[3:] > 0)
        eligible = comparable[:, None] & (other[:-3] > 0) & (other[3:] > 0)
        if eligible.any():
            meta[level]["units"] += 1
        meta[level]["eligibleTests"] += int(eligible.sum())
        u = len(units)
        paper_totals = {r["year"]: r["papers"] for r in annual}
        units.append((key, counts.astype(np.int32), seen, paper_totals))
        ends, axis = np.nonzero(eligible & (observed[3:] > 0))
        if len(ends):
            arrays.append(np.column_stack([np.full(len(ends), u), ends + 5, axis,
                                           observed[ends, axis], observed[ends + 3, axis],
                                           other[ends, axis], other[ends + 3, axis]]))
    tests = sum(v["eligibleTests"] for v in meta.values())
    cols = np.concatenate(arrays) if arrays else np.empty((0, 7), dtype=int)
    unit, end, axis, before, now, rest_before, rest_now = cols.T
    p = hypergeom.sf(now - 1, before + now + rest_before + rest_now, before + now, now + rest_now)
    q = adjusted_pvalues(p, tests) if len(p) else p.copy()
    expected = before * (rest_now / rest_before)
    excess = now - expected
    hits = np.flatnonzero((q <= 0.05) & (now > before) & (excess > 0))
    sequences = {}
    for j in hits:
        field = ids[axis[j]]
        history = sequences.setdefault((unit[j], field), [])
        endpoint = years[end[j]]
        if not history or history[-1][-1]["end"] + 1 != endpoint:
            history.append([])
        paper_totals = units[unit[j]][3]
        national_before = before[j] + rest_before[j]
        national_now = now[j] + rest_now[j]
        pooled = (before[j] + now[j]) * (national_now / (national_before + national_now))
        history[-1].append(dict(end=endpoint, prior=int(before[j]), observed=int(now[j]),
                                otherPrior=int(rest_before[j]), otherCurrent=int(rest_now[j]),
                                unitPapersPrior=sum(paper_totals[y] for y in range(endpoint-5, endpoint-2)),
                                unitPapersCurrent=sum(paper_totals[y] for y in range(endpoint-2, endpoint+1)),
                                conditionalExpected=float(pooled),
                                expected=float(expected[j]), excess=float(excess[j]),
                                p=float(p[j]), q=float(q[j])))
    periods = []
    for (index, field), segments in sequences.items():
        key, matrix, seen, _ = units[index]
        level, code, school, branch, dept = key
        values = [int(n) if registered else None for n, registered in zip(matrix[:, positions[field]], seen)]
        for windows in segments:
            peak = max(windows, key=lambda z: z["excess"])
            periods.append(dict(level=level, code=code, school=school, branch=branch, dept=dept,
                                axis=field, axisLabel=labels[field], annual=values, startEnd=windows[0]["end"],
                                endEnd=windows[-1]["end"], peak=peak, windows=windows))
            meta[level]["periods"] += 1
            meta[level]["significantWindows"] += len(windows)
    periods.sort(key=lambda r: (-r["peak"]["excess"], r["code"], r["dept"] or "", r["axis"], r["startEnd"]))
    write_json(root / "periods" / f"{variant}.json",
               dict(years=years, method=method, sample=sample, eligibleTests=tests, byLevel=meta, periods=periods))
    print(variant, tests, meta, flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("public_data", type=Path)
    args = parser.parse_args()
    manifest = read(args.public_data / "manifest.json")
    schools = institution_roster(args.public_data)
    write_json(args.public_data / "periods/schools.json",
               [s for s in schools.values() if s["code"].startswith("univ-")])
    for key, value in manifest["models"].items():
        export(args.public_data, key, value, manifest["years"], schools)
