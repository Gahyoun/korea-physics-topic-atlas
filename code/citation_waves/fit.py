"""Unsupervised citation communities fitted on complete years, with fixed out-of-sample projection."""
import argparse
import hashlib
import json
import random
import sqlite3
import zlib
from pathlib import Path

import igraph as ig
import numpy as np
import pandas as pd
import pyarrow.parquet as pq
import scipy
import sklearn
from scipy import sparse
from sklearn.metrics import adjusted_rand_score, normalized_mutual_info_score

SEED = 37
MIN_REFS = 3
MIN_SHARED = 2
MIN_COS = .04
MAX_NEIGHBORS = 20
MIN_NEIGHBORS = 2
MIN_SUPPORT = .35
MIN_CLUSTER = 30
PRIMARY_RESOLUTION = 1.


def save_table(frame, path):
    tmp = path.with_suffix('.tmp')
    if path.suffix == '.parquet':
        frame.to_parquet(tmp, index=False, compression='zstd')
    else:
        frame.to_csv(tmp, index=False)
    tmp.replace(path)


def dump(value, path):
    tmp = path.with_suffix('.tmp')
    tmp.write_text(json.dumps(value, indent=2, ensure_ascii=False, allow_nan=False))
    tmp.replace(path)


def load(atlas):
    # Only the track, year and work ID are read. No title, school name or earlier classification.
    rows = pq.read_table(atlas/'school_trends/school_work_units.parquet',
                         columns=['wid', 'year', 'track']).to_pandas()
    rows = (rows.loc[rows.track == 'physics', ['wid','year']].drop_duplicates()
            .sort_values(['year','wid']).reset_index(drop=True))
    assert rows.wid.is_unique and rows.year.between(2014, 2026).all()
    wanted = set(rows.wid)
    refs = {}
    db = sqlite3.connect((atlas/'source/references.sqlite').resolve().as_uri()+'?mode=ro', uri=True)
    for blob, in db.execute('select documents from batches order by utc, hash'):
        for item in json.loads(zlib.decompress(blob)):
            wid = item['id'].rsplit('/', 1)[-1]
            if wid in wanted:
                assert wid not in refs
                works = {int(r.rsplit('/W',1)[1]) for r in item['referenced_works']}
                works.discard(int(wid[1:]))
                refs[wid] = np.array(sorted(works), dtype=np.int64)
    db.close()
    assert set(refs) == wanted
    return rows, [refs[w] for w in rows.wid]


def incidence(refs, n_train, drop=0.):
    # Independent citation omissions per citing paper for the deletion sensitivity.
    if drop:
        rand = np.random.default_rng(7567)
        refs = [a[rand.random(len(a)) >= drop] for a in refs]
    lengths = np.array([len(a) for a in refs], dtype=np.int32)
    indptr = np.r_[0, np.cumsum(lengths)]
    # Vocabulary contains all observed refs only for matrix-cell indexing. The IDF and all
    # graph multiplications use TRAIN rows only. Test-only cells normalize test rows only.
    all_refs = np.concatenate(refs)
    vocab, columns = np.unique(all_refs, return_inverse=True)
    nr = len(vocab)
    counts = np.bincount(columns[:indptr[n_train]], minlength=nr)
    weights = np.log((n_train + 1.) / (counts + 1.)) + 1.
    binary = sparse.csr_matrix((np.ones(len(columns),dtype=np.float32), columns, indptr),
                               shape=(len(refs), nr))
    weighted = binary.copy()
    weighted.data = weights[weighted.indices].astype(np.float32)
    norms = np.sqrt(np.asarray(weighted.multiply(weighted).sum(axis=1)).ravel())
    weighted = weighted.multiply((1 / np.maximum(norms, 1))[:,None]).tocsr()
    return binary, weighted, lengths, int((counts > 0).sum())


