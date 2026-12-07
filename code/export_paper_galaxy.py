"""Make comparable annual paper maps from the saved bibliographic coupling graph.

Layouts are fitted independently per conference policy to its entire 1990–2025
graph. No paper, edge or location is inferred from its title, institution or year.
"""
from argparse import ArgumentParser
from pathlib import Path
from hashlib import sha256
import json

import numpy as np
import pandas as pd
from scipy import sparse, linalg
from scipy.sparse.csgraph import connected_components, shortest_path


def save(path, value):
    raw = json.dumps(
        value, ensure_ascii=False, separators=(",", ":"), allow_nan=False
    ).encode()
    if len(raw) > 15_000_000:
        raise ValueError(f"{path.name}: annual file exceeds 15 MB")
    staged = path.with_suffix(".tmp")
    staged.write_bytes(raw)
    staged.replace(path)


def coupling(ck, works):
    settings = json.loads((ck / "settings.json").read_text())
    digest = sha256(
        "\n".join((works.wid + "|" + works.year.astype(str)).tolist()).encode()
    ).hexdigest()
    if digest != settings["manifest_year_hash"] or settings["train_end"] != 2025:
        raise ValueError("Incompatible paper order or training years")
    with np.load(ck / "reference_matrix.npz") as archive:
        enough_refs = np.diff(archive["indptr"]) >= settings["minimum_refs"]
    training = np.flatnonzero(
        enough_refs & works.year.le(settings["train_end"]).to_numpy()
    )
    with np.load(ck / "partition-g2.npz") as archive:
        np.testing.assert_array_equal(works.g2.to_numpy()[training], archive["labels"])
    rr, cc, ww = [], [], []
    for file in sorted(ck.glob("neighbors-*.npz")):
        _, start, end = file.stem.split("-")
        with np.load(file) as arc:
            peers, weight = arc["neighbors"], arc["weights"]
            source, offset = np.nonzero(
                (peers >= 0) & enough_refs[int(start) : int(end), None]
            )
            rr.append((source + int(start)).astype("int32"))
            cc.append(training[peers[source, offset]].astype("int32"))
            ww.append(weight[source, offset])
    g = sparse.csr_matrix(
        (np.concatenate(ww), (np.concatenate(rr), np.concatenate(cc))),
        shape=(len(works), len(works)),
    )
    return g.maximum(g.T).tocsr()


def layout(graph, fine):
    # The connected component rule prevents arbitrary positions for isolated islands.
    _, cc = connected_components(graph, directed=False)
    main = cc == np.argmax(np.bincount(cc))
    anchors = np.where(main, fine, 0).astype("int32")
    n = int(anchors.max()) + 1
    h = sparse.csr_matrix(
        (np.ones(len(anchors), np.float32), (np.arange(len(anchors)), anchors)),
        shape=(len(anchors), n),
    )
    between = (h.T @ (graph @ h)).toarray().astype(float)
    between[0, :] = between[:, 0] = 0
    np.fill_diagonal(between, 0)
    groups, cid = connected_components(sparse.csr_matrix(between), directed=False)
    active = np.flatnonzero(cid == np.argmax(np.bincount(cid)))
    if len(active) < 3:
        raise ValueError("Too few coupled research communities")
    block = between[np.ix_(active, active)]
    strength = block.sum(axis=1)
    sim = block / np.sqrt(strength[:, None] * strength[None, :])
    lengths = np.zeros_like(sim)
    ok = sim > 0
    lengths[ok] = -np.log(np.minimum(sim[ok], 1.0 - 1e-10))
    distances = shortest_path(sparse.csr_matrix(lengths), directed=False) ** 2
    gram = -0.5 * (
        distances - distances.mean(0) - distances.mean(1)[:, None] + distances.mean()
    )
    vals, vec = linalg.eigh(gram, subset_by_index=[len(active) - 2, len(active) - 1])
    seeds = np.zeros((n, 3), dtype=np.float32)
    xy = (vec * np.sqrt(np.maximum(vals, 0)))[:, ::-1]
    for k in range(2):
        if xy[np.argmax(np.abs(xy[:, k])), k] < 0:
            xy[:, k] *= -1
    seeds[active, :2] = xy
    seeds[active, 2] = 1
    reinject = seeds[anchors]
    strength = np.asarray(graph.sum(axis=1)).ravel()
    inverse = np.divide(1.0, strength, out=np.zeros_like(strength), where=strength > 0)
    y = reinject.copy()
    # Weighted neighbor averages give each paper its own location around its
    # finer citation community. Unassigned nodes borrow evidence from neighbors.
    for _ in range(24):
        y = 0.91 * (graph @ y) * inverse[:, None] + 0.09 * reinject
    placed = main & (y[:, 2] > 1e-8)
    coords = np.full((len(anchors), 2), np.nan)
    z = y[placed, :2] / y[placed, 2, None]
    span = np.ptp(z, axis=0).max()
    coords[placed] = np.clip((z - (z.max(0) + z.min(0)) / 2) / span + 0.5, 0, 1)
    return coords, placed, main, len(active)


