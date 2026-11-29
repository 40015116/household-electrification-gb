"""Execute P2 only, authenticate before parsing; publish only validated results."""
import argparse,csv,io,json,platform,sys,resource,shutil,hashlib
from pathlib import Path
from .provenance import authenticate,file_digest,rows,require,SourceStore
from .schema import Authority,canonical_csv,read_canonical
from .p2 import Inputs,chronology,tariffs,ebss,UNITS
from .preflight import rss_bytes

def text_csv(records):
    b=io.StringIO(newline=''); w=csv.DictWriter(b,fieldnames=list(records[0]),lineterminator='\n'); w.writeheader(); w.writerows(records); return b.getvalue().encode()

def calculate(inp,auth,registry):
    policy=auth.dispatch('A01',{'A01':chronology},inp)
    bills,c1=auth.dispatch('A02',{'A02':tariffs},inp); support,c2=auth.dispatch('A03',{'A03':ebss},inp)
    canonical=canonical_csv(bills+support,auth,registry,UNITS)
    require(canonical==canonical_csv(read_canonical(canonical,auth,registry,UNITS),auth,registry,UNITS),'round trip failed')
    lineage=[]
    for a,s,role,targets in [('A02','Household_Incidence_2021H1_Ofgem_Validation_v0_9.csv','benchmark','2021 cap and rounding residual'),('A02','Household_Incidence_2022Q4_Reconciliation_v0_8.csv','benchmark and EPG source rates','2022 cap, EPG, cap minus EPG'),('A02','Default_tariff_cap_level_v1.13.xlsx','Eastern standing charges C23,G23; 5% VAT','2022 Eastern EPG and cap minus EPG'),('A03','EBSS_GB_Administrative_Ledger_v1_2.csv','benchmark','EBSS ledger'),('A03','EBSS_GB_By_Meter_Type_v1_2.csv','benchmark','EBSS meter categories and residual')]:
        r,_=inp.get(a,s); lineage.append(dict(active_id=a,target=targets,role=role,source_archive=r['chain'],data_sha256=r['sha256']))
    return {'canonical_P2.csv':canonical,'A01_policy_chronology.csv':text_csv(policy),'P2_lineage.csv':text_csv(lineage)},dict(policy_rows=len(policy),numeric_rows=len(bills)+len(support),A02_rows=len(bills),A03_rows=len(support),checks=c1+c2)

def main():
    p=argparse.ArgumentParser(); p.add_argument('--design',type=Path,required=True); p.add_argument('--run',type=Path,required=True); p.add_argument('--require-mac',action='store_true'); a=p.parse_args(); base=Path(__file__).resolve().parents[2]
    require(sys.version_info[:3] in ((3,13,5),(3,13,16)),'unsupported Python patch'); native=platform.system()=='Darwin' and platform.machine()=='arm64'; require(not a.require_mac or native,'native mac ARM64 required'); require(a.run.parent.is_dir() and shutil.disk_usage(a.run.parent).free>=2*1024**3,'disk gate'); require(not a.run.exists(),'fresh run required')
    require(file_digest(base/'config/source_map.csv')=='2a777712e55a9869382c8c4b2e8bb17da9a226fdb3d3a7a843cc0a264c123def','source map pin mismatch')
    if sys.platform=='linux':
        soft,hard=resource.getrlimit(resource.RLIMIT_AS); cap=8*1024**3; resource.setrlimit(resource.RLIMIT_AS,(min(cap,hard) if hard!=-1 else cap,hard))
    reg,rep=authenticate(a.design,base/'config/source_map.csv',base/'contracts',a.run)
    auth=Authority(rows((base/'contracts/active_model_contract.csv').read_bytes())); inp=Inputs(SourceStore(a.run,reg)); outputs,stats=calculate(inp,auth,reg); outputs2,stats2=calculate(inp,auth,reg); require(outputs==outputs2 and stats==stats2,'repeat mismatch')
    rep.update(stats); rep.update(status='PASS_P2_MAC' if native else 'PASS_P2_DEVELOPMENT',python=platform.python_version(),platform=platform.platform(),peak_rss_bytes=rss_bytes(),repeat_in_process='byte-identical',scientific_modules=['A01','A02','A03'],outputs={k:hashlib.sha256(v).hexdigest() for k,v in outputs.items()}); require(rep['peak_rss_bytes']<8*1024**3,'memory gate')
    temp=a.run/'staging'; temp.mkdir()
    for k,v in outputs.items(): (temp/k).write_bytes(v)
    (temp/'source_registry.json').write_text(json.dumps(reg,indent=2)+'\n'); (temp/'P2_report.json').write_text(json.dumps(rep,indent=2)+'\n'); temp.rename(a.run/'results'); print(json.dumps(rep,indent=2))
if __name__=='__main__': main()
