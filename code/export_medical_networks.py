"""Rebuild the annual nationwide department projection, adding confirmed medical-college affiliations."""
import argparse
from collections import Counter, defaultdict
import json
from pathlib import Path
import random

import igraph as ig
import numpy as np
import pandas as pd
from scipy.sparse import csr_matrix

from export_stemm_atlas import official_spellings, write_json
from medical_registry import COLLEGE_ONLY, medical_basis

YEARS = range(2014, 2026)
SEED = 7307
ROSTER_COLUMNS = [
    "year",
    "school_code",
    "school_ko",
    "school_en",
    "branch",
    "dept_ko",
    "dept_en",
    "college_name",
    "stemm_field",
    "raw_broad",
    "raw_mid",
    "raw_sub",
]


def roster_for_year(roster):
    """Retain all official paths if two same-named degree rows on a campus differ."""
    metadata = {}
    for (code, dept), g in roster.groupby(["school_code", "dept_ko"], sort=True):
        unit = "registry:" + code + "|" + dept
        statuses = [
            bool(medical_basis(str(c or "").strip(), dept))
            for c in g.college_name.fillna("")
        ]
        paths = (
            g[["raw_broad", "raw_mid", "raw_sub"]]
            .drop_duplicates()
            .fillna("")
            .sort_values(["raw_broad", "raw_mid", "raw_sub"])
        )
        metadata[unit] = dict(
            schoolCode=code,
            school=g.school_ko.iloc[0],
            schoolEn=official_spellings(g.school_en),
            branch=official_spellings(g.branch),
            dept=dept,
            deptEn=official_spellings(g.dept_en),
            field=official_spellings(g.stemm_field),
            fieldPaths=[
                [c or None for c in row]
                for row in paths.itertuples(index=False, name=None)
            ],
            medicalCollege=all(statuses),
            mixedMedicalCollege=any(statuses) and not all(statuses),
            unitLevel="department",
        )
    return metadata


def recover(metadata, original, medical):
    """A paper at a medical school can enter its college-only residual at most once."""
    med = medical[["wid", "code", "dept"]].drop_duplicates().copy()
    specific = med[med.dept.ne(COLLEGE_ONLY)].copy()
    specific["unit"] = "registry:" + specific.code + "|" + specific.dept
    assert set(specific.unit).issubset(metadata)
    baseline = original[["wid", "unit"]].drop_duplicates()
    degree = pd.concat(
        [baseline, specific[["wid", "unit"]]], ignore_index=True
    ).drop_duplicates()
    # An explicitly identified medical degree seat has priority even if a same-name
    # official row is shared with another college that year.
    qualified = degree[
        degree.unit.isin({k for k, v in metadata.items() if v["medicalCollege"]})
    ].copy()
    qualified["code"] = qualified.unit.map(
        {k: v["schoolCode"] for k, v in metadata.items()}
    )
    anchors = pd.concat(
        [qualified[["wid", "code"]], specific[["wid", "code"]]], ignore_index=True
    ).drop_duplicates()
    raw = med[med.dept.eq(COLLEGE_ONLY)][["wid", "code"]].drop_duplicates()
    residual = raw.merge(anchors, on=["wid", "code"], how="left", indicator=True)
    residual = residual[residual._merge.eq("left_only")].copy()
    residual["unit"] = "college:" + residual.code
    campus = {v["schoolCode"]: v for v in metadata.values()}
    for code in residual.code.unique():
        v = campus[code]
        metadata["college:" + code] = {
            k: v[k] for k in ("schoolCode", "school", "schoolEn", "branch")
        }
        metadata["college:" + code].update(
            dept=COLLEGE_ONLY,
            deptEn="College of Medicine (department unspecified)",
            field="의학·보건",
            fieldPaths=[],
            medicalCollege=True,
            mixedMedicalCollege=False,
            unitLevel="college",
        )
    result = pd.concat([degree, residual[["wid", "unit"]]], ignore_index=True)
    assert not result.duplicated().any()
    assert not len(residual.merge(anchors, on=["wid", "code"]))
    assert len(degree) >= len(baseline)
    return result, dict(
        officialLinksAdded=len(degree) - len(baseline),
        explicitMedicalDegreeLinks=len(specific),
        collegeOnlyCampusPaperPairs=len(residual),
        campusPaperPairsAlreadyInMedicalUnit=len(raw) - len(residual),
    )