def neighbors(binary, weighted, ref_lengths, n_train):
    bt = binary[:n_train].T.tocsr()
    wt = weighted[:n_train].T.tocsr()
    source = []
    target = []
    strength = []
    for start in range(0, binary.shape[0], 256):
        end = min(start+256, binary.shape[0])
        shared = binary[start:end] @ bt
        shared.data = (shared.data >= MIN_SHARED).astype(np.float32)
        shared.eliminate_zeros()
        sim = ((weighted[start:end] @ wt).multiply(shared)).tocsr()
        for offset, i in enumerate(range(start,end)):
            if ref_lengths[i] < MIN_REFS:
                continue
            lo, hi = sim.indptr[offset:offset+2]
            idx = sim.indices[lo:hi]
            val = sim.data[lo:hi]
            valid = (idx != i) & (val >= MIN_COS) & (ref_lengths[idx] >= MIN_REFS)
            idx, val = idx[valid], val[valid]
            # Deterministic score ties use chronological work row (year, OpenAlex work ID).
            sort = np.lexsort((idx, -val))[:MAX_NEIGHBORS]
            source.extend([i]*len(sort))
            target.extend(idx[sort])
            strength.extend(val[sort])
    return sparse.csr_matrix((strength, (source,target)), shape=(binary.shape[0],n_train),
                             dtype=np.float32)


def fit_graph(graph, res, seed):
    upper = sparse.triu(graph, k=1, format='coo')
    g = ig.Graph(n=graph.shape[0], edges=list(zip(upper.row.tolist(),upper.col.tolist())),
                 directed=False)
    weights = upper.data.tolist()
    ig.set_random_number_generator(random.Random(seed))
    result = g.community_leiden(objective_function='modularity',weights=weights,
                                resolution=res,n_iterations=-1)
    labels = np.asarray(result.membership, dtype=np.int32)
    return labels, float(g.modularity(result.membership, weights=weights, resolution=res))


def support_by_group(graph, label, group_size):
    take = label >= 0
    assignment = sparse.csr_matrix((np.ones(take.sum(),dtype=np.float32),
                      (np.flatnonzero(take),label[take])),shape=(len(label),group_size))
    votes = graph @ assignment
    binary = graph.copy()
    binary.data[:] = 1.
    return votes.tocsr(), (binary @ assignment).tocsr()


def raw_support(graph, source_labels, targets, group_size):
    votes, count = support_by_group(graph, source_labels, group_size)
    chosen = np.maximum(targets, 0)
    total = np.asarray(graph.sum(axis=1)).ravel()
    nr = np.arange(graph.shape[0])
    masses = np.asarray(votes[nr,chosen]).ravel()
    counts = np.asarray(count[nr,chosen]).ravel()
    ratios = masses / np.maximum(total, 1.e-12)
    for a in (masses, counts, ratios):
        a[targets < 0] = 0
    return counts.astype(int),masses,ratios


def training_result(graph, ref_lengths, groups):
    size = np.bincount(groups)
    nneigh, mass, ratio = raw_support(graph,groups,groups,len(size))
    degree = np.diff(graph.indptr)
    status = np.select([ref_lengths==0,ref_lengths<MIN_REFS,degree<MIN_NEIGHBORS,
                        size[groups]<MIN_CLUSTER,nneigh<MIN_NEIGHBORS,ratio<MIN_SUPPORT],
        ['no_references','few_references','few_neighbors','small_community',
         'few_community_neighbors','low_support'],default='assigned')
    keep = status == 'assigned'
    remaining = np.bincount(groups[keep],minlength=len(size))
    status[keep & (remaining[groups]<MIN_CLUSTER)] = 'small_community'
    keep = status=='assigned'
    kept = np.unique(groups[keep])
    # Stable display ID by the number of admitted full-year documents. No 2026 data used.
    kept = sorted(kept,key=lambda x:(-remaining[x], x))
    lookup = np.full(len(size),-1,dtype=np.int32)
    lookup[kept] = np.arange(len(kept))
    labels = np.where(keep,lookup[groups],-1)
    return labels,status,nneigh,mass,ratio


