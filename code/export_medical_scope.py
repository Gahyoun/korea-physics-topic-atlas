"""Export matched medical-college affiliations and observed source types for the Galaxy.

The private cache holds work-level audit trails. Public output contains bibliographic
work IDs and school/unit labels only. Rerun with --refresh-addresses when changing
the address corpus, roster or medical affiliation rules.
"""
import argparse
import hashlib
import html
import json
import re
import sqlite3
import unicodedata
import zlib
from collections import Counter, defaultdict
from pathlib import Path

import duckdb
import orjson
import pyarrow as pa
import pyarrow.parquet as pq

YEARS = range(2014, 2026)
COLLEGE_ONLY = "의과대학 (단과대만 확인)"
COLLEGE_TEXT = r"(?<![한수치])의과대학|(?<![한수치])의학전문대학원|(?<![가-힣])의대(?![가-힣])|(?<=대학교)의대(?![가-힣])|\b(?:college|school|faculty)\s+of\s+medicine\b|\bmedical\s+(?:college|school)\b"
COLLEGE = re.compile(COLLEGE_TEXT, re.I)
FOREIGN_MED = re.compile(
    r"(?:dental|veterinary|oriental|traditional|chinese|korean medicine)\s+(?:medical\s+)?$",
    re.I,
)
OFFICIAL = re.compile(
    r"^(?:의과대학|원주의과대학|의대|의학전문대학원|college of medicine|school of medicine|medical school|medical college)$",
    re.I,
)
CORE = re.compile(r"^(?:의학과|의예과|의학부|의학전공)(?:\([^)]*\))?$")
UNSPECIFIED = {"", "단과대구분없음", "미분류", "미상"}
OTHER_MED = re.compile(r"간호|치의|치위생|한의|수의|약학|의용|의료공학|의생명|작업치료|병리|구조학")
CITIES = {
    "원주": "wonju",
    "미래": "mirae",
    "서울": "seoul",
    "부산": "busan",
    "김해": "gimhae",
    "대구": "daegu",
    "대전": "daejeon",
    "인천": "incheon",
    "광주": "gwangju",
    "춘천": "chuncheon",
    "천안": "cheonan",
    "강릉": "gangneung",
    "양산": "yangsan",
    "아산": "asan",
    "경주": "gyeongju",
}
HOSPITAL_SUFFIX = re.compile(
    r"^\s*(?:hospital\b|medical cent(?:er|re)\b|(?:부속|부설)?병원)", re.I
)
STOP = re.compile(r"[;|\n]|<br\s*/?>", re.I)
NEAR = re.compile(
    r"^[\s,.:()\-/]*(?:(?:the|of|at|and|graduate|wonju|mirae|seoul|원주|미래|서울)[\s,.:()\-/]*){0,3}$"
)
SCHEMA = pa.schema(
    [
        ("wid", pa.string()),
        ("year", pa.int32()),
        ("code", pa.string()),
        ("dept", pa.string()),
        ("evidence", pa.string()),
        ("source_ref", pa.string()),
    ]
)


def norm(s):
    return re.sub(
        r"\s+",
        " ",
        re.sub(
            r"\buniv\.?\b",
            "university",
            unicodedata.normalize("NFKC", html.unescape(s or "")).lower(),
        ),
    ).strip()


def family(k):
    return re.sub(r"\([^)]*\)", "", k or "").replace(" ", "")


