#!/usr/bin/env python3
"""Re-render original production T1–T5/F1–F5 from verified numerical results.
Not the final manuscript layout or private evidence supplements. Local use only.
"""
import argparse,json,sys
from pathlib import Path
BASE=Path(__file__).resolve().parent;sys.path.insert(0,str(BASE/'src'))
from household_incidence import p7
from household_incidence.provenance import require,digest,rows
class Input:
    def __init__(self,root):
        self.expected=json.loads((BASE/'metadata/output_hashes.json').read_text());self.data={k:(root/k).read_bytes() for k in self.expected};require({k:digest(v) for k,v in self.data.items()}==self.expected,'numerical output mismatch')
        self.contract=rows((BASE/'contracts/manuscript_output_contract.csv').read_bytes());self.canon=[r for i in range(2,7) for r in self.table(f'canonical_P{i}.csv')];require(len(self.canon)==3133,'canonical count mismatch')
    def table(self,name):return rows(self.data[name])
    def a(self,id,**kw):return p7.pick(self.canon,active_id=id,**kw)
def main():
    a=argparse.ArgumentParser(description=__doc__);a.add_argument('--results',type=Path,required=True);a.add_argument('--out',type=Path,required=True);a=a.parse_args();require(not a.out.exists(),'fresh output directory required');p7.versions();i=Input(a.results);w=p7.Writer(a.out,i);p7.main_tables(w,i);p7.main_figures(w,i)
    actual={str(p.relative_to(a.out)):digest(p.read_bytes()) for p in a.out.rglob('*') if p.is_file()};expected=json.loads((BASE/'metadata/production_display_hashes.json').read_text());require(actual==expected,'production display hash mismatch (platform/fonts may differ); inspect rather than accepting)');(a.out/'verification.json').write_text(json.dumps({'status':'PASS','matched':len(actual),'scope':'original production displays, not final manuscript graphics'},indent=2)+'\n');print('PASS',len(actual),'production display files')
if __name__=='__main__':main()