def project(graph, ref_lengths, labels):
    k = int(labels.max() + 1)
    by_group, _ = support_by_group(graph, labels, k)
    targets = np.asarray(by_group.argmax(axis=1)).ravel().astype(int)
    nneigh,mass,ratio = raw_support(graph,labels,targets,k)
    degree = np.diff(graph.indptr)
    status = np.select([ref_lengths==0,ref_lengths<MIN_REFS,degree<MIN_NEIGHBORS,
                        mass==0,nneigh<MIN_NEIGHBORS,ratio<MIN_SUPPORT],
        ['no_references','few_references','few_neighbors','no_classified_neighbors',
         'few_community_neighbors','low_support'],default='assigned')
    return np.where(status=='assigned',targets,-1),status,nneigh,mass,ratio


def compare(base, alt, tag, modularity):
    mask = (base>=0) & (alt>=0)
    b, a = base[mask], alt[mask]
    tab = np.zeros((base.max()+1,alt.max()+1),dtype=int)
    np.add.at(tab,(b,a),1)
    base_size = np.bincount(base[base>=0],minlength=tab.shape[0])
    alt_size = np.bincount(alt[alt>=0],minlength=tab.shape[1])
    overlaps = tab / np.maximum(base_size[:,None]+alt_size[None,:]-tab,1)
    best = overlaps.argmax(axis=1)
    lookup = np.where(alt>=0,alt,-1)
    paired = np.zeros(len(base),dtype=bool)
    paired[mask] = lookup[mask] == best[base[mask]]
    stat = dict(scenario=tag,n_train=len(base),n_base=int((base>=0).sum()),
                n_scenario=int((alt>=0).sum()),n_common=int(mask.sum()),k=int(alt.max()+1),
                adjusted_rand=float(adjusted_rand_score(b,a)),
                normalized_mutual_info=float(normalized_mutual_info_score(b,a)),
                modularity=modularity,n_same_best_overlap=int(paired.sum()))
    diag = [dict(cluster=f'C{i+1:02d}',scenario=tag,n_train=int(sz),
                 best_match=f'C{best[i]+1:02d}',intersection=int(tab[i,best[i]]),
                 best_jaccard=float(overlaps[i,best[i]])) for i,sz in enumerate(base_size)]
    return stat,diag


def cid(x):
    return f'C{x+1:02d}' if x>=0 else None


