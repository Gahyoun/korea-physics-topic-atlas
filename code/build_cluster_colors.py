"""Build stable screen colors for the atlas from its public partitions."""
import argparse
import colorsys
import csv
import gzip
import hashlib
import io
import json
import re
from collections import defaultdict
from pathlib import Path


# Screen approximations of Colors of the Year, arranged in contrasting hues.
# https://www.pantone.com/color-of-the-year
ANCHORS = (
    "0F4C81",  # Classic Blue
    "DD4124",  # Tangerine Tango
    "45B5AA",  # Turquoise
    "B163A3",  # Radiant Orchid
    "F0C05A",  # Mimosa
    "5F4B8B",  # Ultra Violet
    "88B04B",  # Greenery
    "BB2649",  # Viva Magenta
    "53B0AE",  # Blue Turquoise
    "C3447A",  # Fuchsia Rose
    "FA7268",  # Living Coral
    "6667AB",  # Very Peri
)
EMERALD = "009b77"
NEUTRAL = "87919e"
STATISTICAL = re.compile(
    r"statistical physics|statistical mechanics|percolation|통계물리", re.I
)


def digest(text):
    return hashlib.sha256(text.encode()).digest()


def signature(parts):
    return hashlib.sha256(
        json.dumps(sorted(parts), ensure_ascii=False, separators=(",", ":")).encode()
    ).hexdigest()


def hls(code):
    return colorsys.rgb_to_hls(*(int(code[i : i + 2], 16) / 255 for i in (0, 2, 4)))


class Colors:
    def __init__(self):
        self.assigned = {}
        self.used = {NEUTRAL, EMERALD}
        self.rows = []

    def assign(self, identity, scope, index, green=False):
        if identity in self.assigned:
            return self.assigned[identity]
        # Vary hue families between independent fits. Spread successive IDs over
        # contrasting anchors before generating more shades of any one hue.
        h, l, s = hls(
            EMERALD if green else ANCHORS[(index + digest(scope)[0]) % len(ANCHORS)]
        )
        attempt = 0
        while True:
            seed = digest(f"{identity}/{attempt}")
            hue = (h + (seed[0] / 255 - 0.5) * (0.035 if green else 0.075)) % 1
            light = min(0.66, max(0.26, l + (seed[1] / 255 - 0.5) * 0.28))
            saturation = min(0.93, max(0.45, s + (seed[2] / 255 - 0.5) * 0.30))
            rgb = colorsys.hls_to_rgb(hue, light, saturation)
            color = "".join(f"{round(c*255):02x}" for c in rgb)
            if color not in self.used:
                break
            attempt += 1
        self.used.add(color)
        self.assigned[identity] = color
        return color

    def strip(self, scope, identities, labels=None):
        # Six characters per numeric ID permit indexed lookup without parsing a
        # large object in the canvas render loop. Blanks represent unused slots.
        strip = ["      "] * (max(identities, default=-1) + 1)
        for i, identity in sorted(identities.items()):
            label = (labels or {}).get(i, "")
            color = self.assign(identity, scope, i, bool(STATISTICAL.search(label)))
            strip[i] = color
            self.rows.append((scope, i, label, "#" + color))
        return "".join(strip)


def read(path):
    return json.loads(path.read_bytes())


