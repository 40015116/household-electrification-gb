"""A10–A13: administrative settlements, restricted project/installation descriptions,
conditional VAT partitions, and verified (not refitted) wholesale associations."""
import csv,io,json,zipfile,hashlib,calendar,math
from collections import defaultdict,Counter
from datetime import date,datetime
from decimal import Decimal as D,localcontext
from .provenance import require,check_zip,rows,digest
from .schema import Record
from .p2 import near
A10='A10'; A11='A11'; A12='A12'; A13='A13'
LCCC='actual_cfd_generation_and_avoided_ghg_emissions.csv'
ATTR='Household_Incidence_LCCC_Attribution_2021_2024_v1_0.csv'
ROUND='Household_Incidence_LCCC_2021_2024_Project_Round_Summary_v0_6.csv'
CROSS='Household_Incidence_LCCC_REPD_CfD_Unit_Crosswalk_v1_3.csv'
ASSET='Household_Incidence_LCCC_REPD_Asset_Summary_v1_3.csv'
AR4='LCCC_AR4_Settlement_Year_Check_v1_7.csv'; AWARDS='AR4_2023_24_Award_to_REPD_LCCC_Check_v1_7.csv'
COHORT='Household_Incidence_REPD_2021_2024_Cohort_Quality_Review_v1_3.csv'
Q4='REPD Publication Q4 2024.csv'; Q3='REPD_Publication_Q3_2024.csv'; SEP='renewable-energy-planning-database-september-2020-update.csv'
LEGAL='VAT_Legal_Eligibility_Register_v2_1.csv'; VATBENCH='VAT_Fixed_Cohort_Illustrative_Scenarios_v2_1.csv'
SENS='B09_Matched_Sensitivity_Results_v1_6.csv'; MARKET='market_impact_renewables.csv'
ROUNDS=('Investment Contract','Allocation Round 1','Allocation Round 2','Allocation Round 3','Allocation Round 4')
YEARS=tuple(range(2021,2025)); COUNTRIES=('England','Scotland','Wales'); TYPES=('commercial','domestic','nondomestic','unspecified')
UNITS={}
for a,fields in [(A10,{'settlement_rows':'rows','distinct_units':'CfD units','eligible_MWh':'MWh','signed_payment':'GBP','negative_payment_rows':'rows'}),(A11,{'candidate_count':'projects','reported_capacity':'MW','solar_installations':'installations','domestic_to_comparator':'ratio'}),(A12,{k:'GBP/supply' for k in ('net_invoice','prior_vat','after_vat','household_cost_change','supplier_receipts_change','tax_receipts_change','partition_residual')}),(A13,{'beta':'GBP/MWh per forecast GW','cluster_se':'GBP/MWh per forecast GW','ci95_low':'GBP/MWh per forecast GW','ci95_high':'GBP/MWh per forecast GW','n':'observations','month_clusters':'clusters'})]:
    UNITS.update({(a,k):v for k,v in fields.items()})
def rec(a,k,r,loc,geo,pop,period,basis,comp,v,scenario,cls,reason=''):
    return Record(a,k,cls,r['chain'],json.loads(r['chain'])[-1],loc,geo,pop,*period,UNITS[a,k],basis,comp,None if v is None else D(v),reason,scenario,r['sha256'])
def yr(y):return (f'{y}-01-01',f'{y}-12-31',f'calendar {y}')
def dec(s):
    v=D(s.replace(',',''));require(v.is_finite(),'nonfinite source value');return v
def tagged(x,r,loc):return dict(x,source_archive=r['chain'],source_cell_or_row=loc,data_sha256=r['sha256'])
def indexed(seq,key):
    out={}
    for x in seq:
        k=key(x);require(k not in out,'duplicate source key '+str(k));out[k]=x
    return out
