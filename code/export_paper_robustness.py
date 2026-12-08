"""Public research-axis stability diagnostics, rebuilt from frozen private assignments."""
import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd
import pyarrow.compute as pc
import pyarrow.parquet as pq

from export_stemm_atlas import write_json
from export_paper_galaxy import coupling

REASONS = dict(noReference="연결된 참고문헌 ID 없음", fewRaw="원자료의 고유 참고문헌 1–2개",
               fewUsable="출현빈도 기준을 통과한 참고문헌 3개 미만", fewNeighbors="서지결합망 이웃 2편 미만",
               smallGroup="이웃 기준을 충족한 군집 구성원 30편 미만", noGroupedTerms="군집에 속하는 키워드 없음",
               fewerThanTwoInWinner="최고점 군집을 지지하는 키워드 2개 미만", tiedWithTwoOrMore="키워드 근거 충족 후 최고점 동점")


def count_cited_works(table, checkpoint):
    """Count citing–cited pairs once per paper and audit the fixed model's vocabulary."""
    batches = []
    citing_works = 0
    for batch in table.to_batches(max_chunksize=16_384):
        lists = []
        for wid, refs in zip(batch["wid"].to_pylist(), batch["refs"].to_pandas()):
            if refs is None or not len(refs):
                continue
            unique = np.unique(refs)
            unique = unique[unique != int(wid[1:])]
            if len(unique):
                lists.append(unique)
        if lists:
            batches.append(np.concatenate(lists))
            citing_works += len(lists)
    ids, frequencies = np.unique(np.concatenate(batches), return_counts=True)
    low, high = json.loads((checkpoint / "settings.json").read_text())["reference_df"]
    eligible = (frequencies >= low) & (frequencies <= high)
    with np.load(checkpoint / "reference_vocabulary.npz") as saved:
        np.testing.assert_array_equal(ids[eligible], saved["reference_id"])
    return dict(works=len(table), worksWithReferences=citing_works,
                distinctCitedWorks=len(ids), distinctCitationPairs=int(frequencies.sum()),
                retainedCitedWorks=int(eligible.sum()), referenceDfRange=[low, high])


def citation_coverage(base, sample, docs):
    checkpoint = base / "models/m1" / sample / "checkpoints"
    table = pq.read_table(base / "citation_inputs" / sample / "references.parquet", columns=["wid","refs"])
    raw = pd.Series(pc.fill_null(pc.list_value_length(table["refs"]),0).to_numpy(), index=table["wid"].to_pylist()).reindex(docs.wid)
    assert not raw.isna().any()
    with np.load(checkpoint / "reference_matrix.npz") as mat:
        kept = np.diff(mat["indptr"])
    degree = np.diff(coupling(checkpoint, docs).indptr)
    raw = raw.to_numpy()
    why = np.select([raw == 0,raw < 3,kept < 3,degree < 2,docs.g2 == 0],
                    ["noReference","fewRaw","fewUsable","fewNeighbors","smallGroup"], default="")
    assert np.array_equal(why=="", docs.g2.to_numpy()>0)
    annual = [dict(year=int(year),papers=len(g),assigned=int((g.g2>0).sum()),
                 reasons={k:int((why[g.index]==k).sum()) for k in list(REASONS)[:5]})
            for year,g in docs.groupby("year")]
    counts = count_cited_works(table, checkpoint)
    counts.update(graphPapers=int((kept >= 3).sum()), couplingEdges=int(degree.sum() // 2))
    return annual, counts


def bounds(values):
    a = np.asarray(values,dtype=float)
    if not len(a) or not np.isfinite(a).all():
        raise ValueError("Missing stability comparison")
    return [float(a.min()),float(np.median(a)),float(a.max())]


def export(source, out):
    base = source / "stemm_1990_2025"
    study = source / "paper_axis_robustness"
    catalog = pd.read_csv(base / "comparison/models.csv")
    variants = {}
    for (method,sample),grp in catalog.groupby(["method","version"]):
        store = study/method/sample
        model = base / "models" / method / sample
        cols = ["wid", "year", "g2"] + (["has_abstract"] if method == "m2" else [])
        docs = pd.read_parquet(model / "work_axes.parquet", columns=cols)
        assert docs.wid.is_unique
        params = [dict(gamma=int(r.resolution),axes=int(r.communities),papers=int(r.total),assigned=int(r.assigned))
                  for r in grp.sort_values("resolution").itertuples()]
        if method=="m1":
            coverage, reference_counts = citation_coverage(base, sample, docs)
            rows = pd.read_csv(store / "runs.csv")
            seed = rows.loc[(rows.variant=="full") & (rows.seed!=7307) & (rows.comparison=="original")]
            drop = rows.loc[(rows.variant=="drop10") & (rows.comparison=="same_seed_full")]
        else:
            yearly = json.loads((store/"unassigned.json").read_text())
            coverage = [dict(year=r["year"],papers=sum(v for k,v in r.items() if k!="year"),assigned=r["assigned"],
                             reasons={k:n for k,n in r.items() if k not in ("year","assigned")}) for r in yearly]
            records = json.loads((store/"summary.json").read_text())
            def rows(sub):
                return pd.DataFrame([dict(axes=r["axes"],ari=r["ari"],assigned_jaccard=r["assignedJaccard"],
                                          best_jaccard_median=np.median(list(r["perAxisBest"].values()))) for r in sub])
            seed=rows([r for r in records if not r["deletedPercent"] and r["seed"]!=7307])
            drop=rows([r["paired"] for r in records if r["deletedPercent"]])
        def record(frame):
            return dict(axes=bounds(frame["axes"]), ari=bounds(frame.ari), assignedJaccard=bounds(frame.assigned_jaccard),
                        axisJaccard=bounds(frame.best_jaccard_median))
        assert len(seed)==5 and len(drop)==3 and all(r["papers"]==r["assigned"]+sum(r["reasons"].values()) for r in coverage)
        assert sum(r["assigned"] for r in coverage)==next(p["assigned"] for p in params if p["gamma"]==2)
        # Positive labels identify occupied pooled axes within each publication year.
        by_year = docs.loc[docs.g2 > 0].groupby("year").g2.agg(["size", "nunique"])
        by_year = by_year.reindex([r["year"] for r in coverage], fill_value=0)
        for (_, counts), r in zip(by_year.iterrows(), coverage):
            assert counts["size"] == r["assigned"]
            r["observedAxes"] = int(counts["nunique"])
        variants[f"{method}-{sample}"]=dict(resolutions=params,coverage=coverage,seed=record(seed),edgeDrop=record(drop))
        if method == "m1":
            variants[f"{method}-{sample}"]["referenceCounts"] = reference_counts
        else:
            fit = json.loads((model / "model.json").read_text())
            variants[f"{method}-{sample}"]["keywordCounts"] = dict(
                withAbstract=int(docs.has_abstract.sum()), terms=fit["terms"], cooccurrenceEdges=fit["edges"])
    agreement=pd.read_csv(base/"comparison/paper_agreement.csv").to_dict("records")
    write_json(out/"paper-robustness.json",dict(variants=variants,reasons=REASONS,comparisons=agreement))


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("source",type=Path);p.add_argument("out",type=Path)
    a=p.parse_args();export(a.source,a.out)
