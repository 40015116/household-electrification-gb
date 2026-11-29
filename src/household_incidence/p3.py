"""Frozen A04–A06: administration, rule comparisons and descriptive sample."""
import csv,io,json,re,zipfile,xml.etree.ElementTree as ET
from collections import Counter
from decimal import Decimal as D,localcontext
from statistics import median
from .p2 import Workbook,near
from .schema import Record
from .provenance import require
UNITS={('A04',k):u for k,u in {'paid_grants':'grants','domestic_status_count':'grants','trimmed_mean_quote':'GBP/quoted installation','reported_budget_spent':'GBP','reported_annual_systems':'systems'}.items()}
UNITS.update({('A05',k):u for k,u in {'old_grant':'GBP/eligible installation','new_grant':'GBP/eligible installation','retention':'fraction','fiscal_grant_change':'GBP/eligible installation','consumer_cost_change':'GBP/eligible installation'}.items()})
UNITS.update({('A06',k):u for k,u in {'sample_count':'properties','valid_count':'properties','flag_count':'properties','mean_consumption':'kWh/property','median_consumption':'kWh/property','paired_count':'properties','mean_paired_change':'kWh/property','median_paired_change':'kWh/property'}.items()})
def rec(a,k,r,loc,pop,p,v,s,c,cls,basis):
    return Record(a,k,cls,r['chain'],json.loads(r['chain'])[-1],loc,'England and Wales',pop,*p,UNITS[a,k],basis,c,D(v),'',s,r['sha256'])

def bus_admin(inp):
    r,b=inp.get('A04','bus_report_2024_25.xlsx'); w=Workbook(b); _,bench=inp.table('A04','BUS_Grant_Quotes_and_Adoption_v1_2.csv')
    expected={(s,c):v for s,cs,vs in [('Fig 2.1',['F10','F11','F12'],[9958,13847,25331]),('Fig 3.1',[c+'33' for c in 'CDEFG'],[47678,1125,309,24,49136]),('Fig 3.4',[c+'37' for c in 'CDF'],[41063,206,7867]),('Fig 3.5',[c+'10' for c in 'BCDE'],[13433,27924,16223,22503])] for c,v in zip(cs,vs)}
    require(len(bench)==len(expected)==15,'BUS inventory mismatch'); out=[]; seen={}
    periods={f'scheme_year_{i}_volumes':p for i,p in enumerate([('2022-05-23','2023-03-31','BUS scheme year 1 (2022/23)'),('2023-04-01','2024-03-31','BUS scheme year 2 (2023/24)'),('2024-04-01','2025-03-31','BUS scheme year 3 (2024/25; extension beyond 2024)')],1)}
    cum=('2022-05-23','2025-03-31','BUS cumulative through March 2025; extension beyond 2024')
    for x in bench:
        sh,cell=x['source_cell'].rsplit(' ',1); key=sh,cell; require(key in expected and key not in seen,'BUS cell mismatch'); v=w.cells(sh,[cell])[cell]; require(v==D(x['value'])==D(expected[key]),'BUS value mismatch'); seen[key]=v
        cat=x['technology_or_class']; k={'grants_paid':'paid_grants','paid_grants':'paid_grants','count':'domestic_status_count','trimmed_mean_quote_GBP':'trimmed_mean_quote'}[x['metric']]; quote=k=='trimmed_mean_quote'
        out.append(rec('A04',k,r,f'{sh}!{cell}',('BUS installer quotes; ' if quote else 'BUS reported paid grants; ')+cat,periods.get(cat,cum),v,'Ofgem_2024_25_workbook','Observed administrative; '+x['admissibility_caveat'],'reported_administration','nominal GBP; includes grant; trim upper/lower 10%' if quote else 'not monetary'))
    for sh,cells in [('Fig 2.1',['F10','F11','F12']),('Fig 3.1',[c+'33' for c in 'CDEF']),('Fig 3.4',[c+'37' for c in 'CDF'])]: require(sum(seen[sh,c] for c in cells)==seen['Fig 3.1','G33'],'BUS subtotal mismatch')
    fr,fs=inp.table('A04','Official_Fiscal_and_Usage_Memoranda_v1_1.csv'); hits=[(i,x) for i,x in enumerate(fs,2) if x['ID']=='BUS_Y2']; require(len(hits)==1,'missing fiscal memorandum'); i,x=hits[0]; require(x['measure']=='88330500' and x['unit']=='GBP' and x['period']=='2023-04-01 to 2024-03-31','fiscal memorandum mismatch')
    p=periods['scheme_year_2_volumes']; out.append(rec('A04','reported_budget_spent',fr,f'CSV row {i}; BUS_Y2','BUS scheme fiscal report',p,x['measure'],'Ofgem_monthly_update_2026_v1_1','Revised reported budget spent; not audited net cash or reconciled with annual report','archived_reported_fiscal','nominal GBP'))
    dr,db=inp.get('A04','Final_Model_Design_Specification_v3_0_20261127.docx')
    with zipfile.ZipFile(io.BytesIO(db)) as z: text=' '.join(''.join(p.itertext()) for p in ET.fromstring(z.read('word/document.xml')).findall('.//{*}p'))
    hit=re.search(r'contemporary Year 2 report gives £([\d.]+)m and ([\d,]+)\s+systems',text); require(hit is not None,'missing contemporary fiscal quote'); v=D(hit[1])*D(1000000); n=D(hit[2].replace(',','')); require(v==88821500 and n==13904,'contemporary vintage mismatch')
    for k,val,basis in [('reported_budget_spent',v,'nominal GBP'),('reported_annual_systems',n,'not monetary')]: out.append(rec('A04',k,dr,'Section 1 Heating (A04–A06), contemporary Year 2 report quote','BUS scheme contemporary Year 2 report',p,val,'Ofgem_contemporary_Year2_report_v3_quote','Historical value quoted in frozen specification; primary report bytes not archived in source map; no vintage reconciliation','archived_reported_fiscal',basis))
    return out,['A04 15 workbook cells match archive and frozen anchors','A04 scheme-year subtotal','A04 technology subtotal','A04 domestic-status subtotal','A04 distinct fiscal vintages and contemporary system count']

