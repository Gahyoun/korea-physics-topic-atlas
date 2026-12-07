"""Join audited campus code changes for the trends browser, deduplicating works.

Run separately with the same two directory arguments as export_stemm_atlas.py.
The annual school–department network continues to use the original disclosure codes.
"""
import argparse
import sqlite3
from pathlib import Path

import pandas as pd

from export_stemm_atlas import METHODS, SAMPLES, YEARS, official_spellings, write_json


# The locations in the 2023 and 2024 disclosure records, not 본교/제2캠퍼스
# designations (which swap), establish which codes belong to the same physical campus.
CAMPUSES = {
    "youngsan-yangsan": ("양산", "경남", "양산시", ("0000236", "0003194")),
    "youngsan-haeundae": ("해운대", "부산", "해운대구", ("0000237", "0003193")),
}
CODES = [code for _, _, _, codes in CAMPUSES.values() for code in codes]
SCHOOL = "영산대학교"


# Effective institutional dates are distinct from the last year in which the
# predecessor filed a transitional undergraduate disclosure.
MERGER_HISTORY = {
    "경남과학기술대학교": (
        "2021-03-01", "https://www.gnu.ac.kr/archives/cm/cntnts/cntntsView.do?cntntsId=3998&mi=7470",
    ),
    "국립강릉원주대학교": (
        "2026-03-01", "https://info.gwnu.ac.kr/sites/iphak/index.do",
    ),
}


def transition_counts(source, event):
    """School totals when the closed code and a single successor both report that year."""
    start = event["effectiveYear"]
    end = min(event["disclosureTransitionYear"] - 1, YEARS[-1])
    if end < start or len(event["successorCodes"]) != 1:
        return {}
    codes = set(event["retiredCodes"] + event["successorCodes"])
    base = source / "stemm_1990_2025"
    filters = [("year", ">=", start), ("year", "<=", end)]
    rows = pd.read_parquet(base / "unit_works.parquet", columns=["unit", "wid", "year"], filters=filters)
    rows["code"] = rows.unit.str.extract(r"^registry:(\d+)\|", expand=False)
    linked = rows.loc[rows.code.isin(codes), ["year", "wid", "code"]].drop_duplicates()
    totals = {}
    for method in METHODS:
        for sample in SAMPLES:
            model = base / "models" / method / sample / "work_axes.parquet"
            works = pd.read_parquet(model, columns=["wid", "year", "g2"], filters=filters)
            records = linked.merge(works, on=["year", "wid"], validate="many_to_one")
            totals[f"{method}-{sample}"] = {}
            for year, annual in records.groupby("year"):
                merged = counts(annual, year)
                source_counts = annual.groupby("code").size()
                merged["bySource"] = [dict(code=code, papers=int(n)) for code, n in source_counts.items()]
                merged["duplicatePapers"] = int(source_counts.sum() - merged["papers"])
                totals[f"{method}-{sample}"][str(year)] = merged
    return totals


def school_lifecycle(source):
    db = (source / "names/departments.sqlite").resolve()
    events = []
    with sqlite3.connect(db.as_uri() + "?mode=ro", uri=True) as conn:
        mergers = conn.execute(
            "SELECT absorbed_school, into_school, year FROM school_mergers "
            "WHERE merger_type = 'institution_merger' ORDER BY year, absorbed_school"
        ).fetchall()
        for old_name, new_name, transition in mergers:
            date, link = MERGER_HISTORY[old_name]
            def codes_for(name, year):
                rows = conn.execute(
                    "SELECT DISTINCT printf('%07d', CAST(school_code AS INTEGER)) "
                    "FROM active_departments WHERE school_ko = ? AND year = ? ORDER BY 1",
                    (name, year)
                ).fetchall()
                if not rows:
                    raise ValueError(f"No campus codes for {name} in {year}")
                return [row[0] for row in rows]
            year = int(date[:4])
            events.append(dict(
                predecessor=old_name, successor=new_name, effectiveDate=date,
                effectiveYear=year, disclosureTransitionYear=transition,
                retiredCodes=codes_for(old_name, year - 1),
                successorCodes=codes_for(new_name, year), source=link,
            ))
    for event in events:
        event["annualUnions"] = transition_counts(source, event)
    return {"events": events}


