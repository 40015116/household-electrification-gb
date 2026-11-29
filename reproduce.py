#!/usr/bin/env python3
"""Archive-independent exact-input reproduction. No download or rights bypass."""
import argparse,json,sys,csv,os,platform,tempfile
from pathlib import Path
BASE=Path(__file__).resolve().parent
sys.path.insert(0,str(BASE/'src'))
from household_incidence import p2,p3,p4,p5,p6
from household_incidence.provenance import require,digest,rows
from household_incidence.schema import Authority,canonical_csv
from household_incidence.run_p2 import text_csv
from household_incidence.run_p6 import calculate
REG=json.loads((BASE/'metadata/registry.json').read_text())
HASHES=json.loads((BASE/'metadata/output_hashes.json').read_text())
MODULE_HASHES=json.loads((BASE/'metadata/module_hashes.json').read_text())
INVENTORY=rows((BASE/'metadata/input_inventory.csv').read_bytes())
MODULES={a:(f,u) for group, u in [([('A01',p2.chronology),('A02',p2.tariffs),('A03',p2.ebss)],p2.UNITS),([('A04',p3.bus_admin),('A05',p3.grant_rules),('A06',p3.need_descriptives)],p3.UNITS),([('A07',p4.acquisition),('A08',p4.scenarios),('A09',p4.rule_comparisons)],p4.UNITS),([('A10',p5.settlements),('A11',p5.deployment),('A12',p5.vat),('A13',p5.wholesale)],p5.UNITS),([('A14',p6.expenditure),('A15',p6.financing)],p6.UNITS)] for a,f in group}
class Store:
    registry=REG
    def __init__(self,external):self.external=external;self.used=set()
    def read(self,a,chain):
        hits=[r for r in REG if r['active_id']==a and json.loads(r['chain'])==list(chain)]
        require(len(hits)==1,'unadmitted source request');r=hits[0];rel=r['local_path'];self.used.add(rel)
        p=BASE/'inputs'/rel
        if not p.is_file() and self.external is not None:p=self.external/rel
        require(p.is_file() and not p.is_symlink(),'missing exact input: '+rel)
        b=p.read_bytes();require(len(b)==int(r['bytes']) and digest(b)==r['sha256'],'source hash mismatch: '+rel);return b
    def preflight(self,ids):
        missing=[]
        for r in INVENTORY:
            if not set(r['modules'].split(';'))&set(ids):continue
            rel=r['input_path'];p=BASE/'inputs'/rel
            if not p.is_file() and self.external is not None:p=self.external/rel
            if not p.is_file():missing.append(rel)
            else:require(not p.is_symlink() and p.stat().st_size==int(r['bytes']) and digest(p.read_bytes())==r['sha256'],'invalid input '+rel)
        require(not missing,'Missing exact inputs (no outputs generated):\n'+'\n'.join(missing))
def main():
    ap=argparse.ArgumentParser(description=__doc__);ap.add_argument('--external',type=Path);ap.add_argument('--out',type=Path,required=True);ap.add_argument('--modules',nargs='+',choices=sorted(MODULES));args=ap.parse_args()
    require(sys.version_info[:3] in ((3,13,5),(3,13,16)),'use pinned Python 3.13.5 or 3.13.16');require(not args.out.exists(),'fresh output directory required')
    ids=args.modules or sorted(MODULES);require(len(ids)==len(set(ids)),'duplicate module');s=Store(args.external);s.preflight(ids);inp=p2.Inputs(s);auth=Authority(rows((BASE/'contracts/active_model_contract.csv').read_bytes()))
    if args.modules is None:
        out,checks=calculate(inp,auth,REG); actual={k:digest(v) for k,v in out.items()};require(actual==HASHES,'full frozen output mismatch'); mode='full numerical pipeline';count=len(out)
    else:
        out={};actual={};checks={};mode='selected modules, canonical rows only'
        for a in ids:
            f,u=MODULES[a];r=auth.dispatch(a,{a:f},inp)
            b=text_csv(r) if a=='A01' else canonical_csv(r[0],auth,REG,u);h=digest(b);require(h==MODULE_HASHES[a],'canonical module mismatch '+a);out[a+'.csv']=b;actual[a]=h;checks[a]=[] if a=='A01' else r[1]
        count=len(out)
    args.out.mkdir(parents=True)
    for k,v in out.items():(args.out/k).write_bytes(v)
    report={'status':'PASS','mode':mode,'modules':ids,'output_count':count,'hashes':actual,'distinct_inputs_read':len(s.used),'python':platform.python_version(),'checks':checks,'scope':'Exact supplied inputs; imported historical estimates are not refitted; no redistribution authority.'}
    (args.out/'verification.json').write_text(json.dumps(report,indent=2)+'\n');print(mode,': PASS',count,'outputs;',len(s.used),'distinct input files')
if __name__=='__main__':main()