def run(atlas, out):
    out.mkdir(parents=True, exist_ok=True)
    rows, refs = load(atlas)
    ntrain = int((rows.year<=2025).sum())
    assert rows.iloc[ntrain:].year.eq(2026).all()
    binary, weighted, nref, vocabulary = incidence(refs,ntrain)
    nn = neighbors(binary,weighted,nref,ntrain)
    graph = nn[:ntrain].maximum(nn[:ntrain].T).tocsr()
    graph.sort_indices()
    sparse.save_npz(out/'training_graph.npz',graph)
    sparse.save_npz(out/'projection_neighbors.npz',nn[ntrain:])
    base, mod = fit_graph(graph,PRIMARY_RESOLUTION,SEED)
    model = training_result(graph,nref[:ntrain],base)
    labels = model[0]
    projected = project(nn[ntrain:],nref[ntrain:],labels)
    all_labels,status,inneigh,mass,ratio = [np.concatenate([a,b]) for a,b in zip(model,projected)]
    rows['role'] = np.where(rows.year<=2025,'train','projection')
    rows['cluster'] = [cid(i) for i in all_labels]
    rows['status'] = status
    rows['n_references'] = nref
    rows['n_neighbors'] = np.r_[np.diff(graph.indptr),np.diff(nn[ntrain:].indptr)]
    rows['n_community_neighbors'] = inneigh
    rows['in_strength'] = mass
    rows['support'] = ratio.clip(0,1)
    rows['core_score'] = mass * rows.support
    core = rows.loc[(rows.role=='train') & rows.cluster.notna()].sort_values(
        ['cluster','core_score','wid'],ascending=[True,False,True])
    rows['core_rank'] = (core.groupby('cluster').cumcount()+1).reindex(rows.index).astype('Int32')
    rows['core'] = rows.core_rank.le(10).fillna(False).astype(bool)
    rows['graph_index'] = np.arange(len(rows))
    save_table(rows,out/'assignments.parquet')
    support = rows.groupby(['year','role','status'],as_index=False).size()
    save_table(support,out/'coverage_status.csv')
    print('PRIMARY',rows.groupby(['role','status']).size().to_dict(),flush=True)
    print('CLUSTERS',core.cluster.value_counts().sort_index().to_dict(),flush=True)
    scenarios = []; diag=[]; alt_cols=rows.iloc[:ntrain][['wid','year']].copy()
    alt_cols['primary']=[cid(x) for x in labels]
    for name, resolution, seed, omit in [('seed_17',1.,17,0),('seed_73',1.,73,0),
                    ('resolution_0.65',.65,SEED,0),('resolution_1.5',1.5,SEED,0),
                    ('reference_omission_20pct',1.,SEED,.2)]:
        if omit:
            b,w,lengths,_ = incidence(refs[:ntrain],ntrain,omit)
            cand=neighbors(b,w,lengths,ntrain)
            g=cand.maximum(cand.T).tocsr()
        else:
            g,lengths=graph,nref[:ntrain]
        result,m=fit_graph(g,resolution,seed)
        alt=training_result(g,lengths,result)[0]
        stat,loc=compare(labels,alt,name,m)
        scenarios.append(stat);diag.extend(loc)
        alt_cols[name]=[cid(x) for x in alt]
        save_table(pd.DataFrame(scenarios),out/'stability.csv')
        save_table(pd.DataFrame(diag),out/'cluster_stability.csv')
        save_table(alt_cols,out/'alternative_partitions.parquet')
        print('SENSITIVITY',stat,flush=True)
    assigned=rows.cluster.notna()
    audit=dict(scope='OpenAlex work with at least one main-atlas physics track affiliation',
        allowed_input=['track (inclusion only)','wid','year (split)','OpenAlex referenced_works'],
        excluded=['text','existing topics','keywords','journals','schools','author information'],
        n_total=len(rows),n_train=ntrain,n_projected=len(rows)-ntrain,
        n_train_assigned=int(assigned[:ntrain].sum()),n_projection_assigned=int(assigned[ntrain:].sum()),
        n_clusters=int(labels.max()+1),min_train_refs=MIN_REFS,min_shared=MIN_SHARED,min_cosine=MIN_COS,
        max_out_neighbors=MAX_NEIGHBORS,min_neighbors=MIN_NEIGHBORS,min_in_neighbors=MIN_NEIGHBORS,
        min_community_support=MIN_SUPPORT,min_admitted_community=MIN_CLUSTER,
        primary_resolution=PRIMARY_RESOLUTION,primary_seed=SEED,n_train_references=int(nref[:ntrain].sum()),
        n_train_reference_vocabulary=vocabulary,train_graph_edges=graph.nnz//2,
        train_modularity=float(mod),annual=rows.groupby('year').size().to_dict(),
        reference_status=rows.groupby(['role','status']).size().unstack(fill_value=0).to_dict('index'),
        sensitivity=scenarios,package_versions=dict(igraph=ig.__version__,numpy=np.__version__,
                                                    scipy=scipy.__version__,sklearn=sklearn.__version__),
        wid_sequence_sha256=hashlib.sha256(('\n'.join(rows.wid)+'\n').encode()).hexdigest())
    assert rows.wid.is_unique and np.array_equal(assigned.to_numpy(),status=='assigned')
    assert np.array_equal(np.sort(rows.graph_index),np.arange(len(rows)))
    assert (rows[rows.role=='projection'].core_rank.isna()).all()
    assert core.groupby('cluster').size().min()>=MIN_CLUSTER
    dump(audit,out/'model_audit.json')


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--atlas',type=Path,default=Path(__file__).resolve().parents[2])
    parser.add_argument('--out',type=Path)
    args=parser.parse_args()
    run(args.atlas,args.out or args.atlas/'citation_waves')
