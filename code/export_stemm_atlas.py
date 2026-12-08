"""Export anonymous annual aggregates for the public STEMM atlas.

Usage:
    python code/export_stemm_atlas.py PRIVATE_RESEARCH_DIRECTORY docs/citation-waves/stemm-data

The first directory contains stemm_1990_2025 and stemm_citation_names. Publication
IDs are used only to count unique works locally, and never enter the JSON schema.
"""
import argparse
import json
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np
import pandas as pd

YEARS = list(range(2014, 2026))
METHODS = ("m1", "m2")
SAMPLES = ("with_conf", "without_conf")


def write_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(value, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
    temp = path.parent / (path.name + ".part")
    temp.write_text(text + "\n", encoding="utf-8")
    temp.replace(path)


def official_spellings(values):
    # Identically named divisions on one campus can report two English spellings.
    spellings = {str(x).strip() for x in values if pd.notna(x) and str(x).strip()}
    return " / ".join(sorted(spellings)) or None


def prepare_roster(source):
    columns = ["year", "school_code", "school_ko", "school_en", "branch", "dept_ko",
               "dept_en", "stemm_field"]
    frame = pd.read_parquet(source / "stemm_citation_names/data/metric_units.parquet",
                            columns=columns)
    frame = frame.loc[frame.year.isin(YEARS)].copy()
    year_schools = []
    for (year,code), g in frame.groupby(["year","school_code"], sort=True):
        assert g.school_ko.nunique() == 1
        year_schools.append({"year":int(year),"code":code,"school":g.school_ko.iloc[0],
                             "schoolEn":official_spellings(g.school_en), "branch":official_spellings(g.branch)})
    school_index = {}
    for row in year_schools:
        school_index.setdefault(row["code"], []).append(row)
    catalog = []
    for code, history in school_index.items():
        latest = history[-1]
        catalog.append({"code":code, "school":latest["school"], "schoolEn":latest["schoolEn"],
                        "branch":latest["branch"], "yearNames": [
                            {k:v for k,v in row.items() if k!="code"} for row in history]})
    catalog.sort(key=lambda row:(row["school"],row["branch"] or "",row["code"]))

    campuses = {(s["year"],s["code"]):s for s in year_schools}
    units = {}
    for (year, code, dept), group in frame.groupby(["year","school_code","dept_ko"], sort=False):
        key = "registry:"+code+"|"+dept
        school = campuses[(year, code)]
        units[(int(year),key)] = {
            "school":school["school"],"schoolEn":school["schoolEn"],"schoolCode":code,
            "dept":dept,"deptEn":official_spellings(group.dept_en), "branch":school["branch"],
            "field":official_spellings(group.stemm_field)
        }
    return units,catalog,len(frame)


def projection_frame(network, units, year, method, sample):
    root = network / method / sample / "g2" / f"{year}-{year}"
    raw = pd.read_parquet(root / "departments.parquet").reset_index(drop=True)
    b = pd.read_parquet(root / "bipartite.parquet").sort_values(
        ["unit","papers","axis"],ascending=[True,False,True])
    assert set(raw.unit) == {unit for yr,unit in units if yr==year}
    profiles = defaultdict(list)
    for row in b.itertuples(index=False):
        profiles[row.unit].append([int(row.axis),int(row.papers)])
    assert all(sum(count for _,count in profiles[unit])==assigned
               for unit,assigned in zip(raw.unit,raw.assigned))
    nodes = []
    members = defaultdict(list)
    areas = defaultdict(Counter)
    row_id = {}
    for idx,row in enumerate(raw.itertuples(index=False)):
        if not row.eligible:
            continue
        identifier = len(nodes)
        row_id[idx] = identifier
        unit = units[(year,row.unit)]
        community = int(row.national)
        node = dict(id=identifier,**unit,community=community,linked=int(row.linked),
                    assigned=int(row.assigned),axes=profiles[row.unit])
        nodes.append(node)
        if community:
            members[community].append(unit["dept"])
            areas[community].update(dict(node["axes"]))

    # Only publish edges that the national, mutual weighted-kNN graph used.
    edges = pd.read_parquet(root / "community_edges.parquet")
    projection = pd.read_parquet(root / "projection.parquet", columns=["i","j","cosine"])
    edges = edges.loc[edges.scope=="national",["i","j"]].merge(
        projection,on=["i","j"],validate="one_to_one",how="left")
    assert edges.cosine.notna().all() and edges.cosine.gt(0).all()
    published_edges = [[row_id[i],row_id[j],round(float(w),7)]
                       for i,j,w in edges.itertuples(index=False, name=None)]
    connected = {vertex for i,j,_ in published_edges for vertex in (i,j)}
    assert connected == {i for i,n in enumerate(nodes) if n["community"] > 0}
    communities = []
    for cid,names in sorted(members.items()):
        counts = Counter(names)
        maximum = max(counts.values())
        labels = sorted(name for name, count in counts.items() if count==maximum)
        topics = sorted(areas[cid].items(),key=lambda p:(-p[1],p[0]))[:3]
        communities.append({"id":cid,"n":len(names),"labels":labels,"votes":maximum,
                            "axes":[[int(a),int(n)] for a,n in topics]})
    frame = dict(year=year,method=method,sample=sample,registered=len(raw),
                 linked=int(raw.linked.gt(0).sum()), eligible=len(nodes),
                 assignedCommunity=len(connected), schools=int(raw.school_code.nunique()),
                 nodes=nodes,edges=published_edges,communities=communities)
    return frame,raw,profiles


def count_pairs(group):
    return [[int(axis),int(n)] for axis,n in sorted(group.items()) if axis>0]


def export_model(private, out, units, catalog, method, sample, links, abstracts, coverage):
    variant = method+"-"+sample
    model = private / "models" / method / sample
    papers = pd.read_parquet(model/"work_axes.parquet",columns=["wid","year","g2"])
    papers = papers.loc[papers.year.isin(YEARS)].copy()
    assert papers.wid.is_unique
    campus_links = links.merge(papers,on=["wid","year"],validate="many_to_one")
    assert set(campus_links.wid)==set(papers.wid)
    # Retain only one paper per campus, including multi-department authorships.
    campus_links = campus_links[["schoolCode","year","wid","g2"]].drop_duplicates()
    counts = campus_links.groupby(["year","schoolCode","g2"]).size()
    by_campus = {}
    for (year,code), group in counts.groupby(level=[0,1]):
        group = group.droplevel([0,1])
        by_campus[(year,code)] = dict(year=int(year),papers=int(group.sum()),
            assigned=int(group[group.index>0].sum()),counts=count_pairs(group))
    data = {c["code"]:dict(code=c["code"],method=method,sample=sample,annual=[],departments={}) for c in catalog}
    max_school = int(counts[counts.index.get_level_values("g2")>0].max())
    max_department = 0
    max_national = 0
    yearly = []
    model_labels = pd.read_csv(model/"labels.csv").query("model=='g2'").sort_values("axis")
    labels = [{"id":int(r.axis),"label":str(r.label)} for r in model_labels.itertuples()]
    label_ids = {r["id"] for r in labels}
    for year in YEARS:
        p = papers[papers.year==year]
        group = p.g2.value_counts()
        pairs = count_pairs(group)
        assigned = sum(n for _,n in pairs)
        ref = coverage.loc[(sample,method,year)]
        assert (len(p),assigned) == (ref.n,ref.assigned)
        abstract = int(p.wid.isin(abstracts).sum())
        assert abstract == ref.has_abstract
        assert all(axis in label_ids for axis,n in pairs)
        max_national = max(max_national,max((n for _,n in pairs),default=0))
        frame, raw, profiles = projection_frame(private/"networks", units, year, method,sample)
        write_json(out / f"{variant}-{year}.json",frame)
        yearly.append({"year":year,"papers":len(p),"assigned":assigned,"abstract":abstract,
                       "counts":pairs,"registered":frame["registered"],"eligible":frame["eligible"],
                       "connected":frame["assignedCommunity"],"communities":len(frame["communities"]),
                       "edges":len(frame["edges"]),"schools":frame["schools"],
                       "missingDeptEn":sum(n["deptEn"] is None for n in frame["nodes"]),
                       "missingSchoolEn":sum(n["schoolEn"] is None for n in frame["nodes"])})
        for code in sorted(set(raw.school_code)):
            data[code]["annual"].append(by_campus.get((year,code),
                dict(year=year,papers=0,assigned=0,counts=[])))
        for row in raw.itertuples(index=False):
            unit = units[(year,row.unit)]
            dept = unit["dept"]
            target = data[row.school_code]["departments"].setdefault(dept,{"dept":dept,"annual":[]})
            target["deptEn"] = unit["deptEn"]
            profile = profiles[row.unit]
            max_department = max(max_department,profile[0][1] if profile else 0)
            target["annual"].append({"year":year,"papers":int(row.linked),"assigned":int(row.assigned),
                                     "deptEn":unit["deptEn"],"counts":profile})
    for code,school in data.items():
        school["departments"] = [v for k,v in sorted(school["departments"].items())]
        write_json(out / "schools" / f"{code}-{variant}.json",school)
    return {"axes":labels,"annual":yearly,"maxima":{
            "national":max_national,"school":max_school,"department":max_department}}


def main(source, out):
    private = source/"stemm_1990_2025"
    units,catalog,n_registry = prepare_roster(source)
    links = pd.read_parquet(private/"unit_works.parquet",columns=["wid","year","unit"])
    links = links.loc[links.year.isin(YEARS)].copy()
    assert links.unit.str.startswith("registry:").all()
    unit_to_code = {unit:meta["schoolCode"] for (_,unit),meta in units.items()}
    links["schoolCode"] = links.unit.map(unit_to_code)
    assert links.schoolCode.notna().all()
    texts = pd.read_parquet(private/"corpus.parquet",columns=["wid","year","abstract_text"],
                            filters=[("year",">=",YEARS[0]),("year","<=",YEARS[-1])])
    abstracts = set(texts.loc[texts.abstract_text.fillna("").str.strip().ne(""),"wid"])
    del texts
    coverage = pd.read_csv(private/"comparison/annual_coverage.csv").set_index(["version","method","year"])
    write_json(out/"schools.json",catalog)
    manifest = {
        "years":YEARS,"models":{},"registeredDepartmentYears":len(units),
        "registryRows":n_registry,"campuses":len(catalog),"minAssigned":10,
        "nationalK":10, "resolution":2,
        "nameSource":{"ko":"대학알리미 해당 연도 학부 공시","en":"대학알리미 해당 연도 공시 영문명",
                      "url":"https://www.academyinfo.go.kr/","missing":None},
    }
    for method in METHODS:
        for sample in SAMPLES:
            key=method+"-"+sample
            manifest["models"][key] = export_model(private,out,units,catalog,method,sample,
                                                      links,abstracts,coverage)
            print(key,manifest["models"][key]["maxima"],flush=True)
    write_json(out/"manifest.json",manifest)
    from export_node_sizes import apply_sizes
    apply_sizes(private/"author_rates/annual.parquet",out)
    from export_trend_institutions import export as export_trend_institutions
    export_trend_institutions(source, out)
    from export_wave_fields import export as export_wave_fields
    export_wave_fields(source, out)
    print(f"{len(units):,} registered department-years · {len(catalog)} campuses · {len(list(out.rglob('*.json')))} files")


if __name__ == "__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("private_research_root",type=Path)
    parser.add_argument("public_data",type=Path)
    args=parser.parse_args()
    main(args.private_research_root,args.public_data)
