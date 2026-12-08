"""Summarize papers by their exact set of annual department affiliations for field filters."""
from argparse import ArgumentParser
from pathlib import Path

import pandas as pd

from export_stemm_atlas import METHODS, SAMPLES, YEARS, write_json


def export(source, public):
    filters = [("year", ">=", YEARS[0]), ("year", "<=", YEARS[-1])]
    scope = ["stemm_field", "mid_field", "sub_field"]
    key = ["school_code", "dept_ko"]
    roster = pd.read_parquet(source / "stemm_citation_names/data/metric_units.parquet",
                             columns=["year", *key, *scope], filters=filters).drop_duplicates()
    if roster.isna().any().any():
        raise ValueError("Incomplete annual department classification")
    units = sorted(set(roster[key].itertuples(index=False, name=None)))
    paths = sorted(set(roster[scope].itertuples(index=False, name=None)))
    unit_ids = {unit: i for i, unit in enumerate(units)}
    path_ids = {path: i for i, path in enumerate(paths)}
    roster["id"] = [unit_ids[u] for u in roster[key].itertuples(index=False, name=None)]
    roster["path"] = [path_ids[p] for p in roster[scope].itertuples(index=False, name=None)]
    annual = {}
    for (year, unit), group in roster.groupby(["year", "id"]):
        annual.setdefault(int(year), []).append([int(unit), *sorted(group.path)])
    write_json(public / "field-registry.json", dict(units=units, paths=paths, years=annual))

    private = source / "stemm_1990_2025"
    codes = {"registry:" + code + "|" + dept: i for i, (code, dept) in enumerate(units)}
    links = pd.read_parquet(private / "unit_works.parquet", columns=["year", "wid", "unit"], filters=filters)
    links["id"] = links.unit.map(codes)
    if links.id.isna().any():
        raise ValueError("Paper affiliation missing in department registry")
    known = roster[["year", "id"]].drop_duplicates()
    if len(links.merge(known, on=["year", "id"], validate="many_to_one")) != len(links):
        raise ValueError("Paper affiliation missing in its publication year")
    affiliates = (links[["year", "wid", "id"]].drop_duplicates().sort_values(["year", "wid", "id"])
                  .groupby(["year", "wid"]).id.agg(tuple).rename("units").reset_index())
    for method in METHODS:
        for sample in SAMPLES:
            works = pd.read_parquet(private / "models" / method / sample / "work_axes.parquet",
                                    columns=["year", "wid", "g2"], filters=filters)
            joined = works.merge(affiliates, on=["year", "wid"], validate="one_to_one")
            if len(joined) != len(works):
                raise ValueError("Incomplete set of affiliated papers")
            counts = joined.groupby(["year", "units", "g2"]).size()
            by_year = {}
            for (year, group), tally in counts.groupby(level=[0, 1]):
                values = [[max(0, int(axis)), int(n)] for axis, n in tally.droplevel([0, 1]).items()]
                by_year.setdefault(int(year), []).append([group, values])
            write_json(public / f"field-counts-{method}-{sample}.json", by_year)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("public", type=Path)
    args = parser.parse_args()
    export(args.source, args.public)