class CollegeIndex:
    def __init__(self, regs, areas):
        self.records = {}
        self.names = defaultdict(set)
        self.codes = defaultdict(set)
        self.terms = defaultdict(set)
        for r in regs:
            k = r["record_id"]
            y = int(r["year"])
            code = r["school_code"]
            dept = r["dept_ko"]
            col = (r["college_name"] or "").strip()
            d = re.sub(r"\s+", "", dept)
            ok = bool(OFFICIAL.fullmatch(col))
            if ok:
                reason = (
                    "official_college_other_program"
                    if OTHER_MED.search(d)
                    else "official_college"
                )
            elif CORE.fullmatch(d) and col in UNSPECIFIED:
                reason = "physician_degree_unspecified_college"
            else:
                reason = None
            self.records[y, k] = (code, dept, reason)
            parent = family(r["canonical_school"])
            if ok:
                self.codes[y, parent].add(code)
            for n in (r["school_en"], r["school_ko"], r["canonical_school"]):
                if not n:
                    continue
                n = norm(n)
                for v in (
                    n,
                    re.sub(r"\s*\([^()]*\)\s*", "", n),
                    re.sub(r"\s+(?:mirae|wonju) campus$", "", n),
                    re.sub(r"^the\s+", "", n),
                ):
                    if len(v) > 3:
                        self.names[y, parent].add(v)
            if not ok:
                continue
            for txt in (r["school_ko"] or "", col):
                for a, b in CITIES.items():
                    if a in txt and a != "서울":
                        self.terms[y, code].update([a, b])
        for y, code, area, area_detail in areas:
            for a, b in CITIES.items():
                if (area or "") == a or a in (area_detail or ""):
                    self.terms[y, code].update([a, b])
        self.cache = {}
        self.scanners = {}
        for y in YEARS:
            aliases = defaultdict(set)
            for (yr, parent), vals in self.names.items():
                if y == yr:
                    for v in vals:
                        aliases[v].add(parent)
            expr = "|".join(
                re.escape(v) for v in sorted(aliases, key=lambda v: (-len(v), v))
            )
            self.scanners[y] = (
                re.compile(r"(?<![a-z])(?:" + expr + r")(?![a-z])"),
                aliases,
            )

    def locate(self, y, raw, hint=""):
        key = (y, raw, hint)
        if key in self.cache:
            return self.cache[key]
        if not COLLEGE.search(raw):
            return None
        chosen = set()
        school_rx, mapping = self.scanners[y]
        named_parents = set()
        for match in school_rx.finditer(norm(raw)):
            named_parents.update(mapping[match.group()])
        if len(named_parents) != 1:
            self.cache[key] = None
            return None
        for piece in STOP.split(raw):
            s = norm(piece)
            for college in COLLEGE.finditer(s):
                if FOREIGN_MED.search(s[: college.start()]) or HOSPITAL_SUFFIX.match(
                    s[college.end() :]
                ):
                    continue
                # The college and its named parent must be adjacent organizational
                # components, on the same author's address, in either word order.
                for school in school_rx.finditer(s):
                    if school.end() <= college.start():
                        gap = s[school.end() : college.start()]
                    elif college.end() <= school.start():
                        gap = s[college.end() : school.start()]
                    else:
                        continue
                    if not NEAR.fullmatch(gap):
                        continue
                    parents = mapping[school.group()]
                    if len(parents) != 1:
                        continue
                    parent = next(iter(parents))
                    if hint and family(hint) != parent:
                        continue
                    codes = self.codes[y, parent]
                    if len(codes) == 1:
                        chosen.update(codes)
                    else:
                        hits = {
                            code
                            for code in codes
                            if any(term in s for term in self.terms[y, code])
                        }
                        if len(hits) == 1:
                            chosen.update(hits)
        found = next(iter(chosen)) if len(chosen) == 1 else None
        self.cache[key] = found
        return found


def atomic(path, obj):
    temp = path.with_suffix(path.suffix + ".part")
    temp.write_text(json.dumps(obj, ensure_ascii=False, separators=(",", ":")) + "\n")
    temp.replace(path)


