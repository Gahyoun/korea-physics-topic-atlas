"""Replicate training graph without partial-year inputs and evaluate a withheld 2025."""
import argparse
from pathlib import Path
import numpy as np
import pandas as pd
from scipy import sparse
from scipy.optimize import linear_sum_assignment
from sklearn.metrics import adjusted_rand_score,normalized_mutual_info_score
from fit import (load,incidence,neighbors,fit_graph,training_result,project,
                 cid,dump,save_table,SEED,PRIMARY_RESOLUTION)


def run(atlas,out):
    rows,refs=load(atlas)
    full=pd.read_parquet(out/'assignments.parquet')
    assert rows[['wid','year']].equals(full[['wid','year']]) and len(rows)==29113
    ntrain=int((rows.year<=2025).sum())
    refs=refs[:ntrain]
    nold=int((rows.year<=2024).sum())
    # An independently fit vocabulary without any partial-year paper must reproduce every edge.
    b,w,nr,_=incidence(refs,ntrain)
    direct=neighbors(b,w,nr,ntrain)
    check=direct.maximum(direct.T).tocsr()
    base=sparse.load_npz(out/'training_graph.npz')
    diff=(check-base).tocsr()
    assert diff.nnz==0
    assert np.all(base.diagonal()==0) and (base-base.T).nnz==0
    assert np.diff(sparse.load_npz(out/'projection_neighbors.npz').indptr).max()<=20
    # Every frozen 2026 assignment is reconstructable from training labels and held-out neighbours.
    labels=full.cluster.map(lambda x:int(x[1:])-1 if isinstance(x,str) else -1).to_numpy()
    test=sparse.load_npz(out/'projection_neighbors.npz')
    projected=project(test,full.n_references.iloc[ntrain:].to_numpy(),labels[:ntrain])
    assert np.array_equal(projected[0],labels[ntrain:])
    assert np.array_equal(projected[1],full.status.iloc[ntrain:].to_numpy())
    # Repeat as if 2025 had just arrived. The held-out papers do not affect the learned modules.
    b,w,nr,_=incidence(refs,nold)
    nn=neighbors(b,w,nr,nold)
    gold=nn[:nold].maximum(nn[:nold].T).tocsr()
    communities,mod=fit_graph(gold,PRIMARY_RESOLUTION,SEED)
    old=training_result(gold,nr[:nold],communities)[0]
    new=project(nn[nold:],nr[nold:],old)[0]
    base_old,base_new=labels[:nold],labels[nold:ntrain]
    # Hungarian matching of base and alternative labels uses only 2014–2024 works.
    tab=np.zeros((base_old.max()+1,old.max()+1),dtype=int)
    matched=(base_old>=0)&(old>=0)
    np.add.at(tab,(base_old[matched],old[matched]),1)
    i,j=linear_sum_assignment(tab,maximize=True)
    mapping=np.full(old.max()+1,-1,dtype=int)
    mapping[j]=i
    common=(new>=0)&(base_new>=0)
    aligned=np.full_like(new,-1)
    aligned[new>=0]=mapping[new[new>=0]]
    result=dict(n_2025=len(new),n_refit_train=len(old),n_refit_clusters=int(old.max()+1),
            refit_modularity=mod,n_joint_train_alignment=int(matched.sum()),
            n_2025_in_sample_assigned=int((base_new>=0).sum()),
            n_2025_out_of_sample_assigned=int((new>=0).sum()),
            n_common=int(common.sum()),
            n_common_equal_train_aligned=int((aligned[common]==base_new[common]).sum()),
            accuracy_common_under_train_matching=float(np.mean(aligned[common]==base_new[common])),
            adjusted_rand_common=float(adjusted_rand_score(new[common],base_new[common])),
            normalized_mutual_info_common=float(normalized_mutual_info_score(new[common],base_new[common])),
            training_graph_diff_nonzero_after_excluding_2026=int(diff.nnz),
            exact_projection_recreation=True)
    dump(result,out/'projection_check.json')
    save_table(pd.DataFrame({'wid':rows.wid.iloc[nold:ntrain].to_numpy(),'included_as_training':[cid(i) for i in base_new],
                'heldout_2025':[cid(i) for i in new],'heldout_mapped_on_2014_2024':[cid(i) for i in aligned]}),
               out/'holdout_2025.parquet')
    print(result)


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--atlas', type=Path, required=True)
    parser.add_argument('--out', type=Path)
    args = parser.parse_args()
    run(args.atlas, args.out or args.atlas/'citation_waves')