class Agg:
    def __init__(self):self.n=0;self.ids=set();self.mwh=D(0);self.gbp=D(0);self.neg=0
    def add(self,uid,mwh,gbp):self.n+=1;self.ids.add(uid);self.mwh+=mwh;self.gbp+=gbp;self.neg+=gbp<0
    def values(self):return dict(settlement_rows=self.n,distinct_units=len(self.ids),eligible_MWh=self.mwh,signed_payment=self.gbp,negative_payment_rows=self.neg)
def settlements(inp):
    r,b=inp.get(A10,LCCC); _,at=inp.table(A10,ATTR);_,rb=inp.table(A10,ROUND);_,ar=inp.table(A10,AR4)
    ag=defaultdict(Agg); tech=defaultdict(Agg); units=defaultdict(Agg); seen=set(); first={}; names={}; allfirst={}; last={}
    for x in csv.DictReader(io.StringIO(b.decode('utf-8-sig'))):
        dt=x['Settlement_Date'][:10]; y=int(dt[:4]);uid=x['CfD_ID'];rnd=x['Allocation_round']; name=x['Name_of_CfD_Unit'];allfirst[(rnd,name)]=min(dt,allfirst.get((rnd,name),dt))
        if y not in YEARS:continue
        date.fromisoformat(dt);require((dt,uid) not in seen,'duplicate daily unit');seen.add((dt,uid));require(rnd in ROUNDS,'unexpected allocation round')
        m,p=dec(x['CFD_Generation_MWh']),dec(x['CFD_Payments_GBP']);require(m>=0,'negative eligible MWh')
        for k in ('ALL',rnd):ag[y,k].add(uid,m,p)
        tech[y,rnd,x['Technology']].add(uid,m,p);units[uid].add(uid,m,p);first[uid]=min(dt,first.get(uid,dt));last[uid]=max(dt,last.get(uid,dt));names[uid]=rnd
    require(len(seen)==53843 and sum(ag[y,'ALL'].mwh for y in YEARS)==D('93800710.059') and sum(ag[y,'ALL'].gbp for y in YEARS)==D('4404989182.63'),'LCCC aggregate anchors')
    require(len(rb)==24 and len(at)==len(tech),'settlement benchmark inventory'); out=[]; rd=[]; td=[]
    for x in rb:
        y=int(x['calendar_year']);k=x['allocation_round'];g=ag[y,k];v=g.values();require((g.n,len(g.ids),g.neg)==tuple(int(x[t]) for t in ('settlement_rows','distinct_CfD_IDs','negative_payment_rows')),'round count benchmark')
        near(g.mwh/1000,dec(x['CfD_generation_GWh']),'0.0000005');near(g.gbp/1000000,dec(x['net_CfD_payments_GBP_million']),'0.0000005')
        loc=f'All daily rows with settlement year={y}, round={k}';rd.append(tagged(dict(calendar_year=y,allocation_round=k,**v),r,loc))
        for field,val in v.items():out.append(rec(A10,field,r,loc,'GB','CfD eligible settlement units',yr(y),'nominal signed payments; positive to generator','administrative accounting; not physical generation or household levy',val,k,'derived_administrative'))
    for x in at:
        y=int(x['calendar_year']);k=x['allocation_round'];t=x['technology'];g=tech[y,k,t];require((g.n,len(g.ids),g.neg)==tuple(int(x[q]) for q in ('settlement_rows','distinct_cfd_unit_ids','negative_payment_rows')),'technology count benchmark');near(g.mwh,dec(x['eligible_generation_MWh']),'0.0005');near(g.gbp,dec(x['net_cfd_payments_GBP']),'0.005');loc=f'All daily rows with year={y}, round={k}, technology={t}';td.append(tagged(dict(calendar_year=y,allocation_round=k,technology=t,**g.values(),award_vintage_class=x['award_vintage_class']),r,loc))
        for field,val in g.values().items():out.append(rec(A10,field,r,loc,'GB','CfD eligible settlement units by technology',yr(y),'nominal signed payments; positive to generator','administrative accounting; not physical generation or household levy',val,k+' | '+t,'derived_administrative'))
    require(len(ar)==6 and all(ag[int(x['calendar_year']),'Allocation Round 4'].n==int(x['AR4_daily_settlement_rows'])==0 and dec(x['AR4_eligible_settled_MWh'])==dec(x['AR4_net_signed_payment_GBP'])==0 for x in ar if int(x['calendar_year']) in YEARS),'AR4 benchmark')
    cr,cross=inp.table(A10,CROSS);require(set(units)=={x['CfD_ID'] for x in cross},'crosswalk unit coverage')
    for x in cross:
        uid=x['CfD_ID'];g=units[uid];near(g.mwh,dec(x['CfD-settled MWh 2021-2024']),'0.0005');near(g.gbp,dec(x['Net CfD payments GBP 2021-2024']),'0.005');require((first[uid],last[uid],names[uid])==(x['First settlement date in 2021-2024 file'],x['Last settlement date in 2021-2024 file'],x['LCCC allocation round / contract type']),'unit chronology mismatch')
    sr,assets=inp.table(A10,ASSET)
    for x in assets:
        ids=x['Linked CfD_IDs'].split('; ');require(len(ids)==int(x['CfD-unit count linked (DO NOT sum 2024 MW across units)']),'asset unit count');near(sum(units[u].mwh for u in ids),dec(x['Eligible CfD settlement MWh 2021-2024']),'0.0005');near(sum(units[u].gbp for u in ids),dec(x['Net CfD payment GBP 2021-2024']),'0.005')
    rr,aw=inp.table(A10,AWARDS);require(len(aw)==5,'AR4 awards inventory')
    for x in aw:
        name=x['LCCC_AR4_name_candidate'];require(x['2021_2024_attributable_MWh']==x['2021_2024_household_GBP']=='NOT_IDENTIFIED','AR4 prohibited attribution');require(not name or allfirst.get(('Allocation Round 4',name))==x['LCCC_AR4_first_record'],'AR4 first settlement mismatch')
    return out,['A10 raw daily records, total and 24 round/year + technology benchmarks PASS','A10 unit and asset crosswalk numeric checks; four AR4 zero-settlement years; five candidate award checks PASS'],{'A10_year_round.csv':rd,'A10_year_round_technology.csv':td,'A10_unit_crosswalk.csv':[tagged(x,cr,f'row {i}') for i,x in enumerate(cross,2)],'A10_asset_crosswalk.csv':[tagged(x,sr,f'row {i}') for i,x in enumerate(assets,2)],'A10_AR4_awards.csv':[tagged(x,rr,f'row {i}') for i,x in enumerate(aw,2)]}

