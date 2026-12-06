"""Project monthly pages through fixed models. Arguments: national source directory, output directory.
Resume idempotently via batch table. Mathematical input excludes affilations, names and topics."""
from features import *
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor,wait,FIRST_COMPLETED
import gzip, time, sys, argparse
import numpy as np
from sklearn.feature_extraction.text import CountVectorizer
from sklearn.preprocessing import normalize

class Model:
    def __init__(self,root,lang):
        vocab=orjson.loads(gzip.decompress((root/f'{lang}.vocab.json.gz').read_bytes()))
        arrays=np.load(root/f'{lang}.npz')
        self.projection=np.ascontiguousarray(arrays['projection'],np.float32)
        self.idf=arrays['idf']
        assert self.projection.shape==(len(vocab),128)
        self.cv=CountVectorizer(analyzer=ANALYZER[lang],vocabulary={t:i for i,t in enumerate(vocab)},dtype=np.float32)
    def project(self,texts):
        x=self.cv.transform(texts)
        nnz=np.diff(x.indptr)
        np.log(x.data,out=x.data);x.data+=1
        x.data*=self.idf[x.indices]
        normalize(x,norm='l2',copy=False)
        ys=x@self.projection
        magnitudes=np.linalg.norm(ys,axis=1)
        assert np.isfinite(magnitudes).all()
        ys=normalize(ys,norm='l2',copy=False).astype('<f2')
        return nnz,magnitudes,ys

def setup(src,out):
    global models,source
    source=src
    models={lang:Model(out,lang) for lang in ('en','ko')}

def run_batch(month):
    metadata=[];y=int(month[:4]);records=[];batch=defaultdict(list)
    def flush(lang):
        if not batch[lang]:return
        nnz,norm,emb=models[lang].project([text for row,text in batch[lang]])
        good=norm>1e-8
        if good.any():
            assert np.max(np.abs(np.linalg.norm(emb[good].astype(np.float32),axis=1)-1))<.001
        for i,(row,_) in enumerate(batch[lang]):
            keep=good[i] and nnz[i]>=(3 if row[3]=='title_abstract' else 2)
            if not keep:row[3:5]=['excluded','few_matching_terms']
            row[5:8]=[emb[i].tobytes() if keep else None,int(nnz[i]),float(norm[i])]
            records.append(row)
        batch[lang]=[]
    for wid,title,ret,ab in joined(source,month,metadata):
        lang,mode,reason,text=prepare(title,ret,ab)
        row=[wid,y,lang,mode,reason,None,None,None,month,(ab[1] if ab else None),(ab[0] if ab else None)]
        if mode=='excluded':records.append(row);continue
        batch[lang].append((row,text))
        if len(batch[lang])>=512:flush(lang)
    for lang in ('en','ko'):flush(lang)
    assert len(records)==metadata[2]
    return records,metadata

SQL="""
CREATE TABLE IF NOT EXISTS vectors(
  wid TEXT PRIMARY KEY, year INTEGER NOT NULL,lang TEXT CHECK (lang IN('en','ko')),
  mode TEXT NOT NULL CHECK(mode IN('title_abstract','title_only','excluded')),reason TEXT NOT NULL,
  embedding BLOB CHECK ((mode='excluded' AND embedding IS NULL) OR
                         (mode<>'excluded' AND embedding IS NOT NULL AND length(embedding)=256)),
  n_features INTEGER, projection_norm REAL, month TEXT NOT NULL, n_abstract_words INTEGER, lang_source TEXT
);
CREATE TABLE IF NOT EXISTS batch(month TEXT PRIMARY KEY,pages_digest TEXT,abstracts_digest TEXT,n INTEGER,orphan_abstracts INTEGER);
CREATE TABLE IF NOT EXISTS metadata(key TEXT PRIMARY KEY,value TEXT);
CREATE VIEW IF NOT EXISTS year_counts AS
 SELECT year,mode,lang,count(*) AS n FROM vectors GROUP BY year,mode,lang;
"""
# Deduplicate W IDs only; cohort-specific DOI/version resolution belongs upstream.
# Prefer the earliest source month on ties. Preserve a retraction if either input reports it.
INSERT="""INSERT INTO vectors VALUES (?,?,?,?,?,?,?,?,?,?,?) ON CONFLICT(wid) DO UPDATE SET
 year=excluded.year,lang=excluded.lang,mode=excluded.mode,reason=excluded.reason,embedding=excluded.embedding,
 n_features=excluded.n_features,projection_norm=excluded.projection_norm,month=excluded.month,
 n_abstract_words=excluded.n_abstract_words,lang_source=excluded.lang_source
 WHERE
 (excluded.reason='retracted',excluded.mode='title_abstract',excluded.mode='title_only',vectors.month)>
 (vectors.reason='retracted',vectors.mode='title_abstract',vectors.mode='title_only',excluded.month)
"""