def affiliations(base, year, roster, links):
    current = roster[roster.year == year].sort_values(["school_code", "dept", "unit"])
    u = current.drop_duplicates(["school_code", "school", "dept"]).reset_index(
        drop=True
    )
    code = {(s.school_code, s.school, s.dept): i for i, s in enumerate(u.itertuples())}
    reverse = {
        s.unit: code[(s.school_code, s.school, s.dept)] for s in current.itertuples()
    }
    keys = links[links.year == year][["wid", "unit"]]
    index = keys.unit.map(reverse)
    if index.isna().any():
        raise ValueError("Unknown annual university department")
    by_work = (
        keys.assign(idx=index)
        .groupby("wid", sort=False)
        .idx.agg(lambda x: sorted(set(map(int, x))))
        .to_dict()
    )
    return u[["school_code", "school", "dept"]].values.tolist(), by_work


def export(base, out, sample):
    model = base / "models/m1" / sample
    works = pd.read_parquet(
        model / "work_axes.parquet", columns=["wid", "year", "g2", "g8"]
    )
    graph = coupling(model / "checkpoints", works)
    degree = np.diff(graph.indptr)
    expected = json.loads((model / "graph.json").read_text())["edges"]
    assert graph.nnz == 2 * expected
    coords, placed, main, landmarks = layout(graph, works.g8.to_numpy())
    title = (
        pd.read_parquet(base / "corpus.parquet", columns=["wid", "title"])
        .set_index("wid")
        .title
    )
    titles = title.reindex(works.wid).fillna("").tolist()
    units = pd.read_parquet(base / "unit_year.parquet")
    links = pd.read_parquet(base / "unit_works.parquet")
    years = works.year.to_numpy()
    labels = works.g2.to_numpy()
    ids = works.wid.tolist()
    manifest = json.loads((out.parent / "manifest.json").read_text())
    expected_by_year = {
        r["year"]: r for r in manifest["models"]["m1-" + sample]["annual"]
    }
    for year in range(2014, 2026):
        source = np.flatnonzero(years == year)
        ref = expected_by_year[year]
        assert (
            len(source) == ref["papers"]
            and int((labels[source] > 0).sum()) == ref["assigned"]
        )
        nearby = graph[source, :][:, source].tocsr()
        units_year, by_work = affiliations(base, year, units, links)
        papers = []
        for local, i in enumerate(source):
            lo, hi = nearby.indptr[local : local + 2]
            ns = nearby.indices[lo:hi]
            weights = nearby.data[lo:hi]
            order = np.lexsort((ns, -weights))[:3]
            edges = [[int(ns[q]), round(float(weights[q]), 5)] for q in order]
            x, y = (
                [round(float(v), 6) for v in coords[i]] if placed[i] else [None, None]
            )
            papers.append(
                [
                    ids[i],
                    int(labels[i]),
                    x,
                    y,
                    int(degree[i]),
                    by_work.get(ids[i], []),
                    edges,
                ]
            )
        chunks = []
        for start in range(0, len(source), 5000):
            end = min(len(source), start + 5000)
            file = f"{sample}-{year}-titles-{start//5000}.json"
            save(out / file, [titles[i] for i in source[start:end]])
            chunks.append(dict(start=start, end=end, file=file))
        frame = dict(
            sample=sample,
            year=year,
            total=len(source),
            plotted=int(placed[source].sum()),
            unassigned=int((labels[source] == 0).sum()),
            isolated=int((degree[source] == 0).sum()),
            disconnected=int(((degree[source] > 0) & ~main[source]).sum()),
            landmarks=landmarks,
            unlocated=int((~placed[source]).sum()),
            units=units_year,
            columns=["wid", "axis", "x", "y", "degree", "units", "peers"],
            papers=papers,
            titleChunks=chunks,
        )
        save(out / f"{sample}-{year}.json", frame)
        print(sample, year, len(papers), frame["plotted"], flush=True)


if __name__ == "__main__":
    p = ArgumentParser()
    p.add_argument("private_root", type=Path)
    p.add_argument("out", type=Path)
    p.add_argument("--sample", choices=["with_conf", "without_conf"], action="append")
    args = p.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    for sample in args.sample or ["with_conf", "without_conf"]:
        export(args.private_root, args.out, sample)
