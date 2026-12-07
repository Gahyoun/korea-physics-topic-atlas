"""Repeat weighted Louvain and measure element-centric partition inconsistency.

The input is the public annual mutual-neighbour graph. Isolates stay visible in
the heatmap but supply no evidence about partitions. Run with Python, igraph,
NumPy, Numba and SciPy. One atomic result is saved after each annual layer.
"""
import argparse
import hashlib
import json
import random
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import igraph as ig
import numpy as np
from numba import njit
from scipy.signal import find_peaks

GAMMAS = np.round(np.arange(31) / 10, 1)
RUNS = 100

@njit(cache=True)
def ensemble_similarity(partitions):
    # For flat hard clusters ECS_i(A,B)=|A_i ∩ B_i| / max(|A_i|, |B_i|).
    r,n=partitions.shape
    k=partitions.max()+1
    sizes=np.zeros((r,k),np.int32)
    for s in range(r):
        for node in range(n): sizes[s,partitions[s,node]]+=1
    sims=np.eye(r)
    overlap=np.zeros(k*k,np.int32)
    used=np.empty(n,np.int32)
    for a in range(r):
        for b in range(a):
            filled=0
            for node in range(n):
                slot=partitions[a,node]*k+partitions[b,node]
                if overlap[slot]==0:
                    used[filled]=slot
                    filled+=1
                overlap[slot]+=1
            total=0.
            for j in range(filled):
                slot=used[j]
                count=overlap[slot]
                total+=count*count/max(sizes[a,slot//k],sizes[b,slot%k])
                overlap[slot]=0
            sims[a,b]=sims[b,a]=total/n
    return sims

def calculate(path):
    dest=path.parent/'landscapes'/path.name
    frame=json.loads(path.read_text())
    source_hash=hashlib.sha256(json.dumps([[(n['schoolCode'],n['dept']) for n in frame['nodes']],frame['edges']],ensure_ascii=False).encode()).hexdigest()
    if dest.is_file():
        old=json.loads(dest.read_text())
        if old.get('graphHash')==source_hash and 'reference' in old: return
    graph=ig.Graph(n=len(frame['nodes']), edges=[e[:2] for e in frame['edges']])
    graph.es['weight']=[e[2] for e in frame['edges']]
    active=[v.index for v in graph.vs if v.degree()>0]
    sub=graph.induced_subgraph(active)
    components=np.array(sub.connected_components().membership,dtype=np.int32)
    n=len(active)
    def to_all(labels):
        assignment=np.full(graph.vcount(),-1)
        assignment[active]=labels
        return assignment.tolist()
    omega=[1.];errors=[0.];mean_k=[int(components.max()+1)];medoids=[components]
    halves=[[1.],[1.]]
    for i,gamma in enumerate(GAMMAS[1:],1):
        partitions=np.empty((RUNS,n),np.int32)
        for seed in range(RUNS):
            source=f'{source_hash}:{i}:{seed}'
            rng=random.Random(int.from_bytes(hashlib.sha256(source.encode()).digest()[:8],'big'))
            ig.set_random_number_generator(rng)
            partitions[seed]=sub.community_multilevel(weights='weight',resolution=float(gamma)).membership
        similarities=ensemble_similarity(partitions)
        total=similarities.sum()
        leave=(RUNS-1)**2/(total-2*similarities.sum(axis=1)+1)
        omega.append(float(RUNS**2/total))
        errors.append(float(np.sqrt((RUNS-1)/RUNS*np.sum((leave-leave.mean())**2))))
        halves[0].append(float(1/similarities[:RUNS//2,:RUNS//2].mean()))
        halves[1].append(float(1/similarities[RUNS//2:,RUNS//2:].mean()))
        mean_k.append(float(np.mean(partitions.max(axis=1)+1)))
        medoids.append(partitions[similarities.mean(axis=1).argmax()].copy())
    idx,props=find_peaks(-np.array(omega),prominence=0)
    half_valleys=[find_peaks(-np.array(h))[0] for h in halves]
    def passes(i):
        return (all(omega[j]-omega[i] >= np.hypot(errors[j],errors[i]) for j in (i-1,i+1))
                and all(any(abs(v-i)<=1 for v in hs) for hs in half_valleys))
    candidates=[(int(i),float(prom)) for i,prom in zip(idx,props['prominences']) if passes(i)]
    selected=[0,*sorted(i for i,_ in sorted(candidates,key=lambda pair:(-pair[1],pair[0]))[:3])]
    result=dict(year=frame['year'],method=frame['method'],sample=frame['sample'],graphHash=source_hash,
                nRuns=RUNS,gammas=GAMMAS.tolist(),omega=omega,stderr=errors,meanCommunities=mean_k,
                halfOmega=halves,rawMinima=idx.tolist(),candidateIndices=[i for i,_ in candidates],
                connectedNodes=n,isolates=graph.vcount()-n,stable=[
                    dict(index=i,gamma=float(GAMMAS[i]),omega=omega[i],membership=to_all(medoids[i])) for i in selected])
    result['reference']=[dict(index=i,gamma=float(GAMMAS[i]),omega=omega[i],membership=to_all(medoids[i])) for i in [0,5,10,20]]
    dest.parent.mkdir(exist_ok=True)
    tmp=dest.with_suffix('.part')
    tmp.write_text(json.dumps(result,separators=(',',':'),allow_nan=False)+'\n');tmp.replace(dest)
    print(path.stem,[GAMMAS[i] for i in selected],flush=True)

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('frames',type=Path)
    parser.add_argument('--jobs',type=int,default=4)
    args=parser.parse_args()
    example=np.array([[0,0,1,1],[0,1,0,1],[1,1,0,0]],dtype=np.int32)
    assert np.allclose(ensemble_similarity(example),[[1,.5,1],[.5,1,.5],[1,.5,1]])
    paths=sorted(args.frames.glob('m*-*conf-*.json'),key=lambda p:(not p.name.startswith('m1-with_conf'),-int(p.stem[-4:])))
    with ProcessPoolExecutor(max_workers=args.jobs) as pool:list(pool.map(calculate,paths,chunksize=1))
