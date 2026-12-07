"""Attach annual counts of distinct identified publishing researchers, using aggregate input only."""
from pathlib import Path
import argparse
import json
import pandas as pd

def apply_sizes(source, dest):
    rates=pd.read_parquet(source).set_index(['year','unit','sample'],verify_integrity=True)
    lookup={(year,unit,sample):(int(row.linked),int(row.attributed),int(row.authors))
            for (year,unit,sample),row in rates.iterrows()}
    from export_stemm_atlas import write_json
    maxima={'linked':0,'perAuthor':0}
    for path in sorted(dest.glob('m*-*conf-*.json')):
        frame=json.loads(path.read_text())
        for node in frame['nodes']:
            key=(frame['year'],'registry:'+node['schoolCode']+'|'+node['dept'],frame['sample'])
            linked,attributed,authors=lookup[key]
            assert linked==node['linked'] and 0<=attributed<=linked and ((attributed==0)==(authors==0))
            ratio=attributed/authors if authors else None
            node.update(activeAuthors=authors,attributedPapers=attributed,perAuthor=ratio)
            maxima['linked']=max(maxima['linked'],linked)
            maxima['perAuthor']=max(maxima['perAuthor'],ratio or 0)
        write_json(path,frame)
    path=dest/'manifest.json'
    manifest=json.loads(path.read_text())
    manifest['sizeMax']=maxima
    write_json(path,manifest)
    print('공통 면적 척도',maxima)
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('annual',type=Path);p.add_argument('public_data',type=Path)
    args=p.parse_args();apply_sizes(args.annual,args.public_data)
