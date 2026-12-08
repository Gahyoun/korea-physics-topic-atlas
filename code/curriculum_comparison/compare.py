"""Compare curriculum, local college and reference/keyword department partitions on identical units."""
import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import sparse

BASE = Path(__file__).resolve().parent
GAMMAS = (.56, 1.12, 1.77)
INVALID = {'', '미상', '미분류', '단과대구분없음', '단과대학구분없음', '해당없음'}
SOURCES = dict(paper="https://doi.org/10.1140/epjds/s13688-025-00566-6",
               source="https://github.com/Gahyoun/STEM-curriculum-2024-South-Korea-/tree/4911a563710f16f5fec5aa3dbd218e02f7b59aa2",
               reconstruction=True,notes=[
        "2024년 3월 공개 교과목을 가중 자카드로 비교했다. 학교명과 학과명으로 2,841개 교육과정 단위를 만들고, 미기재 학점 35,530행은 공개 노트북의 처리대로 3학점을 적용했다. 공개 파일의 126,435행·표준과목명 24,475개는 논문 본문의 126,347행·24,476개와 소폭 다르다.",
        "교육과정 군집은 해당 학과들의 가중 자카드 전체망에 가중 Louvain을 해상도별 100회 적용한 후, 전체 반복과의 평균 원소 중심 유사도가 가장 높은 분할이다. 그림 3의 학과별 원 배정표가 공개되어 있지 않아 공개 학점 자료로 재구성했다.",
        "연구 분야는 선택 연도의 연구축 편수로 만든 STEM 상호 10이웃망의 연결된 학과를 사용한다. 2024 교육과정 공시 캠퍼스 코드와 국문 학과명이 정확히 일치하고, 당시 단과대학명·자연/공학 분류가 모두 하나로 확인된 학과만 동일 분모로 비교한다. 서로 다른 캠퍼스를 합친 원 교육과정은 제외한다.",
        "행정 단과대학은 같은 해 같은 캠퍼스 안의 같은 공시 단과대 이름이다. 자연과학·공학은 두 개의 공시 대계열이다. 기관별 단과대학과 전국 학문 분야는 다른 단위이므로 캠퍼스 안 학과 쌍에서도 두 기준을 다시 비교했다.",
        "캠퍼스 내부 조정 랜드 지수는 실제 단과대가 둘 이상이면서 같은 단과대에 속하는 학과 쌍도 있는 캠퍼스에서 계산했다. 캠퍼스마다 주변 군집 크기를 유지한 기대 일치쌍을 뺀 뒤 전체 합을 가능한 일치 쌍과의 차이로 나눴다. 큰 캠퍼스는 학과 쌍 수만큼 더 반영된다.",
        "2024년 이외 결과는 같은 코드와 학과명을 유지한 학과의 연구 군집을 고정된 2024 교육과정과 비교한 값이다. 당시 교육과정을 복원한 연도별 조사값은 아니다."])
def code_values(x):
    return pd.factorize(x,sort=True)[0].astype(np.int64)
def scalar(x):
    return float(x) if np.isfinite(x) else None
