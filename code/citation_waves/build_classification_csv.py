"""Export paper-level citation evidence and the nonoverlapping journal cross-tabulation.

python code/citation_waves/build_classification_csv.py --research-root /path/to/research_alignment
Requires PyArrow and the sources used to build journal-map.json. See docs/citation-waves/data/classification-guide.md.
"""
import argparse
import csv
import json
from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import quote

from build_journal_map import read_topics
from build_paper_index import SITE, doi, records, text_or_none, unique_by_work


EVIDENCE = ["n_references", "n_neighbors", "n_community_neighbors", "in_strength", "support",
            "core_score", "core_rank", "core"]
MAPPING = ["citation_cluster", "citation_cluster_label", "kps_primary_id", "kps_primary_label",
           "kps_secondary_ids", "kps_secondary_labels", "kps_fit", "kps_mapping_rationale_ko"]
TOPIC_INFO = ["id", "label", "subfield_id", "subfield_label", "field_id", "field_label",
              "domain_id", "domain_label"]
WORK_FIELDS = ["openalex_work_id", "openalex_work_url", "publication_year", "title", "doi", "doi_url",
               "journal_id", "journal_title", "openalex_primary_source_id", "journal_match_basis",
               "citation_role", "citation_status", "citation_decision_ko", *EVIDENCE, *MAPPING,
               "openalex_primary_topic_id", "openalex_primary_topic_label", "openalex_additional_topic_ids",
               "openalex_additional_topic_labels",
               "additional_zero_score_count", "additional_absent_score_count"]
GROUP_FIELDS = ["journal_id", "journal_title", "openalex_source_ids", "journal_issn_l",
                "journal_issns", *MAPPING, *["openalex_primary_topic_" + k for k in TOPIC_INFO],
                *["openalex_additional_topic_" + k + "s" for k in TOPIC_INFO], "work_count"]

STATUS = {
    "no_references": "OpenAlex에 수록된 자기 자신 제외 고유 참고문헌 0개",
    "few_references": "OpenAlex에 수록된 자기 자신 제외 고유 참고문헌 1~2개",
    "few_neighbors": "공유 참고문헌·가중 코사인 기준을 통과한 이웃 2편 미만",
    "small_community": "Leiden 후보 군집이 배정 점검 전 또는 후 학습 논문 30편 미만",
    "few_community_neighbors": "전체 이웃 중 후보 군집의 이웃 2편 미만",
    "low_support": "전체 이웃 연결 가중치 중 후보 군집 점유율 0.35 미만",
    "no_classified_neighbors": "고정 학습 군집으로 배정된 이웃이 없어 투영 보류",
}
ASSIGNED = {
    "train": "참고문헌 공유 그래프의 가중 Leiden 군집, 이웃 수·가중 지지율·군집 크기 기준 충족",
    "projection": "고정 학습 군집 중 이웃 가중치 합이 최대인 군집, 이웃 수·가중 지지율 기준 충족",
}


def array(values):
    return json.dumps(list(values), ensure_ascii=False, separators=(",", ":"))


def mapping_rows(groups, labels):
    divisions = {group["id"]: group["label"] for group in groups}
    lookup = {"missing": {"citation_cluster": "missing", "citation_cluster_label": "분류 유보",
                          "kps_secondary_ids": "[]", "kps_secondary_labels": "[]"}}
    for group in groups:
        for item in group["assignments"]:
            cluster = item["cluster"]
            assert cluster in labels and cluster not in lookup
            lookup[cluster] = {
                "citation_cluster": cluster,
                "citation_cluster_label": labels[cluster],
                "kps_primary_id": group["id"],
                "kps_primary_label": group["label"],
                "kps_secondary_ids": array(item["secondary"]),
                "kps_secondary_labels": array(divisions[s] for s in item["secondary"]),
                "kps_fit": item["fit"],
                "kps_mapping_rationale_ko": item["rationale"],
            }
    assert lookup.keys() == labels.keys() | {"missing"}
    return lookup


def topic_lookup(mapping):
    topics = {}
    for identifier, item in mapping["topics"].items():
        record = {"id": identifier, "label": item["label"]}
        for level in ["subfield", "field", "domain"]:
            key = item[level]
            record[level + "_id"] = key
            record[level + "_label"] = mapping[level + "s"][key]
        topics[identifier] = record
    return topics


def writer(path, columns, rows):
    with path.open("w", encoding="utf-8-sig", newline="") as out:
        stream = csv.DictWriter(out, fieldnames=columns, lineterminator="\n")
        stream.writeheader()
        stream.writerows(rows)


