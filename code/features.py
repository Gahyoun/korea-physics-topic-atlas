"""Read completed monthly checkpoints and construct article text only."""
import os
for k in ['OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','VECLIB_MAXIMUM_THREADS','NUMEXPR_NUM_THREADS']:
    os.environ[k]='1'
import zlib, hashlib, re, unicodedata as uni, sqlite3
import orjson
from pathlib import Path
from sklearn.feature_extraction.text import ENGLISH_STOP_WORDS

def read_db(path):
    return sqlite3.connect(path.resolve().as_uri()+'?mode=ro',uri=True,timeout=90)

def finished(source, year, table):
    filename=source/table/f'{year}.sqlite'
    if not filename.exists(): return set()
    db=read_db(filename)
    try:return {m for m, in db.execute('SELECT month FROM page WHERE next_cursor IS NULL')}
    finally:db.close()

def pages(source, table, month, hasher):
    db=read_db(source/table/(month[:4]+'.sqlite'))
    try:
        rows=db.execute('SELECT page_num,next_cursor,sha256_zlib,n_rows,body_zlib FROM page WHERE month=? ORDER BY page_num',(month,)).fetchall()
    finally:db.close()
    assert rows and rows[-1][1] is None
    assert [v[0] for v in rows]==list(range(rows[0][0],rows[0][0]+len(rows)))
    for _,_,sha,n,blob in rows:
        assert hashlib.sha256(blob).hexdigest()==sha
        hasher.update(sha.encode('ascii'))
        data=orjson.loads(zlib.decompress(blob))
        assert len(data)==n
        yield from data

def joined(source,month,meta):
    ph=hashlib.sha256();ah=hashlib.sha256()
    y=int(month[:4])
    abstract={}
    for row in pages(source,'abstract_pages',month,ah):
        assert y==row[1]
        abstract.setdefault(row[0],row[2:])
    seen=set()
    for row in pages(source,'pages',month,ph):
        wid,title,year,retracted=row[0],row[2],row[3],bool(row[6])
        assert year==y and row[4].startswith(month) and wid.startswith("W")
        if wid in seen:continue
        seen.add(wid)
        ab=abstract.pop(wid,None)
        yield wid,title,retracted,ab
    meta.extend([ph.hexdigest(),ah.hexdigest(),len(seen),len(abstract)])

EMAIL=re.compile(r'\[email\]|[\w+.-]+@[\w.-]+')
TAG=re.compile(r'<[^<>]{1,200}>')
URL=re.compile(r'http\S+|www\.\S+|doi:\S+',re.I)
HANG=re.compile('[가-힣]')
WORDS=re.compile(r'[a-z][a-z0-9]+')
KPART=re.compile(r'[가-힣]{2,}|[a-z][a-z0-9]+')
STOP=ENGLISH_STOP_WORDS|set('abstract conclusion conclusions keywords methods aims background results purpose aim discussion introduction objective objectives methods materials patients corresponding author authors department departments division school university universities institute institution institutions college faculty professor hospital republic korea korean seoul email address orcid copyright figure table published press rights reserved doi ht html'.split())
# Drop at most the affected clauses when institutional headers contaminate the abstract.
HINTS=('department of ','university of ','corresponding author','affiliation','correspondence to','e-mail','[email]','@','대학교','교신저자')
CLAUSES=re.compile(r'(?<=[.?!])\s+|[\r\n;]+|\b(?:abstract|background|objectives?|methods|results|purpose)\s*:')
FUNCTION=re.compile(r'\b(the|and|was|were|with|these|that|this|our|which|are|from|between|using|their|they|can|for|findings|have|been|through|also|to)\b')
NONLATIN=re.compile(r'[ぁ-ゖァ-ヺ一-龯А-я؀-ۿ]')

def normal(s):
    if not s:return ''
    s=s[:30000]
    if not s.isascii():s=uni.normalize('NFKC',s)
    s=s.lower().strip()
    if '<' in s:s=TAG.sub(' ',s)
    if 'http' in s or 'www.' in s or 'doi:' in s:s=URL.sub(' ',s)
    if any(q in s for q in HINTS):
        s=' '.join(sent for sent in CLAUSES.split(s) if not any(q in sent for q in HINTS)).strip()
    return s

def prepare(title,retracted,ab):
    # Retain an explicit exclusion audit. Never accept author, school, field or topic strings as inputs.
    if retracted:return None,'excluded','retracted',''
    title=normal(title)
    if not title or title in ('untitled','no title','[no title]','editorial','abstract'):
        return None,'excluded','missing_or_bad_title',''
    if 'retraction notice' in title or title.startswith(('retracted:','retraction:', 'retracted article')):
        return None,'excluded','retraction_notice',''
    if not ab or not ab[-1]:
        if HANG.search(title):
            return 'ko','title_only','script_title', title
        if not NONLATIN.search(title) and WORDS.search(title):
            return 'en','title_only','latin_title_unverified',title
        return None,'excluded','unknown_title_language',''
    language,n,gaps,dupes,txt=ab
    if dupes or gaps > .05*n:
        return None,'excluded','bad_index',''
    abstract=normal(txt)
    if len(abstract)<60 or abstract==title:
        return None,'excluded','short_or_repeated_abstract',''
    has_hangul=bool(HANG.search(abstract)) if not abstract.isascii() else False
    if has_hangul and len(HANG.findall(abstract))>=max(15,len(abstract)*.16):
        return 'ko','title_abstract','ko_script' if HANG.search(title) else 'ko_mixed_title',title+' '+abstract
    if language in ('en','ko') and not has_hangul and (abstract.isascii() or not NONLATIN.search(abstract)):
        if language=='en' or len(FUNCTION.findall(abstract))>=2:
            return 'en','title_abstract',('en_mixed_title' if HANG.search(title) else 'en_label' if language=='en' else 'en_detected'),title+' '+abstract
    if len(FUNCTION.findall(abstract))>=3 and len(NONLATIN.findall(abstract))<len(abstract)*.16:
        return 'en','title_abstract','en_detected',title+' '+abstract
    return None,'excluded','unknown_text_language',''

def english(s):
    return [w for w in WORDS.findall(s) if len(w)<=40 and w not in STOP]

def korean(s):
    for part in KPART.findall(s):
        if part[0].isascii():
            if len(part)<=40 and part not in STOP:yield part
        else:
            for j in range(len(part)-1):yield part[j:j+2]
            for j in range(len(part)-2):yield part[j:j+3]

ANALYZER={'en':english,'ko':korean}