def choose(n):return n*(n-1)/2
def pair_vector(groups, x, n_groups):
    offset=int(x.max())+1
    key,n=np.unique(groups*offset+x,return_counts=True)
    return np.bincount(key//offset,weights=choose(n),minlength=n_groups)
def components(groups,x,y,n_groups):
    sizes=np.bincount(groups,minlength=n_groups);pairs=choose(sizes)
    xx=pair_vector(groups,x,n_groups); yy=pair_vector(groups,y,n_groups)
    xy=pair_vector(groups,x*(int(y.max())+1)+y,n_groups)
    expect=xx*yy/np.maximum(1,pairs);return xy-expect, (xx+yy)/2-expect
def ari(groups,x,y,n_groups,valid=None):
    num,den=components(groups,x,y,n_groups)
    if valid is not None:num,den=num[valid],den[valid]
    s=den.sum()
    return float(num.sum()/s) if s>1.e-12 else None
def read_labels(stemm, workspace):
    obs=pd.read_parquet(workspace/'course_credits.parquet')
    nodes=pd.read_parquet(workspace/'curriculum_nodes.parquet').reset_index(names='ci')
    obs=obs.drop_duplicates(['code','school','dept','college','broad','fine']).merge(nodes,on=['school','dept'])
    obs['school_code']=obs.code.astype(int).astype(str).str.zfill(7)
    # Exclude pooled-curriculum rows initially referring to two different campuses.
    obs=obs[obs.groupby('ci').school_code.transform('nunique').eq(1)]
    graph = sparse.load_npz(workspace/'curriculum_graph.npz')
    obs=obs[np.asarray(graph.getnnz(axis=1)>0)[obs.ci]]
    accepted=obs[['school_code','dept','ci']].drop_duplicates()
    assert not accepted.duplicated(['school_code','dept']).any()
    labels={g:np.load(workspace/f'partition-{g:.2f}.npz')['medoid'].astype(np.int64) for g in GAMMAS}
    selected=obs.groupby('ci').fine.agg(lambda a:sorted(set(a.dropna()))[0] if len(set(a.dropna()))==1 else '')
    examples=[]
    for g in GAMMAS:
        parts=labels[g]
        report=[]
        for c,n in zip(*np.unique(parts,return_counts=True)):
            hist=selected.loc[selected.index[parts[selected.index]==c]].value_counts().drop(index=['','N.C.E.'],errors='ignore')
            report.append(dict(cluster=int(c),n=int(n),fields=[dict(name=str(f),n=int(v)) for f,v in hist.head(5).items()]))
        examples.append(dict(gamma=g,communities=len(report),largest=sorted(report,key=lambda x:-x['n'])[:5]))
    admin=pd.read_parquet(stemm.parent/'stemm_citation_names/data/metric_units.parquet',
                          columns=['school_code','year','dept_ko','college_name','raw_broad']).drop_duplicates()
    admin=admin.rename(columns={'dept_ko':'dept'})
    current={}
    for tup,g in admin.groupby(['year','school_code','dept'],sort=False):
        names=set(g.college_name.fillna('').map(lambda s:s.strip()))
        broad=set(g.raw_broad.fillna('').map(lambda s:s.strip().removesuffix('계열')))
        if len(names)==len(broad)==1 and not (names & INVALID) and broad.issubset({'자연과학','공학'}):
            current[tup]=(next(iter(names)),next(iter(broad)))
    return accepted.set_index(['school_code','dept']).ci.to_dict(),labels,current,examples

def run_layer(ck_base,public,output,key,year,data):
    lookup,labs,admin,examples=data
    frame=json.loads((public/f'{key}-{year}.json').read_text())
    stem=json.loads((public/'landscapes'/f'stem-{key}-{year}.json').read_text())
    assert stem['scope']=='stem'
    ck=ck_base/f'{key}-{year}'/stem['graphHash']/f"runs-{stem['nRuns']}"
    resolutions=sorted(set(stem['gammas'][1:]).union(GAMMAS))
    paths=[ck/f'gamma-{g:.2f}.npz' for g in resolutions]
    missing=next((p for p in paths if not p.is_file()),None)
    if missing is not None:
        raise FileNotFoundError(f'Incomplete resolution grid: {missing}')
    with np.load(paths[0]) as arc:
        source_nodes=arc['sourceNodes'];active=arc['active']
    assert list(source_nodes)==stem['sourceNodes']
    src=[frame['nodes'][int(source_nodes[i])] for i in active]
    comparisons=[]
    matched=0
    for pos,n in enumerate(src):
        pair=(n['schoolCode'],n['dept'])
        if pair not in lookup: continue
        matched+=1
        if (year,*pair) not in admin: continue
        college,broad=admin[year,*pair]
        comparisons.append((pos,n['schoolCode'],college,broad,lookup[pair]))
    d=pd.DataFrame(comparisons,columns=['ridx','campus','college','broad','ci'])
    if len(d)<3: raise RuntimeError("Fewer than three jointly observed departments")
    indices=d.ridx.to_numpy(); ci=d.ci.to_numpy()
    camp=code_values(d.campus); college=code_values(d.campus+'|'+d.college); names=code_values(d.college); broad=code_values(d.broad)
    nc=int(max(camp))+1; n=len(d); zeros=np.zeros(n,dtype=np.int64)
    pairs=choose(np.bincount(camp)); candidate=pair_vector(camp,college,nc)
    valid=(candidate>0)&(candidate<pairs)
    selected=valid[camp]
    cohort=dict(eligible=len(source_nodes),linked=len(src),matched=matched,withCollege=n,campuses=nc,
                withinNodes=int(selected.sum()),withinCampuses=int(valid.sum()),withinPairs=int(pairs[valid].sum()))
    sim=[]
    for path in [None, *paths]:
        if path is None:
            gamma = 0.0
            baseline = next(p for p in stem['reference'] if p['gamma'] == 0)
            research = np.asarray(baseline['membership'])[active[indices]]
        else:
            gamma=float(path.stem.split('-')[1])
            with np.load(path) as arc:
                assert np.array_equal(arc['active'],active) and np.array_equal(arc['sourceNodes'],source_nodes)
                research=arc['medoid'][indices].astype(np.int64)
        common=dict(gamma=gamma,researchGroups=len(set(research)),collegeGroups=len(set(college)),
                    collegeARI=ari(zeros,research,college,1),collegeNameARI=ari(zeros,research,names,1),
                    broadARI=ari(zeros,research,broad,1),withinCollegeARI=ari(camp,research,college,nc,valid),
                    withinBroadARI=ari(camp,research,broad,nc,valid))
        for ref in ([.56,gamma] if gamma in {1.12,1.77} else [.56]):
            curr=labs[ref][ci]
            within=ari(camp,research,curr,nc,valid)
            matched=dict(**common,curriculumGamma=ref,curriculumGroups=len(set(curr)),curriculumARI=ari(zeros,research,curr,1),
                         withinCurriculumARI=within,withinDifference=(within-common['withinCollegeARI']
                              if within is not None and common['withinCollegeARI'] is not None else None))
            if gamma in GAMMAS and year==2024:
                # Resample campuses as blocks at the originally reported paper resolutions.
                # Campus count and research partition are held fixed, department clusters are not re-fitted here.
                a,b=components(camp,research,curr,nc);c,e=components(camp,research,college,nc)
                loc=np.flatnonzero(valid);rng=np.random.default_rng(3801)
                boots=rng.choice(loc,(1999,len(loc)),replace=True)
                with np.errstate(divide='ignore',invalid='ignore'):
                    delta=a[boots].sum(axis=1)/b[boots].sum(axis=1)-c[boots].sum(axis=1)/e[boots].sum(axis=1)
                matched['campusBootstrap95']=[float(v) for v in np.nanquantile(delta,[.025,.975])]
            sim.append(matched)
    method,sample=key.split('-',1)
    result=dict(year=year,method=method,sample=sample,scope='stem',sourceYear=2024,isContemporaneous=year==2024,
                cohort=cohort,resolutions=sorted(sim,key=lambda r:(r['gamma'],r['curriculumGamma'])),
                provenance=SOURCES,curriculumProfiles=examples)
    out=output/f'{key}-{year}.json';tmp=out.with_suffix('.tmp')
    tmp.write_text(json.dumps(result,ensure_ascii=False,separators=(',',':'),allow_nan=False)+'\n');tmp.replace(out)
    print(key,year,cohort,[(r['gamma'],round(r['curriculumARI'],3),round(r['withinCurriculumARI'],3),round(r['withinCollegeARI'],3)) for r in sim if r['gamma']==r['curriculumGamma']],flush=True)
    return result

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--year',type=int,action='append')
    p.add_argument('--workspace',type=Path,default=BASE,help='Local reconstruction inputs, graph and curriculum medoid files')
    public_root=BASE.parent.parent
    if not (public_root/'docs/citation-waves/stemm-data').is_dir():
        public_root=next((public_root/name for name in ('korea-stemm-topic-atlas','korea-physics-topic-atlas')
                          if (public_root/name/'docs').is_dir()),public_root/'korea-stemm-topic-atlas')
    p.add_argument('--public',type=Path,default=public_root/'docs/citation-waves/stemm-data')
    p.add_argument('--checkpoints',type=Path,default=BASE.parent/'landscape_ensemble/stem')
    p.add_argument('--source',type=Path,default=BASE.parent/'stemm_1990_2025')
    args=p.parse_args();out=args.public/'landscapes/curriculum-comparison';out.mkdir(parents=True,exist_ok=True)
    current=read_labels(args.source,args.workspace)
    for year in (args.year or [2024, *[y for y in range(2014,2026) if y!=2024]]):
        for k in ('m1-with_conf','m1-without_conf','m2-with_conf','m2-without_conf'):
            run_layer(args.checkpoints,args.public,out,k,year,current)