def group_records(mapping, crosswalk):
    venues = {j["id"]: j for j in mapping["journals"]}
    topics = topic_lookup(mapping)
    for jid, cluster, primary, other, n in mapping["groups"]:
        venue = venues[jid]
        source = topics[primary] if primary else {}
        out = dict(journal_id=jid, journal_title=venue["title"] if jid != "missing" else None,
                   openalex_source_ids=array(venue["source_ids"]), journal_issn_l=array(venue["issn_l"]),
                   journal_issns=array(venue["issns"]), work_count=n, **crosswalk[cluster])
        for key in TOPIC_INFO:
            out["openalex_primary_topic_" + key] = source.get(key)
            out["openalex_additional_topic_" + key + "s"] = array(topics[t][key] for t in other)
        yield out


def paper_records(atlas, research, crosswalk, topics):
    assignments = records(atlas / "citation_waves/assignments.parquet",
                          ["wid", "year", "cluster", "role", "status", *EVIDENCE])
    years = {a["wid"]: a["year"] for a in assignments}
    assert len(assignments) == len(years)
    wanted = set(years)
    work_topics = read_topics(research / "national/pages", years)
    titles = unique_by_work(atlas / "text.parquet", ["wid", "title", "doi", "year"], wanted)
    journals = unique_by_work(atlas / "journal_trends/work_journals.parquet",
                              ["wid", "year", "journal_key", "journal_title", "journal_basis",
                               "source_id", "doi"], wanted)
    for a in sorted(assignments, key=lambda a: (a["year"], a["wid"])):
        wid, year = a["wid"], a["year"]
        title, journal = titles[wid], journals[wid]
        assert title["year"] == journal["year"] == year
        primary, additional, zero, no_score = work_topics[wid]
        cluster, role, status = a["cluster"] or "missing", a["role"], a["status"]
        assert (cluster == "missing") == (status != "assigned")
        identifiers = {i for i in (doi(title["doi"]), doi(journal["doi"])) if i}
        assert len(identifiers) <= 1
        identifier = next(iter(identifiers), None)
        yield dict(openalex_work_id=wid, openalex_work_url="https://openalex.org/" + wid,
                   publication_year=year, title=text_or_none(title["title"]), doi=identifier,
                   doi_url="https://doi.org/" + quote(identifier, safe="/") if identifier else None,
                   journal_id=journal["journal_key"] or "missing", journal_title=journal["journal_title"],
                   openalex_primary_source_id=journal["source_id"], journal_match_basis=journal["journal_basis"],
                   citation_role=role, citation_status=status,
                   citation_decision_ko=ASSIGNED[role] if status == "assigned" else STATUS[status],
                   **{key: a[key] for key in EVIDENCE}, **crosswalk[cluster],
                   openalex_primary_topic_id=primary[0],
                   openalex_primary_topic_label=topics[primary[0]]["label"] if primary[0] else None,
                   openalex_additional_topic_ids=array(additional),
                   openalex_additional_topic_labels=array(topics[t]["label"] for t in additional),
                   additional_zero_score_count=zero, additional_absent_score_count=no_score)


def verify_export(path, is_group):
    counts, ids = Counter(), set()
    with path.open(encoding="utf-8-sig", newline="") as source:
        for row in csv.DictReader(source):
            key = (row["journal_id"], row["citation_cluster"], row["openalex_primary_topic_id"] or None,
                   tuple(json.loads(row["openalex_additional_topic_ids"])))
            if is_group:
                assert key not in counts
                counts[key] = int(row["work_count"])
            else:
                assert row["openalex_work_id"] not in ids
                ids.add(row["openalex_work_id"])
                counts[key] += 1
    return counts


def build(research, site):
    atlas = research / "stemm_2014_2026/review_2026/physics_atlas"
    data = site / "data"
    data.mkdir(parents=True, exist_ok=True)
    mapping = json.loads((site / "journal-map.json").read_bytes())
    groups = json.loads((site / "kps-fields.json").read_bytes())
    labels = {c["id"]: c["label"] for c in json.loads((site / "labels.json").read_bytes())}
    crosswalk = mapping_rows(groups, labels)
    actual = {(j, c, primary, tuple(other)): n for j, c, primary, other, n in mapping["groups"]}
    assert sum(actual.values()) == mapping["meta"]["works"]
    with TemporaryDirectory(dir=data) as temporary:
        works = Path(temporary) / "paper-classification.csv"
        groups_csv = Path(temporary) / "journal-classification.csv"
        writer(works, WORK_FIELDS, paper_records(atlas, research, crosswalk, mapping["topics"]))
        writer(groups_csv, GROUP_FIELDS, group_records(mapping, crosswalk))
        assert verify_export(works, False) == verify_export(groups_csv, True) == actual
        for f in [works, groups_csv]:
            assert f.stat().st_size < 100_000_000
            print(f.name, f.stat().st_size, flush=True)
            f.replace(data / f.name)
    print(f"{sum(actual.values()):,} unique works, {len(actual):,} journal combinations", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--research-root", type=Path, required=True)
    parser.add_argument("--site", type=Path, default=SITE)
    args = parser.parse_args()
    build(args.research_root, args.site)