def collect(source, cache, year, candidates, index, con):
    cache.mkdir(parents=True, exist_ok=True)
    rows = set()
    con.register("eligible", pa.table({"wid": list(candidates)}))
    for wid, rid, y, how in con.execute(
        """select p.wid,p.record_id,p.year,p.evidence from raw_links p semi join eligible using(wid) where p.year=? group by all""",
        [year],
    ).fetchall():
        if (y, rid) not in index.records:
            continue
        code, dept, basis = index.records[y, rid]
        if basis:
            rows.add((wid, year, code, dept, basis + "|" + how, "record:" + str(rid)))
    # The national bridge preserves the author index on each address. A positive
    # is tied to the work through that exact address, never to all of its authors.
    raw = con.execute(
        r"""select distinct b.wid,a.raw,a.school,a.addr from nat.addresses a join nat.bridge b using(addr)
      semi join eligible e using(wid) where a.year=? and a.parent_basis='raw_school'
      and regexp_matches(lower(a.raw),'의과대학|의학전문대학원|의대|(?:school|college|faculty)\s+of\s+medicine|medical\s+(?:college|school)')""",
        [year],
    ).fetchall()
    misses = 0
    for wid, address, parent, addr in raw:
        code = index.locate(year, address, parent)
        if code:
            rows.add(
                (
                    wid,
                    year,
                    code,
                    COLLEGE_ONLY,
                    "same_byline_college_and_university_national",
                    "address:" + str(addr),
                )
            )
        else:
            misses += 1
    pages = (
        source
        / "stemm_history_1990_2025/sources/openalex_conference"
        / f"{year}.sqlite"
    )
    with sqlite3.connect(pages.resolve().as_uri() + "?mode=ro", uri=True) as d:
        used = set()
        for payload, digest in d.execute("select body_zlib,sha256_zlib from page"):
            assert hashlib.sha256(payload).hexdigest() == digest

            for work in orjson.loads(zlib.decompress(payload))["results"]:
                wid = work["id"].rsplit("/", 1)[-1]
                if (
                    wid not in candidates
                    or wid in used
                    or work.get("is_retracted")
                    or work["publication_year"] != year
                ):
                    continue
                used.add(wid)
                for idx, author in enumerate(work.get("authorships") or []):
                    addresses = {
                        a.get("raw_affiliation_string")
                        for a in author.get("affiliations") or []
                    }
                    addresses.update(author.get("raw_affiliation_strings") or [])
                    for address in addresses:
                        if not address:
                            continue
                        code = index.locate(year, address)
                        if code:
                            rows.add(
                                (
                                    wid,
                                    year,
                                    code,
                                    COLLEGE_ONLY,
                                    "same_byline_college_and_university_conference",
                                    f"seat:{idx}:address:"
                                    + hashlib.sha256(address.encode()).hexdigest()[:24],
                                )
                            )
    dest = cache / f"{year}.parquet"
    temp = dest.with_suffix(".part")
    table = pa.Table.from_pylist(
        [dict(zip(SCHEMA.names, r)) for r in sorted(rows)], schema=SCHEMA
    )
    pq.write_table(table, temp, compression="zstd")
    temp.replace(dest)
    atomic(
        cache / f"{year}.json",
        {
            "rawNationalPairs": len(raw),
            "unresolvedNationalAddressPairs": misses,
            "positiveEvidenceRows": len(rows),
            "counts": dict(Counter(r[4] for r in rows)),
        },
    )
    con.unregister("eligible")


