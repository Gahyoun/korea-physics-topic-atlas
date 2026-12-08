"""Reconstruct the published curriculum similarity graph from the authors' credit workbook."""
import argparse
import json
import random
import sys
from pathlib import Path
from itertools import combinations

import igraph as ig
import numpy as np
import pandas as pd
from scipy import sparse
from sklearn.metrics import adjusted_rand_score

def prepare(base):
    path = base / 'course_credits.parquet'
    if not path.exists():
        import openpyxl
        wb = openpyxl.load_workbook(base / 'source/data/bipartite network information.xlsx',read_only=True,data_only=True)
        idx = [2,3,4,6,7,8,9,10,11,12,15,17,18,19,21]
        rows = (tuple(r[i] for i in idx) for r in wb.active.iter_rows(min_row=2,values_only=True))
        names = ['code','school','branch','college_code','college','dept_code','dept','session','characteristic','status','credits','broad','mid','fine','course']
        pd.DataFrame(rows,columns=names).to_parquet(path,index=False)
    x=pd.read_parquet(path)
    credit=x.credits.fillna(3).astype(float)
    assert np.isfinite(credit).all() and (credit>=0).all()
    r, departments = pd.factorize(pd.MultiIndex.from_frame(x[['school','dept']]),sort=True)
    c, terms = pd.factorize(x.course,sort=True)
    X=sparse.coo_matrix((credit,(r,c)),shape=(len(departments),len(terms))).tocsc()
    X.sum_duplicates();X.eliminate_zeros()
    nodes=departments.to_frame(index=False);nodes.columns=['school','dept'];nodes.to_parquet(base/'curriculum_nodes.parquet')
    total=np.asarray(X.sum(axis=1)).ravel()
    shared=np.zeros((len(total),len(total)))
    for col in range(X.shape[1]):
        sl=slice(X.indptr[col],X.indptr[col+1]); ids=X.indices[sl]; v=X.data[sl]
        shared[np.ix_(ids,ids)] += np.minimum.outer(v,v)
    both=total[:,None]+total[None,:]-shared
    sim=np.divide(shared,both,out=np.zeros_like(shared),where=both>0)
    np.fill_diagonal(sim,0)
    A=sparse.csr_matrix(sim);sparse.save_npz(base/'curriculum_graph.npz',A)
    diagnostics={'rows':len(x),'departments':len(total),'schools':x.school.nunique(),'courses':len(terms),
                 'known_credit':int(x.credits.notna().sum()),'imputed_credit':int(x.credits.isna().sum()),
                 'zero_total':int((total==0).sum()),'edges':A.nnz//2}
    print(diagnostics,flush=True)
    (base/'source_diagnostics.json').write_text(json.dumps(diagnostics,indent=2))

def fit(base, gamma, runs, ids):
    path=base/'fits'/f'{gamma:.2f}';path.mkdir(parents=True,exist_ok=True)
    A=sparse.triu(sparse.load_npz(base/'curriculum_graph.npz'),k=1,format='coo')
    graph=ig.Graph.Weighted_Adjacency(A,mode='upper',attr='weight',loops=False)
    for idx in ids:
        dest=path/f'run-{idx:03}.npy'
        if dest.exists(): continue
        ig.set_random_number_generator(random.Random(38179+int(gamma*1000)*1000+idx))
        result=graph.community_multilevel(weights='weight',resolution=gamma)
        labels=np.asarray(result.membership,dtype=np.int16)
        tmp=dest.with_suffix('.tmp.npy');np.save(tmp,labels);tmp.replace(dest)
        if idx%10==0:
            print(gamma, idx, len(set(labels)),result.modularity,flush=True)


def summarize(base, gamma, runs, code_dir):
    sys.path.insert(0,str(code_dir))
    from community_landscape import ensemble_similarity
    parts=np.vstack([np.load(base/'fits'/f'{gamma:.2f}'/f'run-{i:03}.npy') for i in range(runs)])
    ecs=ensemble_similarity(parts.astype(np.int32)); k=int(np.argmax(ecs.mean(axis=1)))
    gamma_id=f'{gamma:.2f}'
    np.savez_compressed(base/f'partition-{gamma_id}.npz',medoid=parts[k],partitions=parts,
                        ecs=ecs,medoidIndex=k)
    print(gamma_id,'medoid',k,'n_groups',len(np.unique(parts[k])),'sizes',np.bincount(parts[k]),
          'omega',1./ecs.mean(),flush=True)

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('mode',choices=['prepare','fit','summary'])
    p.add_argument('--gamma',type=float,default=.56);p.add_argument('--runs',type=int,default=100)
    p.add_argument('--block',type=int,default=0);p.add_argument('--blocks',type=int,default=1)
    here=Path(__file__).resolve().parent
    p.add_argument('--workspace',type=Path,default=here,help='Directory with source/data/bipartite network information.xlsx')
    code=here.parent
    if not (code/'community_landscape.py').is_file():
        root=here.parent.parent
        code=next((root/name/'code' for name in ('korea-stemm-topic-atlas','korea-physics-topic-atlas')
                   if (root/name/'code/community_landscape.py').is_file()),root/'korea-stemm-topic-atlas/code')
    p.add_argument('--analysis-code',type=Path,default=code)
    args=p.parse_args();base=args.workspace
    if args.mode=='prepare':prepare(base)
    if args.mode=='fit':fit(base,args.gamma,args.runs,range(args.block,args.runs,args.blocks))
    if args.mode=='summary':summarize(base,args.gamma,args.runs,args.analysis_code)
