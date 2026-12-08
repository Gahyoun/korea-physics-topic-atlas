"""Publish year-specific clusters and aggregate evidence without researcher information."""
import argparse
import csv
import gzip
import io
import json
from pathlib import Path

import numpy as np
import pandas as pd

from export_stemm_atlas import write_json


def representative_seed(checkpoint):
    with np.load(checkpoint) as fit:
        runs = fit["ensemble"]
        assert len(runs) == 32
        matches = np.flatnonzero((runs == fit["rep"]).all(axis=1))
        if not len(matches):
            raise ValueError(f"Representative missing from ensemble: {checkpoint}")
        # fit_annual chooses the first maximum of total similarity.
        return 7307 + int(matches[0])


def save_assignments(path, papers, gamma):
    tmp=path.with_suffix(".tmp")
    with tmp.open("wb") as raw, gzip.GzipFile(mode="wb",filename="",mtime=0,fileobj=raw) as compressed:
        with io.TextIOWrapper(compressed,encoding="utf-8",newline="") as text:
            w=csv.writer(text,lineterminator="\n")
            w.writerow(["wid","gamma1","selected_gamma","selected_cluster","uniform_gamma1"])
            cols=papers.reindex(columns=["wid","baseline","selected","equalWeight"])
            for wid,base,chosen,equal in cols.itertuples(index=False,name=None):
                w.writerow([wid,int(base),gamma if gamma is not None else "",
                            int(chosen) if gamma is not None else "",int(equal) if pd.notna(equal) else ""])
    tmp.replace(path)


def export(source,out):
    private=source/"annual_paper_communities"
    folder=out/"paper-communities"
    folder.mkdir(exist_ok=True,parents=True)
    manifest=json.loads((out/"manifest.json").read_text())
    rows=[]
    for year in range(1990,2026):
        for method in ("m1","m2"):
            for sample in ("with_conf","without_conf"):
                paths=[]
                for f in sorted((private/"fits"/method/sample/str(year)).glob("*/result.json")):
                    obj=json.loads(f.read_text())
                    if method=="m1" and obj.get("weightUniverse")!="annual-korean-stemm-citing-with-conf":
                        continue
                    paths.append((obj,f))
                if len(paths)!=1:raise ValueError(f"Expected exactly one current fit: {year} {method} {sample}")
                obj,f=paths[0]
                obj["weightUniverse"]="annual-korean-stemm-citing-with-conf" if method=="m1" else "fixed-vocabulary-annual-cooccurrences"
                if obj["gamma"] is None:
                    obj["both"]=None
                p=pd.read_parquet(f.parent/"papers.parquet")
                assert p.wid.is_unique and len(p)==obj["works"]
                if year>=2014:
                    n=next(r["papers"] for r in manifest["models"][f"{method}-{sample}"]["annual"] if r["year"]==year)
                    assert n==len(p)
                for col,k in (("baseline","baseline"),("selected","selected"),("equalWeight","equal")):
                    if col in p and obj.get(k) is not None:
                        pos=p.loc[p[col]>0,col]
                        assert (len(pos),pos.nunique())==(obj[k]["assigned"],obj[k]["communities"])
                        root = f.parent / "equal" if k == "equal" else f.parent
                        gamma = obj["gamma"] if k == "selected" else 1
                        obj[k]["seed"] = representative_seed(root / f"gamma-{gamma:.1f}.npz")
                save_assignments(folder/f"{method}-{sample}-{year}.csv.gz",p,obj["gamma"])
                rows.append(obj)
    idf=[json.loads((private/"idf"/str(y)/"summary.json").read_text()) for y in range(1990,2026)]
    write_json(out/"paper-communities.json",dict(years=list(range(1990,2026)),gammas=(np.arange(1,11)/2).tolist(),
                                                runs=32,rows=rows,idf=idf))


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("research",type=Path);p.add_argument("out",type=Path)
    a=p.parse_args();export(a.research,a.out)
