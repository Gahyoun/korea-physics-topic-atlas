"""Align the keyword model to each annual bibliography by exact OpenAlex work ID."""
import argparse
import json
from collections import Counter
from pathlib import Path

import pandas as pd

from export_stemm_atlas import SAMPLES, write_json


def export(source, public):
    manifest = json.loads((public / "manifest.json").read_text())
    for sample in SAMPLES:
        model = manifest["models"]["m2-" + sample]
        works = pd.read_parquet(source / "stemm_1990_2025/models/m2" / sample / "work_axes.parquet",
                                columns=["year", "wid", "g2"], filters=[("year", ">=", 2014), ("year", "<=", 2025)])
        if not works.wid.is_unique:
            raise ValueError("Duplicate work ID in keyword model")
        for row in model["annual"]:
            year = row["year"]
            folder = public / "galaxy"
            frame = json.loads((folder / f"{sample}-{year}.json").read_text())
            ids = [r[0] for r in frame["papers"]]
            labels = works.loc[works.year == year].set_index("wid").g2
            if len(ids) != row["papers"] or len(set(ids)) != len(ids) or set(ids) != set(labels.index):
                raise ValueError(f"Bibliography and keyword IDs differ for {sample} {year}")
            axes = labels.loc[ids].astype(int).tolist()
            if Counter(i for i in axes if i > 0) != dict(row["counts"]):
                raise ValueError("Keyword labels differ from annual counts")
            write_json(folder / f"keyword-axes-{sample}-{year}.json", dict(year=year, sample=sample, axes=axes))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("public", type=Path)
    args = parser.parse_args()
    export(args.source, args.public)
