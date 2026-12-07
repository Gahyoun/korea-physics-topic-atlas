"""Test growth of each STEMM research axis against unique national works outside a unit.

Input is the frozen public STEMM atlas. The school and department analyses share
one BY family within each method and conference definition. No author data needed.
"""
import argparse
import json
from pathlib import Path

import numpy as np
from scipy.special import digamma
from scipy.stats import hypergeom

from export_stemm_atlas import write_json


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def collect_units(root, variant):
    directory = root / "schools"
    aliases = read(root / "trend-institutions.json")["institutions"]
    replaced = {code for school in aliases for code in school["sourceCodes"]}
    catalog = [r for r in read(root / "schools.json") if r["code"] not in replaced]
    for school in catalog + aliases:
        code = school["code"]
        data = read(directory / f"{code}-{variant}.json")
        yield ("school", code, school["school"], school.get("branch"), None), data["annual"]
        campuses = school.get("campuses", [school])
        for campus in campuses:
            rows = data if campus is school else read(directory / f"{campus['code']}-{variant}.json")
            for dept in rows["departments"]:
                yield ("department", campus["code"], campus["school"], campus.get("branch"),
                       dept["dept"]), dept["annual"]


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


def export(root, variant, model, years):
    method, sample = variant.split("-", 1)
    ids = [r["id"] for r in model["axes"]]
    labels = {r["id"]: r["label"] for r in model["axes"]}
    positions = {axis: i for i, axis in enumerate(ids)}
    national, _ = panel(model["annual"], years, positions)
    totals = np.vstack([national[t:t + 3].sum(axis=0) for t in range(len(years) - 2)])
    meta = {k: dict(units=0, eligibleTests=0, significantWindows=0, periods=0)
            for k in ("school", "department")}
    units, arrays = [], []
    for key, annual in collect_units(root, variant):
        level = key[0]
        counts, seen = panel(annual, years, positions)
        if np.any(counts > national):
            raise ValueError(f"Unit exceeds national distinct work count: {key}")
        observed = np.vstack([counts[t:t + 3].sum(axis=0) for t in range(len(years) - 2)])
        other = totals - observed
        full = np.array([seen[t:t + 6].all() for t in range(len(years) - 5)])
        eligible = full[:, None] & (other[:-3] > 0) & (other[3:] > 0)
        if eligible.any():
            meta[level]["units"] += 1
        meta[level]["eligibleTests"] += int(eligible.sum())
        u = len(units)
        units.append((key, counts.astype(np.int32), seen))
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
        history[-1].append(dict(end=endpoint, prior=int(before[j]), observed=int(now[j]),
                                otherPrior=int(rest_before[j]), otherCurrent=int(rest_now[j]),
                                expected=float(expected[j]), excess=float(excess[j]),
                                p=float(p[j]), q=float(q[j])))
    periods = []
    for (index, field), segments in sequences.items():
        key, matrix, seen = units[index]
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
    for key, value in manifest["models"].items():
        export(args.public_data, key, value, manifest["years"])
