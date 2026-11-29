"""Execute cumulative P1–P3, authenticate before parsing; publish only validated results."""
import argparse,csv,io,json,platform,sys,resource,shutil,hashlib
from pathlib import Path
from .provenance import authenticate,file_digest,rows,require,SourceStore
from .schema import Authority,canonical_csv,read_canonical
from .p2 import Inputs,chronology,tariffs,ebss,UNITS
from .preflight import rss_bytes
from .p3 import bus_admin,grant_rules,need_descriptives,UNITS as P3_UNITS
from .run_p2 import calculate as calculate_p2

def text_csv(records):
    b=io.StringIO(newline=''); w=csv.DictWriter(b,fieldnames=list(records[0]),lineterminator='\n'); w.writeheader(); w.writerows(records); return b.getvalue().encode()

def calculate(inp,auth,registry):
    outputs,p2=calculate_p2(inp,auth,registry); allrecords=[]; checks=[]; counts={}
    for a,f in [('A04',bus_admin),('A05',grant_rules),('A06',need_descriptives)]:
        records,ck=auth.dispatch(a,{a:f},inp); require(all(x.active_id==a for x in records),'unexpected module ID'); allrecords.extend(records); checks.extend(ck); counts[a]=len(records)
    data=canonical_csv(allrecords,auth,registry,P3_UNITS); require(data==canonical_csv(read_canonical(data,auth,registry,P3_UNITS),auth,registry,P3_UNITS),'P3 round trip failed'); outputs['canonical_P3.csv']=data
    lineage=[]
    for a,s,role,target in [('A04','BUS_Grant_Quotes_and_Adoption_v1_2.csv','benchmark','15 workbook cells'),('A04','Official_Fiscal_and_Usage_Memoranda_v1_1.csv','reported vintage','BUS_Y2 revised monthly update'),('A04','Final_Model_Design_Specification_v3_0_20261127.docx','reported vintage','Section 1 contemporary Year 2 report'),('A05','V13_Restricted_Estimand_and_Equation_Contract.csv','rule qualification','EST04; post 23 October 2023; no aggregate'),('A05','active_model_contract.csv','controlling rule','A05; amounts and retention'),('A06','need_2026_metadata.ods','metadata','Metadata sheet; flags and period definitions'),('A06','NEED_50k_Annual_Valid_Sample_Descriptives_v1_2.csv','benchmark','8 annual records'),('A06','NEED_Paired_2021_2024_Sample_Change_v1_2.csv','benchmark','2 paired records')]:
        r,_=inp.get(a,s); lineage.append(dict(active_id=a,target=target,role=role,source_archive=r['chain'],data_sha256=r['sha256']))
    outputs['P3_lineage.csv']=text_csv(lineage)
    return outputs,dict(P2=p2,P3=dict(numeric_rows=len(allrecords),module_counts=counts,checks=checks))

def main():
    p=argparse.ArgumentParser(); p.add_argument('--design',type=Path,required=True); p.add_argument('--run',type=Path,required=True); p.add_argument('--require-mac',action='store_true'); a=p.parse_args(); base=Path(__file__).resolve().parents[2]
    require(sys.version_info[:3] in ((3,13,5),(3,13,16)),'unsupported Python patch'); native=platform.system()=='Darwin' and platform.machine()=='arm64'; require(not a.require_mac or native,'native mac ARM64 required'); require(a.run.parent.is_dir() and shutil.disk_usage(a.run.parent).free>=2*1024**3,'disk gate'); require(not a.run.exists(),'fresh run required')
    require(file_digest(base/'config/source_map_p3.csv')=='1e2aac48dee7f51904dc016b09f76bfd1b43261a30b7007e41683f7782f3efc4','source map pin mismatch')
    if sys.platform=='linux':
        soft,hard=resource.getrlimit(resource.RLIMIT_AS); cap=8*1024**3; resource.setrlimit(resource.RLIMIT_AS,(min(cap,hard) if hard!=-1 else cap,hard))
    reg,rep=authenticate(a.design,base/'config/source_map_p3.csv',base/'contracts',a.run)
    auth=Authority(rows((base/'contracts/active_model_contract.csv').read_bytes())); inp=Inputs(SourceStore(a.run,reg)); outputs,stats=calculate(inp,auth,reg); outputs2,stats2=calculate(inp,auth,reg); require(outputs==outputs2 and stats==stats2,'repeat mismatch')
    prev=json.loads((base/'evidence/P2_development_report.json').read_text())['outputs']; require(all(hashlib.sha256(outputs[k]).hexdigest()==v for k,v in prev.items()),'P2 regression mismatch')
    rep.update(stats); rep.update(status='PASS_P3_MAC' if native else 'PASS_P3_DEVELOPMENT',python=platform.python_version(),platform=platform.platform(),peak_rss_bytes=rss_bytes(),repeat_in_process='byte-identical',scientific_modules=[f'A{i:02}' for i in range(1,7)],outputs={k:hashlib.sha256(v).hexdigest() for k,v in outputs.items()}); require(rep['peak_rss_bytes']<8*1024**3,'memory gate')
    temp=a.run/'staging'; temp.mkdir()
    for k,v in outputs.items(): (temp/k).write_bytes(v)
    (temp/'source_registry.json').write_text(json.dumps(reg,indent=2)+'\n'); (temp/'P3_report.json').write_text(json.dumps(rep,indent=2)+'\n'); temp.rename(a.run/'results'); print(json.dumps(rep,indent=2))
if __name__=='__main__': main()