def main(source, out, refresh):
    cache = source / "stemm_1990_2025/lookup/medical_evidence"
    reg = source / "stemm_citation_names/data/metric_units.parquet"
    links = source / "stemm_citation_names/data/paper_units.parquet"
    con = duckdb.connect()
    con.execute("set threads=3")
    con.read_parquet(str(links)).create_view("standard")
    con.read_parquet(
        str(source / "stemm_1990_2025/conference_affiliations/*.parquet")
    ).create_view("conference")
    con.execute(
        """create temp view raw_links as select wid,year,record_id,evidence from standard union all select wid,year,record_id,evidence from conference where year>=2014"""
    )
    con.execute(
        "attach ? as nat (read_only)", [str(source / "national/national.duckdb")]
    )
    regs = pq.read_table(
        reg,
        columns=[
            "record_id",
            "year",
            "school_code",
            "school_ko",
            "school_en",
            "canonical_school",
            "dept_ko",
            "college_name",
        ],
    ).to_pylist()
    with sqlite3.connect(
        (source / "names/departments.sqlite").resolve().as_uri() + "?mode=ro", uri=True
    ) as n:
        areas = n.execute(
            "select distinct year,school_code,dept_area,dept_area_detail from active_departments where college_name in ('의과대학','원주의과대학','의대','의학전문대학원')"
        ).fetchall()
    index = CollegeIndex(regs, areas)
    bib = source / "stemm_1990_2025/lookup/galaxy_bibliography.parquet"
    meta = {
        r["wid"]: r
        for r in pq.read_table(
            bib, columns=["wid", "year", "source_type", "is_conference"]
        ).to_pylist()
    }
    # Cached conference flags intentionally retain the historical inclusion decision
    # when OpenAlex's current primary source is a journal in proceedings issues.
    flags = con.execute(
        "select wid,source_type,is_conference,exclude_abstract from read_parquet(?) where year between 2014 and 2025",
        [str(source / "stemm_1990_2025/conference_flags.parquet")],
    ).fetchall()
    flags = {wid: (venue, conf, abstract) for wid, venue, conf, abstract in flags}
    annual = []
    all_wids = set()
    for y in YEARS:
        g = json.loads((out / f"with_conf-{y}.json").read_text())
        ids = {p[0] for p in g["papers"]}
        assert len(ids) == g["total"] == len(g["papers"])
        assert not all_wids.intersection(ids)
        all_wids.update(ids)
        if refresh or not (cache / f"{y}.parquet").exists():
            collect(source, cache, y, ids, index, con)
        aff = defaultdict(lambda: defaultdict(set))
        for r in pq.read_table(cache / f"{y}.parquet").to_pylist():
            assert r["wid"] in ids
            aff[r["wid"]][r["code"]].add(r["dept"])
        by_w = {}
        units = set()
        record = Counter()
        med = Counter()
        valid_college = set()
        valid_dept = set()
        campuses = set()
        for w in aff:
            for code, dep in aff[w].items():
                if COLLEGE_ONLY in dep:
                    valid_college.add(w)
                full = dep - {COLLEGE_ONLY}
                if full:
                    valid_dept.add(w)
                final = full or dep
                by_w.setdefault(w, []).extend((code, d) for d in final)
                campuses.add(code)
                units.update((code, d) for d in final)
        units = sorted(units)
        ix = {unit: i for i, unit in enumerate(units)}
        paper = {}
        for w in sorted(ids):
            row = meta[w]
            assert row["year"] == y
            f = flags.get(w, (None, False, False))
            assert not f[2]
            typ = (row["source_type"] or f[0] or "").casefold()
            kind = (
                "conference"
                if f[1] or row["is_conference"] or typ == "conference"
                else "journal"
                if typ == "journal"
                else "other"
                if typ
                else "unknown"
            )
            assigned = sorted(ix[unit] for unit in by_w.get(w, []))
            paper[w] = [kind, *assigned]
            record[kind] += 1
            if assigned:
                med[kind] += 1
        plotted = sum(
            bool(by_w.get(p[0])) and p[2] is not None and p[3] is not None
            for p in g["papers"]
        )
        stats = {
            "year": y,
            "total": len(aff),
            **{k: med[k] for k in ("journal", "conference", "other", "unknown")},
            "campuses": len(campuses),
            "nPlotted": plotted,
            "departmentEvidence": len(valid_dept),
            "collegeEvidence": len(valid_college),
            "bothEvidence": len(valid_dept & valid_college),
            "collegeOnly": len(valid_college - valid_dept),
        }
        assert stats["total"] == sum(med.values()) == len(valid_dept | valid_college)
        annual.append(stats)
        atomic(
            out / f"scopes-{y}.json",
            {
                "year": y,
                "units": units,
                "papers": paper,
                "counts": {"sample": dict(record), "medicine": stats},
            },
        )
        print(y, stats, flush=True)
    assert set(meta) == all_wids
    atomic(
        out / "medicine-annual.json",
        {
            "annual": annual,
            "rule": "같은 해 대학알리미 의과대학의 공시 학과 또는 논문 저자 본인 주소에 대학명과 의과대학명이 함께 확인된 고유 논문을 센다. 기존 이공의약 논문 표본과의 교집합이다.",
        },
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("source", type=Path, help="Restricted research_alignment directory")
    p.add_argument(
        "out", type=Path, help="Public Galaxy directory with annual with_conf frames"
    )
    p.add_argument("--refresh-addresses", action="store_true")
    args = p.parse_args()
    main(args.source, args.out, args.refresh_addresses)
