"""Attach journals to the existing anonymous rows, preserving their original topic assignments."""
import argparse
from collections import Counter, defaultdict
import csv
from datetime import date
from hashlib import sha256
import json
from pathlib import Path
import re

import pyarrow.parquet as pq

from venues import GROUP_LABELS, PUBLISHERS, journal_catalog

MIN_WORKS = 3
KNOWN = {item['id']: item for item in journal_catalog()}
ISSN = re.compile(r'[0-9]{4}-[0-9]{3}[0-9X]')
ALIASES = {
    'american physical society':'aps', 'american chemical society':'acs',
    'springer nature':'springer-nature','springer nature group':'springer-nature',
    'elsevier':'elsevier', 'elsevier bv':'elsevier',
    'wiley':'wiley','john wiley and sons':'wiley','wiley blackwell':'wiley',
    'institute of electrical and electronics engineers':'ieee','ieee':'ieee',
    'institute of physics':'iop','iop publishing':'iop',
    'american institute of physics':'aip','aip publishing':'aip',
    'optical society of america':'optica','optica publishing group':'optica',
    'american association for the advancement of science':'aaas',
}

GROUP_NAMES = {**PUBLISHERS,
               'iop':'Institute of Physics · IOP Publishing',
               'aip':'American Institute of Physics · AIP Publishing'}

def opaque_key(label, prefix):
    return prefix + '-' + sha256(label.encode()).hexdigest()[:14]

def publisher_for(row):
    legacy = KNOWN.get(row['journal_key'])
    if legacy:
        key = legacy['publisher']
        return key, GROUP_NAMES[key]
    name = row['publisher_group_name']
    if not name:
        # Use a deposit publisher only when its journal identifiers corroborate the primary location.
        publisher = row.get('crossref_publisher')
        identifiers = set(row.get('issn_list') or []) | {row.get('issn_l')}
        if not publisher or not identifiers.intersection(row.get('crossref_issns') or []):
            return None, None
        if publisher.casefold().strip() == row['journal_title'].casefold().strip():
            return None, None
        name = publisher
    text = re.sub(r'[^a-z0-9]+',' ',name.lower()).strip()
    key = ALIASES.get(text)
    if key: return key, GROUP_NAMES[key]
    return opaque_key(row['publisher_group_id'] or name, 'press'), name

def emit(path, payload):
    temp = path.with_suffix('.tmp')
    temp.write_text(json.dumps(payload, ensure_ascii=False, separators=(',',':'),allow_nan=False),encoding='utf8')
    temp.replace(path)

def build(atlas, root, snapshot, output):
    data = json.loads(atlas.read_text())
    works = pq.read_table(root/'school_trends/works.parquet').to_pylist()
    src = pq.read_table(root/'journal_trends/work_journals.parquet').to_pylist()
    index = {r['wid']: r for r in src}
    if len(src)!=len(index) or len(works)!=len(index) or len(works)!=len(data['papers']):
        raise ValueError('The source table and the national atlas must contain one row per work.')
    works.sort(key=lambda r:r['row_index'])
    with (snapshot/'issn.csv').open(encoding='utf-8-sig',newline='') as stream:
        serials={row['issn'] for row in csv.DictReader(stream)}
    metadata=json.loads((snapshot/'metadata.json').read_text())
    stamp=date.fromisoformat(metadata['snapshot_date']).isoformat()
    if not serials or any(not ISSN.fullmatch(v) for v in serials):raise ValueError('Invalid SCIE ISSN file')
    groups=defaultdict(list)
    for r in src:
        if r['journal_key'] and r['source_type']=='journal':groups[r['journal_key']].append(r)
    entries={}; publishers={}; codes={}
    for key,rows in sorted(groups.items()):
        if len(rows)<MIN_WORKS: continue
        # A changing/missing host on individual records must not split a single journal.
        primary = [r for r in rows if r['publisher_group_name']]
        sources = Counter(publisher_for(r) for r in (primary or rows))
        sources.pop((None,None), None)
        pub_id,pub_name = sources.most_common(1)[0][0] if sources else (None,None)
        if pub_id: publishers[pub_id]=pub_name
        if key in KNOWN:
            item=dict(KNOWN[key])
        else:
            title=Counter(r['journal_title'] for r in rows if r['journal_title']).most_common(1)[0][0]
            code=opaque_key(key,'j')
            item=dict(id=code,title=title,groups=[],publisher=pub_id)
        if item['id'] in entries:raise ValueError('Public journal identifier collision')
        codes[key]=item['id'];entries[item['id']]=item
    statuses=Counter(); good=set()
    for i,r in enumerate(works):
        row=data['papers'][i]
        source=index[r['wid']]
        base=[r['year'],r['text_topic'],r['stat_flags'],r['title_mode'],r['units'],r['keywords'],r['citation_topic']]
        if i!=r['row_index'] or source['paper_index']!=i or row[:7]!=base or r['year']!=source['year']:
            raise ValueError(f'National paper order differs at row {i}')
        key=source['journal_key'] if source['source_type']=='journal' else None
        code=codes.get(key,0) if key else None
        identifiers={v for v in [source.get('issn_l'),*(source.get('issn_list') or [])] if v and ISSN.fullmatch(v)}
        matched=(int(bool(identifiers & serials)) if key and identifiers else None)
        status=matched if code else None
        if status==1:good.add(code)
        statuses[(bool(code),matched)]+=1
        groups_here=entries[code]['groups'] if code else ()
        bits=int(bool(row[2]&1 or 'aps' in groups_here)) | (2 if 'epj' in groups_here else 0)
        data['papers'][i]=base+[bits,code,status]
    data['venues']={'groups':GROUP_LABELS,'journals':sorted(entries.values(),key=lambda v:v['id']),
                    'publishers':dict(sorted(publishers.items(),key=lambda p:p[1].casefold())),
                    'scie':{'as_of':stamp,'journals':sorted(good)},'method':'observed-issn-v1'}
    emit(output,data)
    for last in (2025,2026):
        papers=[p for p in data['papers'] if p[0]<=last]
        for scie_only in (False,True):
            counts=Counter(p[8] for p in papers if p[8] and (not scie_only or p[9]==1))
            eligible={k:n for k,n in counts.items() if n>=MIN_WORKS}
            print(last,'SCIE' if scie_only else 'all journals',len(papers),len(eligible),sum(eligible.values()))
    print('Source coverage (public journal present, snapshot match):',dict(statuses))

if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__)
    for name in ['atlas','root','snapshot','output']: ap.add_argument(name,type=Path)
    a=ap.parse_args()
    build(a.atlas,a.root,a.snapshot,a.output)
