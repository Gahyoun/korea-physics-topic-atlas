"""Publish the observed annual induced edges between medical-college papers."""
import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import sparse

from export_paper_galaxy import coupling, save


def export(base, directory):
    for sample in ('with_conf','without_conf'):
        model=base/'models/m1'/sample
        works=pd.read_parquet(model/'work_axes.parquet',columns=['wid','year','g2'])
        full=coupling(model/'checkpoints',works)
        index=pd.Index(works.wid)
        for year in range(2014,2026):
            frame=json.loads((directory/f'{sample}-{year}.json').read_text())
            scope=json.loads((directory/f'scopes-{year}.json').read_text())
            wids=[p[0] for p in frame['papers']]
            medical=np.flatnonzero([len(scope['papers'][w])>1 for w in wids])
            selected=index.get_indexer([wids[i] for i in medical])
            assert np.all(selected>=0) and np.all(works.year.to_numpy()[selected]==year)
            induced=sparse.triu(full[selected,:][:,selected],k=1,format='coo')
            edges=[[int(medical[a]),int(medical[b]),round(float(w),7)]
                   for a,b,w in zip(induced.row,induced.col,induced.data)]
            assert all(a<b and 0<w<=1.000001 for a,b,w in edges)
            save(directory/f'medicine-edges-{sample}-{year}.json',dict(year=year,sample=sample,medicalPapers=len(medical),edges=edges))
        print(sample,'12 medical subnetworks',flush=True)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('base',type=Path)
    parser.add_argument('galaxy_directory',type=Path)
    args=parser.parse_args()
    export(args.base,args.galaxy_directory)