def grant_values(old,new,a):
    require(all(isinstance(x,D) and x.is_finite() for x in (old,new,a)),'invalid grant inputs'); require((old,new) in ((D(5000),D(7500)),(D(6000),D(7500))) and a in (D(0),D('.5'),D(1)),'scenario outside frozen grant rules'); delta=new-old; return delta,-a*delta

def grant_rules(inp):
    r,src=inp.table('A05','active_model_contract.csv'); i,x=next((i,x) for i,x in enumerate(src,2) if x['id']=='A05'); require('ASHP 5000→7500; GSHP 6000→7500; retention 0,.5,1 scenario only' in ' '.join(x.values()),'grant contract mismatch')
    _,es=inp.table('A05','V13_Restricted_Estimand_and_Equation_Contract.csv'); est=next(x for x in es if x['id']=='EST04'); require('post 23 Oct 2023' in est['scope'] and est['ready']=='NO TO AGGREGATE','EST04 gate mismatch'); out=[]; p=('2023-10-23','2023-10-23','23 October 2023 qualifying rule comparison; not payment date')
    for tech,old in [('ASHP',D(5000)),('GSHP',D(6000))]:
        for a in map(D,['0','0.5','1']):
            new=D(7500); delta,cost=grant_values(old,new,a); require(cost+a*delta==0 and delta==new-old,'grant identity failed')
            comp='Same eligible installation and fixed pre-grant quote or conditional retention; application/voucher timing must qualify; no aggregate uptake'
            for k,v in [('old_grant',old),('new_grant',new),('retention',a),('fiscal_grant_change',delta),('consumer_cost_change',cost)]: out.append(rec('A05',k,r,f'CSV row {i}; A05; EST04 qualification in lineage',f'{tech} eligible fixed installation',p,v,f'{tech}_retention_{a}',comp,'conditional_rule_scenario','fraction; assumed' if k=='retention' else 'nominal GBP; consumer cost observed minus comparator; fiscal outlay separate'))
    return out,['A05 six technology-retention combinations pass grant and sign identities']

FUELS={'gas_weather_corrected':('Gcons','GasValFlag'),'electricity_not_weather_corrected':('Econs','ElecValFlag')}
FLAGS={'V':'valid','E':'estimated','O':'missing','L':'below_threshold','G':'above_threshold','':'blank'}
YEARS=range(2021,2025)
def period(f,y):
    if f.startswith('gas'): return (f'{y}-05-15',f'{y+1}-05-15',f'NEED {y} gas year; mid-May to mid-May (15 May approximate marker)')
    return (f'{y}-02-01',f'{y+1}-01-31',f'NEED {y} electricity year; February–January')