def graph(profiles):
    """National mutual cosine top-10 with boundary ties, as in department_network.graph_for."""
    B = csr_matrix(profiles, dtype=np.float64)
    product = (B @ B.T).toarray()
    norms = np.sqrt(np.diag(product))
    S = product / np.maximum(norms[:, None] * norms[None, :], 1)
    np.fill_diagonal(S, 0)
    size = len(S)
    groups = np.zeros(size, dtype=int)
    if size < 2:
        return groups, []
    k = min(10, size - 1)
    cut = np.partition(S, -k, axis=1)[:, -k]
    close = (S > 0) & (S >= cut[:, None] - 1e-12)
    left, right = np.where(np.triu(close & close.T, k=1))
    g = ig.Graph(n=size, edges=list(zip(left.tolist(), right.tolist())))
    if len(left):
        weight = S[left, right]
        ig.set_random_number_generator(random.Random(SEED))
        membership = np.asarray(
            g.community_leiden(
                objective_function="modularity",
                weights=weight.tolist(),
                resolution=1,
                n_iterations=-1,
            ).membership
        )
        linked = np.asarray(g.degree()) > 0
        cnt = Counter(membership[linked])
        for group, cid in enumerate(sorted(cnt, key=lambda c: (-cnt[c], c)), 1):
            groups[linked & (membership == cid)] = group
    return groups, [
        [int(i), int(j), round(float(S[i, j]), 7)] for i, j in zip(left, right)
    ]


def frame_for_year(public, year, variant, metadata, universe, extra, model):
    method, sample = variant.split("-", 1)
    old = json.loads((public / f"{variant}-{year}.json").read_text())
    baseline = {
        ("registry:" + v["schoolCode"] + "|" + v["dept"]): v for v in old["nodes"]
    }
    links = universe.merge(model, on="wid", validate="many_to_one")
    pubs = links.groupby("unit").size()
    assigned = links[links.g2 > 0].groupby(["unit", "g2"]).size().unstack(fill_value=0)
    eligible = assigned.loc[assigned.sum(axis=1) >= 10].sort_index().copy()
    groups, edges = graph(eligible.to_numpy())
    nodes = []
    areas = defaultdict(Counter)
    names = defaultdict(Counter)
    rate_removed = 0
    for pos, (unit, series) in enumerate(eligible.iterrows()):
        group = int(groups[pos])
        counts = sorted(
            ((int(a), int(n)) for a, n in series.items() if n),
            key=lambda pair: (-pair[1], pair[0]),
        )
        node = dict(
            id=pos,
            **metadata[unit],
            community=group,
            linked=int(pubs[unit]),
            assigned=sum(n for _, n in counts),
            axes=counts,
        )
        old_node = baseline.get(unit)
        if old_node and old_node["linked"] == node["linked"]:
            assert old_node["assigned"] == node["assigned"] and sorted(
                tuple(a) for a in old_node["axes"]
            ) == sorted(counts)
            node.update(
                {
                    k: old_node[k]
                    for k in ("activeAuthors", "attributedPapers", "perAuthor")
                }
            )
        else:
            rate_removed += 1
            node.update(activeAuthors=None, attributedPapers=None, perAuthor=None)
        if group:
            areas[group].update(dict(counts))
            names[group][node["dept"]] += 1
        nodes.append(node)
    assert set(baseline) <= set(eligible.index)
    communities = []
    for group, labels in sorted(names.items()):
        top = max(labels.values())
        communities.append(
            dict(
                id=group,
                n=sum(labels.values()),
                labels=sorted(d for d, v in labels.items() if v == top),
                votes=top,
                axes=sorted(areas[group].items(), key=lambda p: (-p[1], p[0]))[:3],
            )
        )
    report = dict(
        eligibleDepartments=sum(n["unitLevel"] == "department" for n in nodes),
        eligibleResidualColleges=sum(n["unitLevel"] == "college" for n in nodes),
        eligibleMedicalNodes=sum(n["medicalCollege"] for n in nodes),
        campusesWithEligibleMedicalNode=len(
            {n["schoolCode"] for n in nodes if n["medicalCollege"]}
        ),
        recoveredNodesWithoutComparableRate=rate_removed,
        eligibleNodesWithoutPerAuthor=sum(n["perAuthor"] is None for n in nodes),
        **extra,
    )
    result = dict(
        year=year,
        method=method,
        sample=sample,
        registered=old["registered"],
        linked=len(pubs),
        eligible=len(nodes),
        assignedCommunity=int((groups > 0).sum()),
        schools=old["schools"],
        nodes=nodes,
        edges=edges,
        communities=communities,
        coverage=report,
    )
    write_json(public / "networks" / f"{variant}-{year}.json", result)
    return report