def raw_repd(inp,s,skip=0):
    r,b=inp.get(A11,s);f=io.StringIO(b.decode('cp1252'))
    for _ in range(skip):next(f)
    g=defaultdict(list)
    for x in csv.DictReader(f):
        if x.get('Ref ID','').strip():g[x['Ref ID'].strip()].append(x)
    return r,g

def repd(inp):
    r,co=inp.table(A11,COHORT); require(len(co)==90 and len({x['Ref ID'] for x in co})==90,'REPD screen inventory')
    q4r,q4=raw_repd(inp,Q4);q3r,q3=raw_repd(inp,Q3);sepr,sep=raw_repd(inp,SEP,2); classes=defaultdict(list);detail=[]
    pre='2020_PRELISTED_BUT_NOT_OPERATIONAL';post='2020_NOT_LISTED__DATE_ONLY_CANDIDATE';bad='CONTRADICTORY_PRIOR_STATUS__EXCLUDE_FROM_STRICT_TRANSITION'
    for i,x in enumerate(co,2):
        uid=x['Ref ID'];k=x['Revised 2021-2024 status-transition class'];require(k in (pre,post,bad) and x['Causal post-2020 policy attribution?']=='NOT IDENTIFIED','cohort class');require(len(q4[uid])==1,'ambiguous Q4 ID'); raw=q4[uid][0];cap=dec(x['Capacity MWelec (2024)']);require(cap>=1 and cap==dec(raw['Installed Capacity (MWelec)']) and raw['Development Status (short)'].strip()==x['Status short (2024Q4)'] and raw['Operational'].strip()==x['Operational Q4 data'],'Q4 source mismatch '+uid)
        require(bool(sep.get(uid))==(x['In September 2020 snapshot']=='yes') and bool(q3.get(uid))==(x['In Q3 2024 snapshot']=='yes'),'snapshot membership '+uid);require(2021<=datetime.strptime(raw['Operational'].strip(),'%d/%m/%Y').year<=2024,'operational date screen')
        classes[k].append(x);detail.append(tagged(dict(x,admitted_strict_screen='no' if k==bad else 'yes'),r,f'row {i}; Ref ID {uid}'))
    def count(xs):return len(xs),sum(dec(x['Capacity MWelec (2024)']) for x in xs)
    require(count(classes[pre])==(53,D('5871.90')) and count(classes[post])==(36,D('554.77')) and count(classes[bad])==(1,D('4.00')),'cohort anchors');out=[];summary=[]
    for k,xs in [('restricted_all',classes[pre]+classes[post]),(pre,classes[pre]),(post,classes[post]),(bad,classes[bad])]:
        n,mw=count(xs);loc='Quality register rows filtered by revised transition class: '+k;summary.append(tagged(dict(cohort=k,candidate_count=n,reported_capacity_MW=mw),r,loc))
        for field,v in [('candidate_count',n),('reported_capacity',mw)]:out.append(rec(A11,field,r,loc,'GB','restricted wind/solar project records >=1 MW',('2021-01-01','2024-12-31','reported operational dates 2021–24'),'Q4 2024 reported installed MW','snapshot/status comparison; not confirmed commissioning or additionality',v,k,'derived_descriptive'))
    special=[]
    for uid in ('6158','6828','4622'):
        for label,src,sr in [('September 2020',sep,sepr),('Q3 2024',q3,q3r),('Q4 2024',q4,q4r)]:
            for x in src.get(uid,[]):special.append(tagged(dict(ref_id=uid,snapshot=label,name=x['Site Name'],status=x['Development Status (short)'],reported_capacity=x['Installed Capacity (MWelec)'],operational_date=x['Operational'],planning_submitted=x['Planning Application Submitted'],note='REPD snapshot only; no policy additionality'),sr,'Ref ID '+uid))
    return out,{'A11_REPD_cohort.csv':detail,'A11_REPD_summary.csv':summary,'A11_REPD_special_projects.csv':special}

