"""Execute cumulative P1–P4, authenticate before parsing; publish only validated results."""
import argparse,csv,io,json,platform,sys,resource,shutil,hashlib
from pathlib import Path
from .provenance import authenticate,file_digest,rows,require,SourceStore
from .schema import Authority,canonical_csv,read_canonical
from .p2 import Inputs,chronology,tariffs,ebss,UNITS
from .preflight import rss_bytes
from .p3 import bus_admin,grant_rules,need_descriptives,UNITS as P3_UNITS
from .run_p3 import calculate as calculate_p3,text_csv
from .p4 import acquisition,scenarios,rule_comparisons,UNITS as P4_UNITS,PAIR,SRC,MID,END

def calculate(inp,auth,registry):
    outputs,prev=calculate_p3(inp,auth,registry); allrecords=[]; checks=[]; counts={}
    for a,f,name in [('A07',acquisition,'A07_price_pairs.csv'),('A08',scenarios,'A08_charging_scenarios.csv'),('A09',rule_comparisons,'A09_entitlement_comparisons.csv')]:
        records,ck,detail=auth.dispatch(a,{a:f},inp); require(all(x.active_id==a for x in records),'unexpected module ID'); allrecords.extend(records); checks.extend(ck); counts[a]=len(records); outputs[name]=text_csv(detail)
    data=canonical_csv(allrecords,auth,registry,P4_UNITS); require(data==canonical_csv(read_canonical(data,auth,registry,P4_UNITS),auth,registry,P4_UNITS),'P4 round trip failed'); outputs['canonical_P4.csv']=data
    lineage=[]
    for a,s,role,target,loc in [('A07',PAIR,'reported prices and benchmark','all seven pairs','CSV rows 2–8; original URLs and dates retained'),('A08',SRC,'archived inputs','all charging scenarios and threshold pairs','SRC03–07; SRC08 separate used anchor'),('A08',PAIR,'acquisition premium','residual thresholds','C24_YES'),('A08','Pilot_Input_and_Source_Register_v1_4.csv','historical input provenance','petrol and home rates','petrol_price_2024; electricity_2024_cap_average'),('A08','nts0901.xlsx','raw mileage','equal-distance mileage anchors','NTS0901a_fuel_type_mileage!A29,B29,F29'),('A08','NTS_England_Mileage_by_Fuel_2021_2024_v1_2.csv','benchmark','mileage anchors','2024 petrol and battery_electric'),('A08',MID,'rounded benchmark','18 midpoint scenarios','rows 2–19'),('A08',END,'rounded benchmark','8 home efficiency endpoints','rows 2–9'),('A08','active_model_contract.csv','controlling rule','72 endpoint scenarios and 10 threshold pairs','A08'),('A08','B05_2024_Used_Car_Reference_v2_2.csv','nonadditive reference','used valuation only','rows 2–3'),('A09','active_model_contract.csv','controlling rule','adjacent entitlement comparisons','A09; month-level dates and price ceilings'),('A09',SRC,'archived rule provenance','PiCG chronology','SRC11'),('A09',PAIR,'grant inclusion evidence','legacy and December 2021 rules','C21_ELITE; C22_GS')]:
        r,_=inp.get(a,s); lineage.append(dict(active_id=a,target=target,role=role,source_cell_or_row=loc,source_archive=r['chain'],data_sha256=r['sha256']))
    outputs['P4_lineage.csv']=text_csv(lineage); return outputs,dict(**prev,P4=dict(numeric_rows=len(allrecords),module_counts=counts,checks=checks))

def main():
    p=argparse.ArgumentParser(); p.add_argument('--design',type=Path,required=True); p.add_argument('--run',type=Path,required=True); p.add_argument('--require-mac',action='store_true'); a=p.parse_args(); base=Path(__file__).resolve().parents[2]
    require(sys.version_info[:3] in ((3,13,5),(3,13,16)),'unsupported Python patch'); native=platform.system()=='Darwin' and platform.machine()=='arm64'; require(not a.require_mac or native,'native mac ARM64 required'); require(a.run.parent.is_dir() and shutil.disk_usage(a.run.parent).free>=2*1024**3,'disk gate'); require(not a.run.exists(),'fresh run required')
    require(file_digest(base/'config/source_map_p4.csv')=='9897a9fee23a1976c64c2eaac0ce1fb872e670a1db886bbed276ecfd15b2afd9','source map pin mismatch')
    if sys.platform=='linux':
        soft,hard=resource.getrlimit(resource.RLIMIT_AS); cap=8*1024**3; resource.setrlimit(resource.RLIMIT_AS,(min(cap,hard) if hard!=-1 else cap,hard))
    reg,rep=authenticate(a.design,base/'config/source_map_p4.csv',base/'contracts',a.run)
    auth=Authority(rows((base/'contracts/active_model_contract.csv').read_bytes())); inp=Inputs(SourceStore(a.run,reg)); outputs,stats=calculate(inp,auth,reg); outputs2,stats2=calculate(inp,auth,reg); require(outputs==outputs2 and stats==stats2,'repeat mismatch')
    prev=json.loads((base/'evidence/P3_development_report.json').read_text())['outputs']; require(all(hashlib.sha256(outputs[k]).hexdigest()==v for k,v in prev.items()),'P3 regression mismatch')
    rep.update(stats); rep.update(status='PASS_P4_MAC' if native else 'PASS_P4_DEVELOPMENT',python=platform.python_version(),platform=platform.platform(),peak_rss_bytes=rss_bytes(),repeat_in_process='byte-identical',scientific_modules=[f'A{i:02}' for i in range(1,10)],outputs={k:hashlib.sha256(v).hexdigest() for k,v in outputs.items()}); require(rep['peak_rss_bytes']<8*1024**3,'memory gate')
    temp=a.run/'staging'; temp.mkdir()
    for k,v in outputs.items(): (temp/k).write_bytes(v)
    (temp/'source_registry.json').write_text(json.dumps(reg,indent=2)+'\n'); (temp/'P4_report.json').write_text(json.dumps(rep,indent=2)+'\n'); temp.rename(a.run/'results'); print(json.dumps(rep,indent=2))
if __name__=='__main__': main()