def sample_stats(b):
    reader=csv.DictReader(io.StringIO(b.decode('utf-8-sig'))); required={p+str(y) for v in FUELS.values() for p in v for y in YEARS}|{'REGION'}; require(reader.fieldnames is not None and len(set(reader.fieldnames))==len(reader.fieldnames) and required<=set(reader.fieldnames),'NEED schema mismatch')
    vals={(f,y):[] for f in FUELS for y in YEARS}; flags={k:Counter() for k in vals}; pairs={f:[] for f in FUELS}; n=0
    for row in reader:
        require(None not in row and all(v is not None for v in row.values()),'malformed NEED row'); n+=1; require(row['REGION'] in {f'E1200000{i}' for i in range(1,10)}|{'W92000004'},'unexpected geography')
        for f,(cp,fp) in FUELS.items():
            per={}
            for y in YEARS:
                k=f,y; flag=row[fp+str(y)]; require(flag in FLAGS,'unknown NEED flag'); flags[k][flag]+=1
                if flag=='V':
                    raw=row[cp+str(y)]; require(bool(raw),'missing valid NEED consumption'); v=D(raw); require(v.is_finite() and v>=0 and v%100==0,'invalid valid NEED consumption'); vals[k].append(v); per[y]=v
            if 2021 in per and 2024 in per: pairs[f].append(per[2024]-per[2021])
    require(n>0,'empty NEED sample')
    def stats(v):
        require(bool(v),'empty valid sample'); return len(v),sum(v)/D(len(v)),median(v)
    return n,{k:(stats(v),flags[k]) for k,v in vals.items()},{f:stats(v) for f,v in pairs.items()}
def need_descriptives(inp):
    r,b=inp.get('A06','need_2026_50k.csv'); _,mb=inp.get('A06','need_2026_metadata.ods')
    with zipfile.ZipFile(io.BytesIO(mb)) as z: meta=' '.join(ET.fromstring(z.read('content.xml')).itertext())
    for phrase in ['weather corrected','mid-May','February to January','V = valid','nearest 100 kWh','not weather corrected']: require(phrase in meta,'NEED metadata mismatch '+phrase)
    _,annual=inp.table('A06','NEED_50k_Annual_Valid_Sample_Descriptives_v1_2.csv'); _,paired=inp.table('A06','NEED_Paired_2021_2024_Sample_Change_v1_2.csv')
    with localcontext() as ctx:
        ctx.prec=40; n,stats,pairs=sample_stats(b); require(n==50000 and len(annual)==8 and len(paired)==2,'NEED inventory mismatch'); out=[]; seen=set(); checks=[]
        for x in annual:
            f=x['fuel']; y=int(x['NEED_consumption_year_label']); k=f,y; require(k in stats and k not in seen,'NEED annual key mismatch'); seen.add(k); (nv,mean,med),flags=stats[k]; require(n==int(x['n_properties_sample']) and nv==int(x['n_valid_metered']) and nv==flags['V'] and sum(flags.values())==n,'NEED counts mismatch'); near(mean,D(x['sample_mean_kWh']),'1e-8'); require(med==D(x['sample_median_kWh']),'NEED median mismatch')
            for fl in ('E','O','L','G',''): require(flags[fl]==int(x['flag_'+FLAGS[fl]]),'NEED flag count mismatch')
            cp,fp=FUELS[f]; loc=f'CSV data rows 2–50001; {cp}{y}, {fp}{y}; V only for consumption'; p=period(f,y); comp='Unweighted descriptive sample; not household expenditure or causal policy/retrofit saving'
            def emit(k,v,s,pop): out.append(rec('A06',k,r,loc,pop,p,v,s,comp,'descriptive_property_sample','rounded source kWh (100 kWh); '+f if 'consumption' in k else 'not monetary'))
            for m,v in [('sample_count',n),('valid_count',nv),('mean_consumption',mean),('median_consumption',med)]: emit(m,v,'annual',f'{f}; NEED 50k property sample' if m=='sample_count' else f'{f}; valid metered properties')
            for fl in FLAGS: emit('flag_count',flags[fl],'flag_'+FLAGS[fl],f'{f}; NEED 50k property sample')
            checks.append(f'A06 {f} {y}: counts, flags, mean and median PASS')
        seen=set()
        for x in paired:
            f=x['fuel']; require(f in pairs and f not in seen,'paired fuel mismatch'); seen.add(f); nv,mean,med=pairs[f]; require(nv==int(x['n_2021_and_2024_both_valid']),'paired count mismatch'); near(mean,D(x['sample_mean_change_kWh']),'1e-8'); require(med==D(x['sample_median_change_kWh']),'paired median mismatch'); cp,fp=FUELS[f]; p=(period(f,2021)[0],period(f,2024)[1],f'NEED 2024 minus 2021 paired endpoint years; {f}; '+('mid-May dates approximate' if f.startswith('gas') else 'February–January')); loc=f'CSV data rows 2–50001; {cp}2021,{cp}2024,{fp}2021,{fp}2024; same-row V both endpoints'
            for k,v in [('paired_count',nv),('mean_paired_change',mean),('median_paired_change',med)]: out.append(rec('A06',k,r,loc,f'{f}; same properties with both endpoints valid',p,v,'paired_2024_minus_2021','2024 minus 2021 individual property difference; no intervening-year requirement; not policy effect','descriptive_property_sample','not monetary' if k=='paired_count' else 'rounded source kWh (100 kWh); '+f))
            checks.append(f'A06 {f}: paired count, mean and median PASS')
    return out,checks
