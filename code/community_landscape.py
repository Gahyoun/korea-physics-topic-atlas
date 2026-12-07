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

GAMMAS = np.arange(501) / 100
PAPER_GAMMAS = (.56, 1.12, 1.77)
REFERENCE_GAMMAS = (0, .5, 1, 2, 3, 4, 5)
RUNS = 200


def seed_key(gamma):
    # Retain the original keys for tenths (integers) and published reference
    # resolutions (two decimal strings). New hundredths get distinct strings.
    tick = round(gamma * 100)
    return str(tick // 10) if tick % 10 == 0 else f"{tick / 100:.2f}"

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

def scoped_frame(frame, scope):
    if scope == "stemm":
        return list(range(len(frame["nodes"]))), frame["edges"]
    ids = [i for i, n in enumerate(frame["nodes"]) if n["field"] in {"자연과학", "공학"}]
    nodes = [frame["nodes"][i] for i in ids]
    profile = np.zeros((len(nodes), 1+max(k for n in nodes for k, _ in n["axes"])))
    for i, node in enumerate(nodes):
        for axis, count in node["axes"]:
            profile[i, axis] = count
    products = profile @ profile.T
    lengths = np.sqrt(products.diagonal())
    similarity = products / np.outer(lengths, lengths)
    np.fill_diagonal(similarity, 0)
    k = min(10, len(nodes)-1)
    cutoff = np.partition(similarity, -k, axis=1)[:, -k]
    keep = (similarity > 0) & (similarity >= cutoff[:, None] - 1.e-12)
    a, b = np.where(np.triu(keep & keep.T, 1))
    edges = [[int(i), int(j), round(float(np.float32(similarity[i,j])),7)] for i,j in zip(a,b)]
    return ids, edges


def calculate(task):
    path, scope, checkpoint_root = task
    dest=path.parent/'landscapes'/(("stem-" if scope == "stem" else "")+path.name)
    frame=json.loads(path.read_text())
    ids, frame['edges'] = scoped_frame(frame, scope)
    frame['nodes'] = [frame['nodes'][i] for i in ids]
    source_hash=hashlib.sha256(json.dumps([[(n['schoolCode'],n['dept']) for n in frame['nodes']],frame['edges']],ensure_ascii=False).encode()).hexdigest()
    if dest.is_file():
        old=json.loads(dest.read_text())
        if (old.get('graphHash') == source_hash and old.get('gammas') == GAMMAS.tolist()
                and old.get('nRuns') == RUNS and old.get('scope') == scope and 'paperReference' in old and 'optimal' in old): return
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
    ck = checkpoint_root/scope/path.stem/source_hash/f"runs-{RUNS}" if checkpoint_root else None
    if ck:
        ck.mkdir(parents=True, exist_ok=True)
    def measure(gamma):
        key = seed_key(gamma)
        cached = ck/f"gamma-{gamma:.2f}.npz" if ck else None
        if cached and cached.exists():
            with np.load(cached, allow_pickle=False) as ar:
                return ar["summary"], ar["medoid"]
        partitions=np.empty((RUNS,n),np.int32)
        for seed in range(RUNS):
            seed_text=f'{source_hash}:{key}:{seed}'
            rng=random.Random(int.from_bytes(hashlib.sha256(seed_text.encode()).digest()[:8],'big'))
            ig.set_random_number_generator(rng)
            partitions[seed]=sub.community_multilevel(weights='weight',resolution=float(gamma)).membership
        similarities=ensemble_similarity(partitions)
        total=similarities.sum()
        leave=(RUNS-1)**2/(total-2*similarities.sum(axis=1)+1)
        summary=np.array([RUNS**2/total, np.sqrt((RUNS-1)/RUNS*np.sum((leave-leave.mean())**2)),
                          1/similarities[:RUNS//2,:RUNS//2].mean(), 1/similarities[RUNS//2:,RUNS//2:].mean(),
                          np.mean(partitions.max(axis=1)+1)])
        medoid=partitions[similarities.mean(axis=1).argmax()].copy()
        if cached:
            staging=cached.with_suffix('.part')
            with staging.open('wb') as f:
                np.savez_compressed(f, summary=summary,medoid=medoid,partitions=partitions.astype('int16'),
                                    active=np.asarray(active),sourceNodes=np.asarray(ids))
            staging.replace(cached)
        return summary,medoid
    for gamma in GAMMAS[1:]:
        (o,err,h1,h2,k),rep=measure(gamma)
        omega.append(float(o)); errors.append(float(err)); halves[0].append(float(h1)); halves[1].append(float(h2))
        mean_k.append(float(k)); medoids.append(rep)
    idx,props=find_peaks(-np.array(omega),prominence=0)
    half_valleys=[find_peaks(-np.array(h))[0] for h in halves]
    def passes(i):
        return (all(omega[j]-omega[i] >= np.hypot(errors[j],errors[i]) for j in (i-1,i+1))
                and all(any(abs(v-i)<=1 for v in hs) for hs in half_valleys))
    candidates=[(int(i),float(prom)) for i,prom in zip(idx,props['prominences']) if passes(i)]
    selected=[0,*sorted(i for i,_ in sorted(candidates,key=lambda pair:(-pair[1],pair[0]))[:3])]
    result=dict(year=frame['year'],method=frame['method'],sample=frame['sample'],graphHash=source_hash,
                nRuns=RUNS,scope=scope,sourceNodes=ids,edgeCount=len(frame['edges']),gammas=GAMMAS.tolist(),omega=omega,stderr=errors,meanCommunities=mean_k,
                halfOmega=halves,rawMinima=idx.tolist(),candidateIndices=[i for i,_ in candidates],
                connectedNodes=n,isolates=graph.vcount()-n,stable=[
                    dict(index=i,gamma=float(GAMMAS[i]),omega=omega[i],membership=to_all(medoids[i])) for i in selected])
    result['optimal'] = None
    if candidates:
        best = min((i for i, _ in candidates), key=lambda i: (omega[i], GAMMAS[i]))
        result['optimal'] = dict(index=best, gamma=float(GAMMAS[best]), omega=omega[best],
                                 membership=to_all(medoids[best]))
    result['reference']=[dict(index=i,gamma=float(GAMMAS[i]),omega=omega[i],membership=to_all(medoids[i]))
                         for i in (round(g*100) for g in REFERENCE_GAMMAS)]
    result['paperReference']=[result['reference'][0]]
    for gamma in PAPER_GAMMAS:
        i=round(gamma*100)
        result['paperReference'].append(dict(index=i,gamma=gamma,omega=omega[i],membership=to_all(medoids[i])))
    dest.parent.mkdir(exist_ok=True)
    tmp=dest.with_suffix('.part')
    tmp.write_text(json.dumps(result,separators=(',',':'),allow_nan=False)+'\n');tmp.replace(dest)
    print(scope,path.stem,[GAMMAS[i] for i in selected],flush=True)

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('frames',type=Path)
    parser.add_argument('--jobs',type=int,default=4)
    parser.add_argument('--scope',choices=['stemm','stem','both'],default='both')
    parser.add_argument('--checkpoint-dir',type=Path)
    parser.add_argument('--frame',help="Optional single annual file stem for independent replay")
    args=parser.parse_args()
    example=np.array([[0,0,1,1],[0,1,0,1],[1,1,0,0]],dtype=np.int32)
    assert np.allclose(ensemble_similarity(example),[[1,.5,1],[.5,1,.5],[1,.5,1]])
    paths=sorted(args.frames.glob('m*-*conf-*.json'),key=lambda p:(not p.name.startswith('m1-with_conf'),-int(p.stem[-4:])))
    if args.frame: paths=[p for p in paths if p.stem==args.frame]
    scopes = ['stem','stemm'] if args.scope=='both' else [args.scope]
    tasks=[(p,scope,args.checkpoint_dir) for p in paths for scope in scopes]
    with ProcessPoolExecutor(max_workers=args.jobs) as pool:list(pool.map(calculate,tasks,chunksize=1))