def read_mcs_zip(b,m,y):
    with zipfile.ZipFile(io.BytesIO(b)) as z:
        check_zip(z); monthly=rows(z.read(m)); yearly=rows(z.read(y))
    col='MCS Certified Installations Total'; mm={}; yy={}
    for x in monthly:
        dt=datetime.strptime(x['Month'],'%b-%y').date().isoformat();v=dec(x[col]);require(dt not in mm and v>=0 and v==int(v),'invalid MCS month');mm[dt]=int(v)
    for x in yearly:
        dt=int(x['Year']);v=dec(x[col]);require(dt not in yy and v>=0 and v==int(v),'invalid MCS year');yy[dt]=int(v)
    return mm,yy

def mcs(inp):
    mr,manifest=inp.table(A11,'raw_source_manifest.csv');require({(x['country'],x['type']) for x in manifest}==set((c,t) for c in COUNTRIES for t in TYPES) and len(manifest)==12,'MCS sources');mm={};annual={};detail=[];recon=[]; out=[]
    dates={f'{y}-{m:02}-01' for y in range(2019,2025) for m in range(1,13)}
    for x in manifest:
        c,t=x['country'],x['type'];r,b=inp.get(A11,x['file']);require(digest(b)==x['sha256'] and len(b)==int(x['bytes']),'MCS nested ZIP pin');m,y=read_mcs_zip(b,x['solar_member'],x['yearly_member']);require(set(m)==dates and set(y)==set(range(2019,2025)),'MCS periods')
        for dt,n in sorted(m.items()):mm[c,t,dt]=n;detail.append(tagged(dict(date=dt,country=c,kind=t,installations=n,source_file=x['file'],member=x['solar_member']),r,dt))
        for yr_,n in sorted(y.items()):
            v=sum(n0 for dt,n0 in m.items() if int(dt[:4])==yr_);require(v==n,'MCS month/year balance');annual[c,t,yr_]=v;recon.append(tagged(dict(country=c,type=t,year=yr_,monthly_sum=v,reported_yearly_total=n,difference=v-n),r,x['yearly_member']+'; '+str(yr_)))
    _,long=inp.table(A11,'long_source_panel.csv');require(len(long)==864 and mm=={(x['country'],x['kind'],x['date']):int(x['installations']) for x in long},'MCS monthly benchmark')
    _,re=inp.table(A11,'month_year_reconciliation.csv');require(len(re)==72 and annual=={(x['country'],x['type'],int(x['year'])):int(x['monthly_sum']) for x in re} and all(int(x['difference'])==0 for x in re),'MCS reconciliation benchmark')
    ar,bench=inp.table(A11,'annual_counts_and_ratios.csv');require(len(bench)==24,'annual benchmark count');summary=[]
    for x in bench:
        c=x['country'];y=int(x['year']); vals={t:sum(annual[c0,t,y] for c0 in (COUNTRIES if c=='GB' else (c,))) for t in TYPES};vals['comparison_combined']=vals['commercial']+vals['nondomestic'];vals['total_mcs_solar']=sum(vals[t] for t in TYPES);require(all(v==int(x[t]) for t,v in vals.items()),'MCS annual sums')
        with localcontext() as ctx:
            ctx.prec=40;ratio=D(vals['domestic'])/vals['comparison_combined'] if vals['comparison_combined'] else None
        require(ratio is not None,'unexpected empty denominator');near(ratio,dec(x['domestic_to_comparator']),'1e-12');loc=f'Annual raw monthly sums for {c}, {y}; benchmark row country/year';summary.append(tagged(dict(country=c,year=y,**vals,domestic_to_comparator=ratio),ar,loc))
        for k,v in vals.items():out.append(rec(A11,'solar_installations',ar,loc,c,'MCS certified solar PV installations',yr(y),'reported installation-type labels','counts only; classification break late 2020; no causal uptake',v,k,'derived_descriptive'))
        out.append(rec(A11,'domestic_to_comparator',ar,loc,c,'MCS certified solar PV installations',yr(y),'dimensionless descriptive ratio','domestic/(commercial+nondomestic); classification break',ratio,'annual','derived_descriptive'))
    require(max(dt for (c,t,dt),n in mm.items() if t=='nondomestic' and n>0)=='2020-11-01','classification break anchor')
    # Retain the prior GB/NI identification failure as evidence, not a new fitted model.
    nr,ni=inp.table(A11,'MCS_Certified_Solar_Country_Month_2019_2023.csv');require(len(ni)==208,'GB/NI evidence inventory')
    for name in {x['source_zip'] for x in ni}:
        rr,b=inp.get(A11,name); sub=[x for x in ni if x['source_zip']==name];require(all(x['source_zip_sha256']==digest(b) for x in sub),'GB/NI source pin')
        with zipfile.ZipFile(io.BytesIO(b)) as z:
            check_zip(z); values={datetime.strptime(x['Month'],'%b-%y').date().isoformat():int(x['MCS Certified Installations Total']) for x in rows(z.read(sub[0]['source_export_member']))}
        require(all(values[x['month']]==int(x['mcs_certified_solar_pv_installations']) for x in sub),'GB/NI source counts')
    _,decision=inp.get(A11,'scientific_decision_v1_9.json');d=json.loads(decision);require(d['central_causal_effect_admitted'] is False and d['policy_attributable_generation_MWh_admitted'] is False,'causal gate')
    extra={}
    for s in ('noncausal_sensitivity_models.csv','prepolicy_ratio_slopes.csv','sensitivity_estimates_associational.csv'):
        rr,xx=inp.table(A11,s);extra['A11_'+s]=[tagged(x,rr,f'row {i}; historical association only; causal NO-GO') for i,x in enumerate(xx,2)]
    return out,dict({'A11_MCS_monthly.csv':detail,'A11_MCS_annual.csv':summary,'A11_MCS_reconciliation.csv':recon,'A11_MCS_GB_NI_evidence.csv':[tagged(x,nr,f'row {i}; not domestic-attested') for i,x in enumerate(ni,2)]},**extra)