def audit_names(source):
    db = (source / "names/departments.sqlite").resolve()
    with sqlite3.connect(db.as_uri() + "?mode=ro", uri=True) as conn:
        names = pd.read_sql_query(
            """SELECT DISTINCT year,school_code,school_ko,school_en,branch,school_area,dept_area_detail
               FROM active_departments WHERE year BETWEEN ? AND ?
               AND printf('%07d',CAST(school_code AS INTEGER)) IN (?,?,?,?)""",
            conn, params=(YEARS[0], YEARS[-1], *CODES))
    names.school_code = names.school_code.astype(str).str.zfill(7)
    campuses = []
    years = {}
    for key, (location, province, district, codes) in CAMPUSES.items():
        subset = names[names.school_code.isin(codes)]
        if set(subset.school_area.dropna()) != {province}:
            raise ValueError(f"Check changes to the disclosed region of {key}")
        for code in codes:
            details = set(subset.loc[subset.school_code == code, "dept_area_detail"].dropna())
            if {v for v in details if v} != {district}:
                raise ValueError(f"Location evidence for {code} no longer matches {district}")
        history = []
        aliases = {SCHOOL, SCHOOL + "(" + location + ")", location, school_short(location)}
        for year in YEARS:
            source_rows = []
            for code in codes:
                g = subset[(subset.year == year) & (subset.school_code == code)]
                if g.empty:
                    continue
                names_en = official_spellings(g.school_en)
                name = official_spellings(g.school_ko)
                branch = official_spellings(g.branch)
                source_rows.append(dict(code=code, school=name, schoolEn=names_en, branch=branch))
                aliases.update([v for v in (name, names_en, code, str(int(code))) if v])
                if branch:
                    aliases.add(f"{name} {branch}")
                years.setdefault(year, []).append(code)
            if source_rows:
                # 2024 discloses both code eras. Show the named location, while
                # retaining every observed name and code in sourceRows.
                best = source_rows[-1]
                history.append(dict(year=year, school=best["school"], schoolEn=best["schoolEn"],
                                    branch=best["branch"], sourceRows=source_rows))
        latest = history[-1]
        campuses.append(dict(code=key, name=location, school=latest["school"], schoolEn=latest["schoolEn"],
                             branch=latest["branch"], sourceCodes=list(codes), aliases=sorted(aliases),
                             yearNames=history))
    institution = dict(code="youngsan", school=SCHOOL, schoolEn=official_spellings(names.school_en),
                       branch=None, aliases=[SCHOOL,"영산대",*sorted(set(names.school_en.dropna())-{""})],
                       sourceCodes=CODES, campuses=campuses, yearNames=[])
    for year, codes in sorted(years.items()):
        official_en = official_spellings(names.loc[names.year == year, "school_en"])
        institution["yearNames"].append(dict(year=year, school=SCHOOL, schoolEn=official_en,
                                            branch=None, sourceCodes=sorted(set(codes))))
    return institution


def school_short(location):
    return "영산대 " + location


def counts(frame, year):
    works = frame[["wid", "g2"]].drop_duplicates()
    if not works.wid.is_unique:
        raise ValueError("One paper has conflicting research axes")
    axis_n = works.loc[works.g2 > 0].g2.value_counts().sort_index()
    return dict(year=int(year), papers=len(works), assigned=int(axis_n.sum()),
                counts=[[int(axis), int(n)] for axis, n in axis_n.items()])


def build_scope(campus, year_depts, publications, method, sample):
    codes = set(campus["sourceCodes"])
    roster = year_depts[year_depts.school_code.isin(codes)]
    papers = publications[publications.school_code.isin(codes)]
    year_groups = dict(tuple(papers.groupby("year")))
    both_groups = dict(tuple(papers.groupby(["year", "dept_ko"])))
    empty = papers.iloc[:0]
    by_year = [counts(year_groups.get(year, empty), year) for year in sorted(roster.year.unique())]
    departments = {}
    for (dept, year), rows in roster.groupby(["dept_ko", "year"], sort=True):
        spelling = official_spellings(rows.dept_en)
        result = counts(both_groups.get((year, dept), empty), year)
        result["deptEn"] = spelling
        dep = departments.setdefault(dept, dict(dept=dept, annual=[]))
        dep["annual"].append(result)
        dep["deptEn"] = spelling
    return dict(code=campus["code"], method=method, sample=sample, annual=by_year,
                departments=list(departments.values()))


def export(source, out):
    write_json(out / "school-lifecycle.json", school_lifecycle(source))
    institution = audit_names(source)
    reg_dir = source / "stemm_citation_names/data/metric_units.parquet"
    roster = pd.read_parquet(reg_dir, columns=["year", "school_code", "dept_ko", "dept_en"])
    roster.school_code = roster.school_code.astype(str).str.zfill(7)
    roster = roster[roster.year.isin(YEARS) & roster.school_code.isin(CODES)].drop_duplicates()
    by_unit = roster[["school_code", "year", "dept_ko"]].drop_duplicates().copy()
    by_unit["unit"] = "registry:" + by_unit.school_code + "|" + by_unit.dept_ko
    base = source / "stemm_1990_2025"
    raw_links = pd.read_parquet(base / "unit_works.parquet", columns=["unit", "wid", "year"])
    links = raw_links.merge(by_unit, on=["year", "unit"], validate="many_to_one")
    assert links.wid.notna().all()
    for method in METHODS:
        for sample in SAMPLES:
            model = base / "models" / method / sample / "work_axes.parquet"
            works = pd.read_parquet(model, columns=["wid", "year", "g2"], filters=[("wid", "in", list(links.wid.unique()))])
            pubs = links.merge(works, on=["year","wid"], validate="many_to_one")
            for scope in [institution, *institution["campuses"]]:
                data = build_scope(scope, roster, pubs, method, sample)
                write_json(out / "schools" / f"{scope['code']}-{method}-{sample}.json", data)
    write_json(out / "trend-institutions.json", dict(
        institutions=[institution],
        source="대학알리미 연도별 학과 공시의 학교코드, 학교·학과 소재지, 국문·영문 교명",
        note="2023년과 2024년의 학과 소재지로 양산·해운대 소속 코드를 연결했다. 2024년에는 같은 지점의 두 코드가 함께 관측된다.",
        provenance="https://www.academyinfo.go.kr/"))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("source", type=Path)
    p.add_argument("out", type=Path)
    args = p.parse_args()
    export(args.source, args.out)