def main(source, public):
    root = source / "stemm_1990_2025"
    public_out = public / "networks"
    public_out.mkdir(exist_ok=True)
    roster = pd.read_parquet(
        source / "stemm_citation_names/data/metric_units.parquet",
        columns=ROSTER_COLUMNS,
    )
    original = pd.read_parquet(
        root / "unit_works.parquet", columns=["wid", "year", "unit"]
    )
    filters = [("year", ">=", 2014), ("year", "<=", 2025)]
    versions = {}
    for method in ("m1", "m2"):
        for sample in ("with_conf", "without_conf"):
            versions[method + "-" + sample] = pd.read_parquet(
                root / "models" / method / sample / "work_axes.parquet",
                columns=["wid", "year", "g2"],
                filters=filters,
            )
    report = {}
    for year in YEARS:
        print(year, flush=True)
        meta = roster_for_year(roster[roster.year == year])
        med = pd.read_parquet(root / f"lookup/medical_evidence/{year}.parquet")
        base = original[original.year == year]
        assert set(base.unit) <= set(meta)
        universe, _ = recover(meta, base, med)
        sample_stats = {}
        for variant, data in versions.items():
            subset = data[data.year == year]
            sample = variant.split("-", 1)[1]
            if sample not in sample_stats:
                works = set(subset.wid)
                _, sample_stats[sample] = recover(
                    meta, base[base.wid.isin(works)], med[med.wid.isin(works)]
                )
            report[f"{variant}-{year}"] = frame_for_year(
                public,
                year,
                variant,
                meta,
                universe,
                sample_stats[sample],
                subset[["wid", "g2"]],
            )
    write_json(
        public_out / "provenance.json",
        dict(
            years=list(YEARS),
            minimumAssigned=10,
            mutualNeighbors=10,
            resolution=1,
            seed=SEED,
            fieldSource="대학알리미 학부 공시 해당 연도 원문 대·중·소계열. 동일 캠퍼스·학과명으로 공시한 복수 경로는 모두 보존한다.",
            fieldGrouping="의학·보건은 분석용 통합계열이다. 의학·의학계열 및 자연과학·자연과학계열 등에 공시된 관련 학과가 포함되며, 의과대학 여부는 공시 단과대·의사양성 학과 증거로 따로 판정한다.",
            residual="의과대학까지만 확인된 논문을 캠퍼스별 잔여 노드에 둔다. 동일 논문이 그 의대의 특정 공시 학과에 연결되면 잔여에서 제외한다. 잔여 노드의 공식 학과 분류는 미상이다.",
            medicalScope="원본 연구축에 들어간 논문 안에서 근거가 확인된 소속만 복원했다. 병원 주소 단독, 매칭되지 않은 대학명, 모형에 포함되지 않은 논문은 집계하지 않았다. 한 단위가 의과대학과 다른 단과대에 걸치는 경우 의과대학 전용 필터에서 제외했다.",
            perAuthor="기존 동일 논문 집합에 대해 검증된 연구자 집계만 사용했다. 새로 추가되거나 논문 집합이 바뀐 단위의 1인당 편수는 결측이다.",
            byFrame=report,
        ),
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("public", type=Path)
    args = parser.parse_args()
    main(args.source, args.public)
