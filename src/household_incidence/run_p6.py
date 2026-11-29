"""Execute cumulative P1–P6, authenticate before parsing; publish only validated results."""
import argparse,csv,io,json,platform,sys,resource,shutil,hashlib
from pathlib import Path
from .provenance import authenticate,file_digest,rows,require,SourceStore
from .schema import Authority,canonical_csv,read_canonical
from .p2 import Inputs,chronology,tariffs,ebss,UNITS
from .preflight import rss_bytes
from .p3 import bus_admin,grant_rules,need_descriptives,UNITS as P3_UNITS
from .run_p3 import calculate as calculate_p3,text_csv
from .p4 import acquisition,scenarios,rule_comparisons,UNITS as P4_UNITS,PAIR,SRC,MID,END

from .run_p4 import calculate as calculate_p4
from .p5 import settlements,deployment,vat,wholesale,UNITS as P5_UNITS

from .run_p5 import calculate as calculate_p5
from .p6 import expenditure,financing,UNITS as P6_UNITS

def calculate(inp,auth,registry):
    outputs,prev=calculate_p5(inp,auth,registry); allrecords=[];checks=[];counts={}; metrics={}
    for a,f in [('A14',expenditure),('A15',financing)]:
        records,ck,detail,metric=auth.dispatch(a,{a:f},inp);require(all(x.active_id==a for x in records),'unexpected module ID');allrecords.extend(records);checks.extend(ck);counts[a]=len(records);metrics[a]=metric
        for name,table in detail.items():outputs[name]=text_csv(table)
    data=canonical_csv(allrecords,auth,registry,P6_UNITS);require(data==canonical_csv(read_canonical(data,auth,registry,P6_UNITS),auth,registry,P6_UNITS),'P6 round trip failed');outputs['canonical_P6.csv']=data
    lineage=[dict(active_id=r['active_id'],role=r['role'],source_archive=r['chain'],data_sha256=r['sha256']) for r in registry if r['active_id'] in ('A14','A15')]
    outputs['P6_lineage.csv']=text_csv(lineage)
    return outputs,dict(**prev,P6=dict(numeric_rows=len(allrecords),module_counts=counts,checks=checks,metrics=metrics))

def main():
    p=argparse.ArgumentParser(); p.add_argument('--design',type=Path,required=True); p.add_argument('--run',type=Path,required=True); p.add_argument('--require-mac',action='store_true'); a=p.parse_args(); base=Path(__file__).resolve().parents[2]
    require(sys.version_info[:3] in ((3,13,5),(3,13,16)),'unsupported Python patch'); native=platform.system()=='Darwin' and platform.machine()=='arm64'; require(not a.require_mac or native,'native mac ARM64 required'); require(a.run.parent.is_dir() and shutil.disk_usage(a.run.parent).free>=2*1024**3,'disk gate'); require(not a.run.exists(),'fresh run required')
    require(file_digest(base/'config/source_map_p5.csv')=='6a42318e86929985802b7606a49ea6e2c93eb40ecc3e28af3eab73d2fab16ebe','source map pin mismatch')
    if sys.platform=='linux':
        soft,hard=resource.getrlimit(resource.RLIMIT_AS); cap=8*1024**3; resource.setrlimit(resource.RLIMIT_AS,(min(cap,hard) if hard!=-1 else cap,hard))
    reg,rep=authenticate(a.design,base/'config/source_map_p5.csv',base/'contracts',a.run)
    auth=Authority(rows((base/'contracts/active_model_contract.csv').read_bytes())); inp=Inputs(SourceStore(a.run,reg)); outputs,stats=calculate(inp,auth,reg); outputs2,stats2=calculate(inp,auth,reg); require(outputs==outputs2 and stats==stats2,'repeat mismatch')
    prev=json.loads((base/'evidence/P5_development_report.json').read_text())['outputs']; require(all(hashlib.sha256(outputs[k]).hexdigest()==v for k,v in prev.items()),'P5 regression mismatch')
    rep.update(stats); rep.update(status='PASS_P6_MAC' if native else 'PASS_P6_DEVELOPMENT',python=platform.python_version(),platform=platform.platform(),peak_rss_bytes=rss_bytes(),repeat_in_process='byte-identical',scientific_modules=[f'A{i:02}' for i in range(1,16)],outputs={k:hashlib.sha256(v).hexdigest() for k,v in outputs.items()}); require(rep['peak_rss_bytes']<8*1024**3,'memory gate')
    temp=a.run/'staging'; temp.mkdir()
    for k,v in outputs.items(): (temp/k).write_bytes(v)
    (temp/'source_registry.json').write_text(json.dumps(reg,indent=2)+'\n'); (temp/'P6_report.json').write_text(json.dumps(rep,indent=2)+'\n'); temp.rename(a.run/'results'); print(json.dumps(rep,indent=2))
if __name__=='__main__': main()