def build(data, landscape_dir=None):
    registry = Colors()
    fixed, network, landscape, annual, medical = {}, {}, {}, {}, {}
    models = read(data / "manifest.json")["models"]
    for model, record in sorted(models.items()):
        scope = "axis/" + model
        labels = {a["id"]: a["label"] for a in record["axes"]}
        fixed[model] = registry.strip(
            scope, {i: f"{scope}/{i}" for i in labels}, labels
        )

    lineages = {
        (campus, name): path[-1][2]
        for campus, paths in read(data / "department-lineages.json")["campuses"].items()
        for path in paths
        for _, _, name in path
    }

    def dept_strip(scope, model, nodes, ids, first):
        members = defaultdict(list)
        for node, group in zip(nodes, ids, strict=True):
            if group >= first:
                campus, name = node["schoolCode"], node["dept"]
                level = node.get("unitLevel", "department")
                if level == "department":
                    name = lineages.get((campus, name), name)
                members[group].append((campus, name, level))
        return registry.strip(
            scope,
            {
                i: f"department/{model}/{signature(group)}"
                for i, group in members.items()
            },
        )

    for file in sorted((data / "networks").glob("m*-????.json")):
        frame = read(file)
        model = f"{frame['method']}-{frame['sample']}"
        nodes = frame["nodes"]
        network[file.stem] = dept_strip(
            "network/" + file.stem, model, nodes, [n["community"] for n in nodes], 1
        )
    files = sorted((landscape_dir or data / "landscapes").glob("*.json"))
    if not files:
        raise ValueError("Annual department landscape partitions are required.")
    for file in files:
        fit = read(file)
        model = f"{fit['method']}-{fit['sample']}"
        frame = read(data / f"{model}-{fit['year']}.json")
        nodes = frame["nodes"]
        if isinstance(fit.get("sourceNodes"), list):
            nodes = [nodes[i] for i in fit["sourceNodes"]]
        partitions = {}
        for part in (
            fit["stable"]
            + fit["reference"]
            + fit["paperReference"]
            + ([fit["optimal"]] if fit.get("optimal") else [])
        ):
            gamma = part["gamma"]
            membership = part["membership"]
            if gamma in partitions and partitions[gamma] != membership:
                raise ValueError(f"Conflicting partitions at {file.stem} {gamma}")
            partitions[gamma] = membership
        for gamma, membership in sorted(partitions.items()):
            key = f"{fit['scope']}/{model}-{fit['year']}/{gamma:g}"
            landscape[key] = dept_strip("landscape/" + key, model, nodes, membership, 0)

    for row in read(data / "paper-communities.json")["rows"]:
        frame = f"{row['method']}-{row['sample']}-{row['year']}"
        columns = {
            "baseline": "gamma1",
            "selected": "selected_cluster",
            "equal": "uniform_gamma1",
        }
        fits = {k: defaultdict(list) for k in columns if row.get(k) is not None}
        with gzip.open(
            data / "paper-communities" / f"{frame}.csv.gz", "rt", newline=""
        ) as f:
            for paper in csv.DictReader(f):
                for variant, groups in fits.items():
                    i = int(paper[columns[variant]] or 0)
                    if i > 0:
                        groups[i].append(paper["wid"])
        for variant, groups in fits.items():
            assert (
                len(groups) == row[variant]["communities"]
                and sum(map(len, groups.values())) == row[variant]["assigned"]
            )
            key = f"{frame}/{variant}"
            identities = {
                i: f"paper/{frame}/{signature(papers)}" for i, papers in groups.items()
            }
            annual[key] = [
                registry.strip("annual/" + key, identities),
                [len(groups.get(i, ())) for i in range(max(groups, default=0) + 1)],
            ]

    for version in read(data / "galaxy/medicine-clusters.json")["versions"]:
        scope = "medicine/" + version["id"]
        clusters = version["heatmap"]["clusters"]
        indexed = {int(code[1:]): code for code in clusters}
        assert len(indexed) == len(clusters) == version["communities"]
        medical[version["id"]] = registry.strip(
            scope, {i: f"{scope}/{code}" for i, code in indexed.items()}, indexed
        )

    output = data / "cluster-colors"
    output.mkdir(exist_ok=True)
    for name, book in [
        ("axes", fixed),
        ("network", network),
        ("landscape", landscape),
        ("annual", annual),
        ("medicine", medical),
    ]:
        entries = [
            json.dumps(k) + ":" + json.dumps(v, separators=(",", ":"))
            for k, v in sorted(book.items())
        ]
        (output / (name + ".js")).write_text(
            "// Generated by code/build_cluster_colors.py\nexport default {\n"
            + ",\n".join(entries)
            + "\n};\n"
        )
    with (output / "cluster-colors.csv.gz").open("wb") as raw:
        with gzip.GzipFile(filename="", mode="wb", fileobj=raw, mtime=0) as archive:
            with io.TextIOWrapper(archive, encoding="utf-8", newline="") as f:
                writer = csv.writer(f, lineterminator="\n")
                writer.writerow(["partition", "cluster_id", "label", "hex"])
                writer.writerows(registry.rows)
    print(
        f"{len(registry.rows):,} entries, {len(registry.assigned):,} distinct identities and colors"
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "data",
        type=Path,
        nargs="?",
        default=Path(__file__).resolve().parents[1] / "docs/citation-waves/stemm-data",
    )
    parser.add_argument(
        "--landscapes",
        type=Path,
        help="Directory of frozen landscape partitions, if stored separately",
    )
    args = parser.parse_args()
    build(args.data, args.landscapes)
