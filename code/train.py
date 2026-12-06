"""Fit deterministic, fixed 128D text-only LSA models. Arguments: national source directory, output directory."""
from features import *
from collections import Counter, defaultdict
import gzip, time, sys, platform, importlib.metadata
import numpy as np
from sklearn.decomposition import TruncatedSVD
from sklearn.feature_extraction.text import TfidfVectorizer

SEED=60721
CAP={'en':2400,'ko':1200}
YEARS=range(2000,2022)
def run(src,out):
    out.mkdir(parents=True,exist_ok=True)
    assert not (out/'training.sqlite').exists()
    db=sqlite3.connect(out/'training.sqlite')
    db.execute('CREATE TABLE members(wid TEXT PRIMARY KEY,year INTEGER,lang TEXT,weight REAL,reason TEXT)')
    db.execute('CREATE TABLE input(month TEXT PRIMARY KEY,pages_digest TEXT,abstracts_digest TEXT,works INTEGER,orphans INTEGER)')
    db.execute('CREATE TABLE sample(year INTEGER,lang TEXT,available INTEGER,used INTEGER,PRIMARY KEY(year,lang))')
    summary=dict(seed=SEED,system=dict(python=platform.python_version(),packages={p:importlib.metadata.version(p) for p in ['numpy','scipy','scikit-learn','orjson']}),
                 models={},validation={})
    train=defaultdict(list);test=defaultdict(list)
    seenids=set();digests=set()
    for y in YEARS:
        month=f'{y}-01'
        while not all(month in finished(src,y,t) for t in ('pages','abstract_pages')):time.sleep(5)
        buckets=defaultdict(list);meta=[]
        for wid,title,ret,ab in joined(src,month,meta):
            if not ab or ret or wid in seenids:continue
            lang,mode,reason,text=prepare(title,ret,ab)
            if mode!='title_abstract':continue
            h=hashlib.sha256(text.encode()).digest()
            if h in digests:continue
            seenids.add(wid);digests.add(h)
            rank=hashlib.sha256(f'{SEED}|{wid}'.encode()).digest()
            buckets[lang].append((rank,wid,reason,text))
        db.execute('INSERT INTO input VALUES(?,?,?,?,?)',(month,*meta))
        for lang,rows in buckets.items():
            rows.sort()
            n=min(CAP[lang],len(rows)-min(100,len(rows)//10))
            w=1/max(n,50)
            for rank,wid,reason,text in rows[:n]:
                train[lang].append((wid,y,w,reason,text))
            db.execute('INSERT INTO sample VALUES(?,?,?,?)',(y,lang,len(rows),n))
            test[lang].extend(r[-1] for r in rows[n:n+100])
        print('train sample',month,[(k,len(v)) for k,v in buckets.items()],flush=True)
    for lang in ('en','ko'):
        records=train[lang]
        weights=np.array([r[2] for r in records])
        weights=weights/weights.mean()
        db.executemany('INSERT INTO members VALUES(?,?,?,?,?)',
                       ((wid,y,lang,float(weights[j]),reason) for j,(wid,y,_,reason,_) in enumerate(records)))
        options=dict(max_features=65000,min_df=3,max_df=.95,sublinear_tf=True,smooth_idf=True,norm='l2')
        vectorizer=TfidfVectorizer(analyzer=ANALYZER[lang],dtype=np.float32,**options)
        X=vectorizer.fit_transform([r[-1] for r in records])
        print(lang,'Fitting',X.shape,flush=True)
        svd=TruncatedSVD(n_components=128,n_iter=5,random_state=SEED)
        # Approximate equal year mass. Tiny years are attenuated (denominator floor = 50).
        weighted=X.multiply(np.sqrt(weights[:,None]).astype(np.float32)).tocsr()
        svd.fit(weighted)
        vocab=orjson.dumps(vectorizer.get_feature_names_out().tolist())
        (out/f'{lang}.vocab.json.gz').write_bytes(gzip.compress(vocab,mtime=0))
        np.savez(out/f'{lang}.npz',projection=np.ascontiguousarray(svd.components_.T),idf=vectorizer.idf_)
        summary['models'][lang]=dict(n_docs=X.shape[0],n_terms=X.shape[1],svd_explained_variance_ratio=float(svd.explained_variance_ratio_.sum()),vectorizer=options,
            training_weights_min=float(weights.min()),training_weights_max=float(weights.max()),sample_cap=CAP[lang],
            sha256={f:hashlib.sha256((out/f).read_bytes()).hexdigest() for f in (f'{lang}.npz',f'{lang}.vocab.json.gz')})
        T=vectorizer.transform(test[lang]);Y=svd.transform(T)
        summary['validation'][lang]=dict(n=len(test[lang]),nnz_median=float(np.median(np.diff(T.indptr))),nnz_below_3=int(sum(np.diff(T.indptr)<3)),raw_lsa_norm_median=float(np.median(np.linalg.norm(Y,axis=1))))
        print('Model',lang,summary['models'][lang]['n_docs'],summary['validation'][lang],flush=True)
    db.commit();db.close()
    (out/'model.json').write_bytes(orjson.dumps(summary,option=orjson.OPT_INDENT_2))
if __name__=='__main__':run(*map(Path,sys.argv[1:]))