def deployment(inp):
    a,ad=repd(inp);b,bd=mcs(inp)
    return a+b,['A11 90 screened rows, 89 admitted, 1 prior-operational conflict; raw Q4 and snapshot membership PASS','A11 864 monthly counts, 72 monthly/annual reconciliations, 24 annual country/GB ratios; 208 earlier GB/NI counts PASS'],dict(ad,**bd)

def vat_values(regime,share,a):
    require(isinstance(a,D) and a in (D(0),D('.5'),D(1)),'retention outside frozen grid');K=D(10000)
    if regime=='already_zero':require(share is None,'share not applicable');t=D(0)
    elif regime=='fully_reduced':require(share is None,'share not applicable');t=D('.05')*K
    elif regime=='split_reduced_standard':require(isinstance(share,D) and share in (D('.61'),D('.8'),D(1)),'sale share outside approved grid');M=K*share;t=D('.20')*M+D('.05')*(K-M)
    else:raise __import__('household_incidence.provenance',fromlist=['GateError']).GateError('legal class not admitted')
    c=-a*t;s=(1-a)*t;tax=-t;res=-c+s+tax;require(abs(res)<=D('1e-8'),'VAT partition');return dict(net_invoice=K,prior_vat=t,after_vat=D(0),household_cost_change=c,supplier_receipts_change=s,tax_receipts_change=tax,partition_residual=res)

