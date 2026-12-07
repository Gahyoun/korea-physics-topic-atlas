"""Identify increases in the count of a specific physical-science citation community at a school.

Usage: python code/citation_waves/build_significant_periods.py --research-root /path/to/research_alignment
Inputs are frozen publication affiliations, registry flags, cluster assignments and author counts in
stemm_2014_2026/review_2026/physics_atlas. No school-wide paper volume enters any test, cut or effect.
The comparison removes every work affiliated with the focal school from the national cluster count.
No personal metadata is read. Requires pandas, numpy, scipy (>=1.11) and pyarrow.
"""
import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.stats import false_discovery_control, fisher_exact, hypergeom

SITE = Path(__file__).resolve().parents[2] / "docs/citation-waves"
YEARS = np.arange(2014, 2026)
Q = 0.05
KEY = ["school", "cluster", "year"]
COUNT_COLS = ["k", "k0", "o", "o0"]
MEASURES = ["delta", "expected", "excess", "p", "q_bh", "q_by"]


def frame_for(works, links, schools, observation, clusters):
    """One row per academy, reference community, and potential window-ending year."""
    all_rows = pd.MultiIndex.from_product([schools, clusters, YEARS], names=KEY)
    assigned = works.dropna(subset=["cluster"])
    assert assigned.wid.is_unique
    source = links.merge(assigned, on=["wid", "year"], validate="many_to_one")
    annual = (
        source.groupby(KEY)
        .size()
        .reindex(all_rows, fill_value=0)
        .rename("k")
        .reset_index()
    )
    national = assigned.groupby(["cluster", "year"]).size().rename("national")
    annual = annual.join(national, on=["cluster", "year"])
    annual["national"] = annual.national.fillna(0).astype(int)
    annual["o"] = annual.national - annual.k
    assert annual.o.ge(0).all()
    annual = annual.join(observation, on=["school", "year"])
    assert annual.observed.notna().all() and not annual.duplicated(KEY).any()
    assert not (annual.k.gt(0) & ~annual.observed).any()
    annual = annual.drop(columns="national").set_index(KEY)
    shifts = annual.groupby(level=["school", "cluster"])[["k", "o", "observed"]]
    roll = (
        annual[["k", "o", "observed"]].astype(int) + shifts.shift(1) + shifts.shift(2)
    )
    prior = roll.groupby(level=["school", "cluster"]).shift(3)
    six = roll.observed.eq(3) & prior.observed.eq(3)
    both = pd.DataFrame(
        {"k": roll.k, "k0": prior.k, "o": roll.o, "o0": prior.o, "observed": six}
    )
    w = both.reset_index().query("year >= 2019").copy()
    w.loc[~w.observed, COUNT_COLS] = np.nan
    # Absolute national comparison counts in this community must be available in each interval.
    e = w.observed & w.o.gt(0) & w.o0.gt(0)
    w["eligible"] = e
    k, k0, o, o0 = (w.loc[e, c].to_numpy(dtype=int) for c in COUNT_COLS)
    p = hypergeom.sf(k - 1, k + o + k0 + o0, k + k0, k + o)
    assert np.isfinite(p).all()
    w.loc[e, "p"] = p
    w.loc[e, "q_bh"] = false_discovery_control(p, method="bh")
    w.loc[e, "q_by"] = false_discovery_control(p, method="by")
    w["delta"] = w.k - w.k0
    w.loc[e, "expected"] = k0 * (o / o0)
    w["excess"] = w.k - w.expected
    w["significant"] = e & w.q_by.le(Q) & w.delta.gt(0) & w.excess.gt(0)
    for i in np.linspace(0, len(k) - 1, min(36, len(k)), dtype=int):
        direct = fisher_exact(
            [[k[i], o[i]], [k0[i], o0[i]]], alternative="greater"
        ).pvalue
        assert np.isclose(p[i], direct, rtol=1e-11, atol=1e-250)
    annual = annual.reset_index()
    annual.loc[~annual.observed, ["k", "o"]] = np.nan
    return annual, w


def numeric(x, integer=False):
    if pd.isna(x):
        return None
    return int(x) if integer else float(x)


def point(r):
    values = {k: numeric(r[k], True) for k in ["year", *COUNT_COLS, "delta"]}
    values.update(
        {k: numeric(r[k]) for k in ["expected", "excess", "p", "q_bh", "q_by"]}
    )
    values.update({k: bool(r[k]) for k in ["observed", "eligible", "significant"]})
    return values


def public_csv(df, path):
    public = (
        df.loc[df.eligible, [*KEY, *COUNT_COLS, *MEASURES, "significant"]]
        .sort_values(KEY)
        .copy()
    )
    public = public.rename(columns={"year": "window_end"})
    public.insert(2, "prior_start", public.window_end - 5)
    public.insert(3, "prior_end", public.window_end - 3)
    public.insert(4, "window_start", public.window_end - 2)
    public[COUNT_COLS + ["delta"]] = public[COUNT_COLS + ["delta"]].astype(int)
    public.to_csv(path, index=False, compression={"method": "gzip", "mtime": 0})