def main(src,out,workers,seconds):
    start=time.monotonic()
    while not (out/'model.json').exists():
        if time.monotonic()-start>seconds:raise TimeoutError('Training models missing')
        time.sleep(5)
    signature=hashlib.sha256((out/'model.json').read_bytes()).hexdigest()
    model=orjson.loads((out/'model.json').read_bytes())
    for lang in ('en','ko'):
        for name,digest in model['models'][lang]['sha256'].items():
            assert hashlib.sha256((out/name).read_bytes()).hexdigest()==digest
    db=sqlite3.connect(out/'documents.sqlite',timeout=90)
    db.execute("PRAGMA cache_size=-102400")
    db.executescript(SQL)
    db.execute("INSERT OR IGNORE INTO metadata VALUES('model_sha256',?)",(signature,))
    assert db.execute("SELECT value FROM metadata WHERE key='model_sha256'").fetchone()[0]==signature
    db.execute("INSERT OR IGNORE INTO metadata VALUES('format','128차원 little-endian float16. L2 정규화 후 256바이트. 언어별로 별도 학습한 공간. mode=title_abstract만 주 분석에 사용.')")
    db.commit()
    done={m for m, in db.execute('SELECT month FROM batch')}
    running={}
    start=time.monotonic();last=0;ready=set()
    with ProcessPoolExecutor(max_workers=workers,initializer=setup,initargs=(src,out)) as pool:
        while len(done)<27*12:
            if time.monotonic()-start>seconds:break
            if time.monotonic()-last>15 and len(ready)<workers+1:
                for y in range(2000,2027):
                    ready.update((finished(src,y,'pages')&finished(src,y,'abstract_pages'))-done-set(running.values()))
                last=time.monotonic()
            for month in sorted(ready,reverse=True)[:max(0,workers-len(running))]:
                running[pool.submit(run_batch,month)]=month
                ready.remove(month)
            if not running:time.sleep(5);continue
            finished_jobs,_=wait(running,return_when=FIRST_COMPLETED)
            for task in finished_jobs:
                month=running.pop(task);rows,meta=task.result()
                with db:
                    db.executemany(INSERT,rows)
                    db.execute("INSERT INTO batch VALUES(?,?,?,?,?)",(month,*meta))
                done.add(month)
                print(len(done),month,len(rows),dict(Counter(r[3] for r in rows)),int(time.monotonic()-start),flush=True)
    with db:
        db.execute("CREATE INDEX IF NOT EXISTS by_year ON vectors(year,mode,lang)")
    print("Completed",len(done),"/324 months.",flush=True)
    db.close()

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("source",type=Path);p.add_argument("out",type=Path)
    p.add_argument("--workers",type=int,default=2,choices=(1,2,3))
    p.add_argument("--seconds",type=int,default=5400)
    a=p.parse_args()
    main(a.source,a.out,a.workers,a.seconds)