def vat(inp):
    ar,contract=inp.table(A12,'active_model_contract.csv');authority=next(x for x in contract if x['id']==A12);require('installer purchase cost' in authority['hard_boundary'],'VAT authority mismatch');r,l=inp.table(A12,LEGAL);br,b=inp.table(A12,VATBENCH);require(len(l)==5 and len(b)==15,'VAT inventory');out=[];detail=[];keys=set()
    for i,x in enumerate(b,2):
        regime=x['prior_legal_regime'];share=dec(x['materials_share_if_mixed']) if x['materials_share_if_mixed'] else None;a=dec(x['assumed_consumer_pass_through']);k=(regime,share,a);require(k not in keys,'duplicate VAT scenario');keys.add(k);v=vat_values(*k);require(v['prior_vat']==dec(x['prior_vat_gbp']) and -v['household_cost_change']==dec(x['illustrative_household_reduction_gbp']) and v['supplier_receipts_change']==dec(x['illustrative_residual_supplier_increase_gbp']) and v['after_vat']==dec(x['after_vat_gbp']) and x['not_an_observed_saving']=='YES','VAT benchmark');sid=f'{regime}|sale share={share}|retention={a}';loc=f'Benchmark row {i}; legal register prior regime {regime}';detail.append(tagged(dict(prior_legal_regime=regime,materials_sale_share=share,consumer_retention=a,**v,qualification='legal class established separately; installer purchase-cost threshold distinct; same eligible supply; not realised pass-through',limiting_case='yes' if share==1 else 'no'),br,loc))
        for field,val in v.items():out.append(rec(A12,field,br,loc,'GB','same qualifying hypothetical residential supply',('2022-04-01','2022-04-01','April 2022 statutory change'),'nominal hypothetical invoice','post minus pre; legal class fixed; sale share is NOT installer purchase-cost test',val,sid,'conditional_rule_scenario'))
    require(len(keys)==15,'VAT grid');return out,['A12 15 frozen VAT scenarios, signed household/supplier/tax partitions and benchmark PASS'],{'A12_VAT_scenarios.csv':detail,'A12_VAT_legal_register.csv':[tagged(x,r,f'row {i}; historical labels superseded by v3.0 purchase-cost clarification') for i,x in enumerate(l,2)]}