def write_json(path, data):
    text = (
        json.dumps(data, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
        + "\n"
    )
    temp = path.with_suffix(".json.tmp")
    temp.write_text(text, encoding="utf-8")
    temp.replace(path)


def output(root, site_file):
    source = root.parent / "school_trends"
    links = pd.read_parquet(
        source / "school_work_units.parquet", columns=["school", "year", "wid", "track"]
    )
    links = links[(links.track == "physics") & links.year.isin(YEARS)][
        ["school", "year", "wid"]
    ].drop_duplicates()
    registered = pd.read_parquet(
        source / "school_unit_years.parquet",
        columns=["school", "year", "track", "registered"],
    )
    registered = registered[
        (registered.track == "physics") & registered.year.isin(YEARS)
    ]
    schools = sorted(registered.school.unique())
    ids = pd.MultiIndex.from_product([schools, YEARS], names=["school", "year"])
    paper_seen = pd.MultiIndex.from_frame(links[["school", "year"]].drop_duplicates())
    observation = (
        registered.groupby(["school", "year"])
        .registered.any()
        .reindex(ids, fill_value=False)
    )
    observation = (observation | ids.isin(paper_seen)).rename("observed")
    work = pd.read_parquet(
        root / "assignments.parquet", columns=["wid", "year", "cluster"]
    )
    work = work[work.year.isin(YEARS)].copy()
    tags = list(work.cluster.dropna().sort_values().unique())
    assert len(work) == work.wid.nunique() == 27053 and set(work.wid) == set(links.wid)
    assert len(schools) == 58 and len(tags) == 58
    a, w = frame_for(work, links, schools, observation, tags)
    # Compare only absolute counts against the independently materialized annual tables.
    ref = pd.read_parquet(
        root / "school_annual.parquet", columns=KEY + ["observed", "k", "ref_k"]
    )
    check = a.merge(
        ref[ref.year.isin(YEARS)],
        on=KEY,
        suffixes=("_new", "_old"),
        validate="one_to_one",
    )
    assert len(check) == len(a) and (check.observed_new == check.observed_old).all()
    obs = check[check.observed_new]
    assert obs.k_new.eq(obs.k_old).all() and obs.o.eq(obs.ref_k).all()
    sizes = pd.read_parquet(root / "work_size.parquet", columns=["wid", "n_authors"])
    work_size = work.merge(sizes, on="wid", validate="one_to_one")
    assert len(work_size) == len(work) and work_size.n_authors.notna().all()
    _, slim = frame_for(
        work_size[work_size.n_authors.lt(50)], links, schools, observation, tags
    )
    slim = slim.set_index(KEY, drop=False)
    selected = w[w.significant].sort_values(KEY)
    tested = w.loc[w.eligible]
    # Repeat all comparisons within each alternative partition and align by document overlap.
    alternatives = pd.read_parquet(root / "alternative_partitions.parquet")
    assert alternatives.wid.is_unique and set(alternatives.wid) == set(work.wid)
    matched = pd.read_csv(root / "cluster_stability.csv")
    sensitivity = {}
    scenario_names = sorted(matched.scenario.unique())
    for name in scenario_names:
        alt = alternatives[["wid", "year", name]].rename(columns={name: "cluster"})
        _, aw = frame_for(
            alt, links, schools, observation, sorted(alt.cluster.dropna().unique())
        )
        lookup = matched[matched.scenario == name].set_index("cluster")
        keyed = aw.set_index(KEY)
        for r in selected.itertuples():
            mapping = lookup.loc[r.cluster]
            code = mapping.best_match
            if pd.isna(code):
                result = {
                    "cluster": None,
                    "jaccard": None,
                    "significant": False,
                    "excess": None,
                    "q_by": None,
                }
            else:
                v = keyed.loc[(r.school, code, r.year)]
                result = {
                    "cluster": code,
                    "jaccard": float(mapping.best_jaccard),
                    "significant": bool(v.significant),
                    "excess": numeric(v.excess),
                    "q_by": numeric(v.q_by),
                }
            sensitivity.setdefault((r.school, r.cluster, r.year), {})[name] = result
    periods = []
    series = []
    for (school, cluster), sub in selected.groupby(["school", "cluster"], sort=True):
        aw = a[(a.school == school) & (a.cluster == cluster)].sort_values("year")
        sw = w[(w.school == school) & (w.cluster == cluster)].sort_values("year")
        series.append(
            {
                "school": school,
                "cluster": cluster,
                "annual": [
                    {
                        "year": int(r.year),
                        "k": numeric(r.k, True),
                        "o": numeric(r.o, True),
                        "observed": bool(r.observed),
                    }
                    for r in aw.itertuples()
                ],
                "windows": [point(r) for _, r in sw.iterrows()],
            }
        )
        for _, run in sub.groupby(sub.year.diff().ne(1).cumsum()):
            peak = run.sort_values(
                ["excess", "q_by", "year"], ascending=[False, True, True]
            ).iloc[0]
            end = int(peak.year)
            p = {
                "id": f"p{len(periods)+1:04}",
                "school": school,
                "cluster": cluster,
                "start": int(run.year.min()),
                "end": int(run.year.max()),
                "peak": end,
                "length": len(run),
                "window_start": end - 2,
                "window_end": end,
                "prior_start": end - 5,
                "prior_end": end - 3,
                "q_by_max": float(run.q_by.max()),
            }
            p.update(point(peak))
            p["large_team_excluded"] = point(slim.loc[(school, cluster, end)])
            p["partition_checks"] = sensitivity[school, cluster, end]
            periods.append(p)
    annual_ok = int(a[a.observed][["school", "year"]].drop_duplicates().shape[0])
    effect = w.delta.gt(0) & w.excess.gt(0)
    meta = {
        "schema_version": "community-count-increase-v1",
        "first_year": 2014,
        "last_complete_year": 2025,
        "first_window_end": 2019,
        "window": 3,
        "q_threshold": Q,
        "all_schools": len(schools),
        "all_clusters": len(tags),
        "all_years_school_cluster_windows": len(w),
        "observed_school_years": annual_ok,
        "six_year_tests": int(w.observed.sum()),
        "excluded_unobserved": int((~w.observed).sum()),
        "excluded_no_same_field_comparator": int((w.observed & ~w.eligible).sum()),
        "eligible_tests": len(tested),
        "eligible_schools": tested.school.nunique(),
        "eligible_school_windows": tested[["school", "year"]]
        .drop_duplicates()
        .shape[0],
        "by_pass_before_effect": int(w.q_by.le(Q).sum()),
        "by_pass_after_effect": len(selected),
        "bh_pass_after_effect": int((w.q_bh.le(Q) & effect).sum()),
        "school_count": selected.school.nunique(),
        "cluster_count": selected.cluster.nunique(),
        "series_count": len(series),
        "period_count": len(periods),
        "single_count": sum(p["length"] == 1 for p in periods),
        "sustained_count": sum(p["length"] >= 2 for p in periods),
        "peaks_large_team_excluded_significant": sum(
            p["large_team_excluded"]["significant"] for p in periods
        ),
        "large_team_excluded_tests": int(slim.eligible.sum()),
        "periods_survive_each_partition": {
            s: sum(p["partition_checks"][s]["significant"] for p in periods)
            for s in scenario_names
        },
        "eligibility": {
            "observed_consecutive_years": 6,
            "min_comparator_in_each_window": 1,
            "min_school_count": 0,
        },
        "methods": {
            "unit": "unique work in a specific reference community; multi-school team counted once for each involved school and once nationally",
            "test": "one-sided Fisher exact for [[current school k, current other o], [prior school k0, prior other o0]]; one BY family across all eligible windows, schools and communities",
            "effect": "absolute increase k>k0 and k>expected; expected=k0*o/o0; excess=k-expected",
            "coverage": "observed when a physics unit is registered or a physics-unit work is linked in that school-year. Both full nonoverlapping windows must be observed; partial 2026 excluded",
            "peak": "maximum excess within a run of consecutive significant window-ending years; ties then smallest q_by, then earliest ending year",
            "sensitivity": "remove works with 50+ authors and retest the entire family. Also independently retest each alternative partition and match communities by maximum publication Jaccard",
            "interpretation": "reference-community output count change relative to same-field growth elsewhere; repeated authors/teams can induce within-unit dependence. Consecutive overlapping windows do not independently replicate an event.",
        },
    }
    assert len(tested) + meta["excluded_unobserved"] + meta[
        "excluded_no_same_field_comparator"
    ] == len(w)
    assert sum(p["length"] for p in periods) == len(selected)
    assert not (w.q_by.dropna() < w.q_bh.dropna() - 1e-15).any()
    site_file.parent.mkdir(parents=True, exist_ok=True)
    result = {"meta": meta, "periods": periods, "series": series}
    write_json(site_file, result)
    public_csv(w, site_file.with_name("period-tests.csv.gz"))
    write_json(root / "significant-periods.json", result)
    public_csv(w, root / "period-tests.csv.gz")
    write_json(root / "significance_meta.json", meta)
    w.to_parquet(root / "significance_all_tests.parquet", index=False)
    print(json.dumps(meta, ensure_ascii=False))
    print(
        "Peak windows",
        [
            (
                x["school"],
                x["cluster"],
                x["peak"],
                x["k"],
                x["k0"],
                round(x["expected"], 2),
                round(x["excess"], 2),
                float(x["q_by"]),
            )
            for x in periods
        ],
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--research-root", type=Path, required=True)
    parser.add_argument(
        "--output", type=Path, default=SITE / "significant-periods.json"
    )
    args = parser.parse_args()
    output(
        args.research_root / "stemm_2014_2026/review_2026/physics_atlas/citation_waves",
        args.output,
    )