def wholesale(inp):
    r,s=inp.table(A13,SENS);raw,b=inp.get(A13,MARKET);ir,ib=inp.get(A13,'B09_Raw_Source_Integrity_v1_6.json');integrity=json.loads(ib);vr,vb=inp.get(A13,'DEPENDENCIES_AND_VERSION_PIN.txt');_,mb=inp.get(A13,'B09_Original_Mac_Results_v1_5.zip');_,mac=inp.get(A13,'B09_Independent_Forecast_Response_Estimates.csv')
    with zipfile.ZipFile(io.BytesIO(mb)) as z:
        check_zip(z); n=next(n for n in z.namelist() if n.endswith('B09_Independent_Forecast_Response_Estimates.csv'));require(z.read(n)==mac,'Mac archival result mismatch')
    f=csv.reader(io.StringIO(b.decode('utf-8-sig')));header=next(f);require(header[0]=='Date' and header.count('Date')==2,'timestamp schema');ts=Counter();first={};changed=0;fields=[header.index(k) for k in ('wind_forecast','solar_forecast','Day Ahead APX Price','Day-Ahead Nordpool Price')];load=header.index('estimated_load')
    for x in f:
        t=x[0];ts[t]+=1;v=tuple(x[i] for i in fields)
        if t in first:require(v==first[t][0],'duplicate market price/forecast conflict');changed+=x[load]!=first[t][1]
        else:first[t]=(v,x[load])
    require((sum(ts.values()),len(ts),sum(v>1 for v in ts.values()),sum(v-1 for v in ts.values()),max(ts))==(106096,105211,883,885,'2024-04-21 23:30:00') and all(t.startswith('2024') for t,n in ts.items() if n>1) and changed==885,'market timestamp audit');require(integrity['archive_sha256']=='e018955b7ee74180d07088b3f8a1b2bbbd55e6797f8a9f832ce5233a81b2c98d','market ZIP pin')
    require(len(s)==26 and len({(x['sample'],x['split'],x['outcome'],x['dup_policy'],x['demand']) for x in s})==26,'market result inventory');require('numpy 2.3.5, scikit-learn 1.8.0' in vb.decode() and 'numpy 2.5.5, scikit-learn 1.9.1' in vb.decode(),'dependency pin');out=[];detail=[]
    for i,x in enumerate(s,2):
        beta,se,lo,hi=map(dec,[x[k] for k in ('beta_gbp_MWh_per_GW','cluster_se','ci95_low','ci95_high')]);require(beta<0 and se>0 and lo<beta<hi and int(x['n'])>0 and int(x['month_clusters'])>0,'invalid imported estimate');near(beta-D('1.96')*se,lo,'1e-12');near(beta+D('1.96')*se,hi,'1e-12');sample=x['sample'];per=yr(int(sample[-4:])) if sample.startswith('year ') else ('2021-01-01','2024-04-21' if 'Apr 2024' in sample else '2023-12-31',sample);sid=' | '.join(x[k] for k in ('sample','split','outcome','dup_policy','demand'));loc=f'CSV row {i}';detail.append(tagged(dict(x,raw_csv_sha256=raw['sha256'],raw_archive_sha256=integrity['archive_sha256'],original_dependencies=vb.decode().strip(),interpretation='imported conditional association; approximate month-cluster interval; not causal or retail'),r,loc))
        for k,v in zip(('beta','cluster_se','ci95_low','ci95_high','n','month_clusters'),(beta,se,lo,hi,int(x['n']),int(x['month_clusters']))):out.append(rec(A13,k,r,loc,'GB','day-ahead market half-hour observations',per,'GBP/MWh per forecast GW; approximate month-cluster inference','archived v1.6 conditional association; no generation additionality or retail translation',v,sid,'verified_supplement_import'))
    return out,['A13 26 imported v1.6 estimates; interval identity; raw timestamp audit; historical Mac and dependency evidence PASS'],{'A13_wholesale_sensitivity.csv':detail}
