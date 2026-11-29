"""A14–A15: UK FYE expenditure context and unweighted England property scenario.
No cross-population joins, no income inference from IMD, no actual levy estimate.
"""
import csv, io, json, re, zipfile, xml.etree.ElementTree as ET
from decimal import Decimal as D, localcontext
from collections import Counter
from .p2 import Workbook, near
from .p3 import FLAGS, YEARS
from .schema import Record
from .provenance import require

CATEGORIES=('housing_net_fuel_power','transport_all_modes','total_all')
DEFINITIONS={'A4':'gross_household_income_decile','A7':'disposable_household_income_decile'}
GROUPS=tuple('12345')
UNITS={('A14','mean_'+c):'GBP/week/household' for c in CATEGORIES}
UNITS.update({('A14','ratio_'+c):'fraction' for c in CATEGORIES[:2]})
UNITS.update({('A15',k):u for k,u in {'sample_count':'properties','england_count':'properties','eligible_area_count':'properties','n_properties':'properties','sum_kWh':'kWh','baseline_GBP_per_property':'GBP/property','flat_GBP_per_property':'GBP/property','delta_GBP_per_property':'GBP/property','sample_total_revenue_GBP':'GBP','property_balance_GBP':'GBP','group_balance_GBP':'GBP','normalized_charge':'GBP/MWh'}.items()})

def provenance(r,loc):
    return dict(source_archive=r['chain'],member=json.loads(r['chain'])[-1],source_cell_or_row=loc,data_sha256=r['sha256'])

def rec(a,k,r,loc,geo,pop,period,price,comp,v,s,cls):
    return Record(a,k,cls,r['chain'],json.loads(r['chain'])[-1],loc,geo,pop,*period,UNITS[a,k],price,comp,D(v),'',s,r['sha256'])

def lcf_ratios(values):
    require(set(values)==set(CATEGORIES) and all(isinstance(v,D) and v.is_finite() and v>=0 for v in values.values()),'invalid LCF expenditures')
    total=values['total_all']; require(total>0 and sum(values[c] for c in CATEGORIES[:2])<=total,'invalid LCF denominator or categories')
    return {c:values[c]/total for c in CATEGORIES[:2]}

def expenditure(inp):
    _,bench=inp.table('A14','ONS_LCF_UK_FYE2021_2024_Income_Decile_Expenditure_v1_2.csv')
    lookup={(int(x['FYE']),x['income_definition'],int(x['decile']),x['category']):x for x in bench}
    require(len(bench)==len(lookup)==240,'LCF benchmark inventory')
    out=[]; detail=[]; checks=[]; max_residual=D(0)
    with localcontext() as ctx:
        ctx.prec=40
        for y in YEARS:
            r,b=inp.get('A14',f'ons_income_fye{y}.xlsx'); w=Workbook(b); start=31 if y in (2021,2023) else 33
            rownums=dict(zip(CATEGORIES,(start,start+6,start+25)))
            for sheet,definition in DEFINITIONS.items():
                labels=w.cells(sheet,['A1','A2','A3',f'B{start}',f'B{start+6}',f'A{start+25}'])
                require(labels['A1']==f'Table {sheet}' and definition.split('_')[0] in labels['A2'] and 'decile' in labels['A2'] and labels['A3']==f'UK, financial year ending {y}','LCF title/scope mismatch')
                require(all(s in labels[f'B{start}'].lower() for s in ('housing','fuel','power')) and labels[f'B{start+6}']=='Transport' and labels[f'A{start+25}']=='Total expenditure','LCF category mismatch')
                cells=[f'{col}{row}' for col in 'EFGHIJKLMN' for row in rownums.values()]; vals=w.cells(sheet,cells)
                for decile,col in enumerate('EFGHIJKLMN',1):
                    values={}; locs={}
                    for c,row in rownums.items():
                        addr=f'{col}{row}'; x=lookup[y,definition,decile,c]; raw=vals[addr]
                        require(x['sheet']==sheet and x['cell']==addr and x['geography']=='UK' and x['unit']=='GBP_per_week_per_household','LCF locator mismatch')
                        if isinstance(raw,str):
                            require(y==2024 and re.fullmatch(r'(?:[0-9]+|[0-9]{1,3}(?:,[0-9]{3})+)\.[0-9]{2}',raw) is not None,'unexpected LCF text cell'); raw=D(raw.replace(',',''))
                        require(isinstance(raw,D),'LCF cell not numeric'); archived=D(x['mean_expenditure']); near(raw,archived,'1e-10'); max_residual=max(max_residual,abs(raw-archived))
                        # Source spreadsheet cached floats may differ from published one-decimal precision by binary tails only.
                        require(archived==archived.quantize(D('.1')),'unexpected published LCF precision'); values[c]=raw.quantize(D('.1')); require(values[c]==archived,'LCF published cell mismatch'); locs[c]=f'{sheet}!{addr}'
                    ratios=lcf_ratios(values); period=(f'{y-1}-04-01',f'{y}-03-31',f'UK financial year ending {y}'); pop=f'UK LCF {definition}; decile {decile}'; comp='Context only; ratio of group mean category expenditure to group mean total expenditure, not mean household budget share; housing includes housing and transport all modes'
                    for c,v in values.items(): out.append(rec('A14','mean_'+c,r,locs[c],'UK',pop,period,'nominal GBP; published weekly mean',comp,v,'reported','descriptive_expenditure_context'))
                    for c,v in ratios.items(): out.append(rec('A14','ratio_'+c,r,locs[c]+' / '+locs['total_all'],'UK',pop,period,'ratio of published nominal weekly means',comp,v,'derived_ratio','descriptive_expenditure_context'))
                    detail.append(dict(FYE=y,geography='UK',income_definition=definition,decile=decile,**values,**{'ratio_'+c:v for c,v in ratios.items()},**provenance(r,'; '.join(locs.values())),interpretation=comp))
                checks.append(f'A14 FYE {y} {sheet}: 30 source cells and 20 ratios PASS')
    return out,checks,{'A14_LCF_context.csv':detail}, {'source_cells':240,'ratios':160,'max_cached_vs_published_GBP':str(max_residual)}

def select_properties(b):
    reader=csv.DictReader(io.StringIO(b.decode('utf-8-sig'))); required={'REGION','IMD_BAND_ENG'}|{p+str(y) for y in YEARS for p in ('Econs','ElecValFlag')}
    require(reader.fieldnames is not None and len(reader.fieldnames)==len(set(reader.fieldnames)) and required<=set(reader.fieldnames),'NEED financing schema mismatch')
    counts=Counter(); annual={y:[] for y in YEARS}; balanced=[]
    for i,row in enumerate(reader,2):
        require(None not in row and all(v is not None for v in row.values()),'malformed property row'); counts['all']+=1
        region=row['REGION']; require(region in {f'E1200000{j}' for j in range(1,10)}|{'W92000004'},'unexpected region')
        if not region.startswith('E'): continue
        counts['england']+=1; g=row['IMD_BAND_ENG']
        if g not in GROUPS: counts['excluded_area']+=1; continue
        counts['eligible_area']+=1; valid={}
        for y in YEARS:
            flag=row[f'ElecValFlag{y}']; require(flag in FLAGS,'unknown electricity flag'); raw=row[f'Econs{y}']
            if flag!='V': counts[f'nonvalid_{y}']+=1; continue
            if not raw.strip(): counts[f'missing_valid_{y}']+=1; continue
            v=D(raw); require(v.is_finite(),'nonfinite valid electricity consumption')
            if v<0: counts[f'negative_valid_{y}']+=1; continue
            valid[y]=v; annual[y].append((i,g,v))
        if len(valid)==4: balanced.append((i,g,valid))
    return counts,annual,balanced

def finance_group(data):
    require(bool(data),'empty financing cohort'); require(len({i for i,g,v in data})==len(data),'duplicate property row in cohort')
    require(all(g in GROUPS and isinstance(v,D) and v.is_finite() and v>=0 for i,g,v in data),'invalid financing input')
    # Reproduce the frozen witness using its 28-digit Decimal operation order.
    with localcontext() as ctx:
        ctx.prec=28
        n=len(data); R=sum(v for _,_,v in data)/1000; flat=R/n; result=[]
        for g in GROUPS:
            vs=[v for _,gg,v in data if gg==g]; require(bool(vs),'empty IMD group'); q=sum(vs); old=q/1000/len(vs); delta=flat-old
            result.append(dict(IMD_2025_area_quintile=g,n_properties=len(vs),sum_kWh=q,baseline_GBP_per_property=old,flat_GBP_per_property=flat,delta_GBP_per_property=delta,sample_total_revenue_GBP=R))
        # Independently evaluate individual changes and aggregate group changes at higher precision.
    with localcontext() as ctx:
        ctx.prec=50
        prop=sum(flat-v/1000 for _,_,v in data); group=sum(x['delta_GBP_per_property']*x['n_properties'] for x in result)
        require(sum(x['n_properties'] for x in result)==n and sum(x['sum_kWh'] for x in result)==R*1000,'cohort group reconciliation')
        require(abs(prop)<=D('1e-8') and abs(group)<=D('1e-8') and abs(prop-group)<=D('1e-8'),'revenue neutrality failure')
    return result,dict(n_properties=n,sample_total_revenue_GBP=R,flat_GBP_per_property=flat,property_balance_GBP=prop,group_balance_GBP=group)

def financing(inp):
    r,b=inp.get('A15','need_2026_50k.csv'); _,mb=inp.get('A15','need_2026_metadata.ods')
    with zipfile.ZipFile(io.BytesIO(mb)) as z: meta=' '.join(ET.fromstring(z.read('content.xml')).itertext())
    for phrase in ('IMD_BAND_ENG','Index of multiple deprivation, England (2025)','1 = most deprived','5 = least deprived','February to January','V = valid','not weather corrected','nearest 100 kWh'):
        require(phrase in meta,'NEED metadata mismatch '+phrase)
    _,witness=inp.table('A15','NEED_sample_financing_witness.csv'); counts,annual,balanced=select_properties(b)
    require((counts['all'],counts['england'],counts['eligible_area'],len(balanced))==(50000,47578,47578,36944),'NEED financing sample inventory')
    require([len(annual[y]) for y in YEARS]==[42637,42695,42947,43023],'annual-valid count mismatch')
    out=[]; detail=[]; balances=[]; checks=[]; witness_rows=[]
    comp='Equal property charge minus hypothetical volumetric charge of GBP 1/MWh; fixed usage; same sample; no weights, actual levy, income, tax or population inference'
    loc='CSV rows 2–50001; REGION, IMD_BAND_ENG, Econs2021–24, ElecValFlag2021–24; V and available nonnegative; same-row balanced membership'
    for cohort in ('balanced','annual_valid'):
        for y in YEARS:
            data=[(i,g,vs[y]) for i,g,vs in balanced] if cohort=='balanced' else annual[y]; result,summary=finance_group(data)
            period=(f'{y}-02-01',f'{y+1}-01-31',f'NEED {y} electricity year; February–January; IMD 2025 area quintiles')
            prefix=dict(cohort=cohort,NEED_electricity_year_Feb_to_Jan=y)
            for x in result:
                w=dict(**prefix,**x); witness_rows.append({k:str(v) for k,v in w.items()}); detail.append(dict(**w,**provenance(r,loc),interpretation=comp))
                for k in ('n_properties','sum_kWh','baseline_GBP_per_property','flat_GBP_per_property','delta_GBP_per_property'):
                    out.append(rec('A15',k,r,loc,'England',f'{cohort} sample properties; IMD 2025 quintile {x["IMD_2025_area_quintile"]}',period,'normalized hypothetical GBP 1/MWh; not actual levy',comp,x[k],cohort,'hypothetical_property_scenario'))
            balances.append(dict(**prefix,**summary,**provenance(r,loc)))
            for k,v in {**summary,'normalized_charge':D(1)}.items(): out.append(rec('A15',k,r,loc,'England',f'{cohort} sample properties; all IMD groups',period,'normalized hypothetical GBP 1/MWh; not actual levy',comp,v,cohort,'hypothetical_property_scenario'))
            checks.append(f'A15 {cohort} {y}: independent property and group revenue balance PASS')
    require(witness_rows==witness and len(witness_rows)==40,'frozen financing witness mismatch')
    require(next(x for x in balances if x['cohort']=='balanced' and x['NEED_electricity_year_Feb_to_Jan']==2024)['sample_total_revenue_GBP']==D('124158.40'),'2024 revenue anchor')
    # Count-only audit: no property-level records or synthetic joins emitted.
    audit=[dict(metric=k,value=counts[k],**provenance(r,loc)) for k in ['all','england','eligible_area','excluded_area']+[f'{p}_{y}' for y in YEARS for p in ('nonvalid','missing_valid','negative_valid')]]
    audit += [dict(metric='balanced',value=len(balanced),**provenance(r,loc))]+[dict(metric=f'annual_valid_{y}',value=len(annual[y]),**provenance(r,loc)) for y in YEARS]
    p=('2021-02-01','2025-01-31','NEED electricity years 2021–24; IMD 2025 retrospective')
    for k,v,pop in [('sample_count',counts['all'],'NEED full England and Wales source sample'),('england_count',counts['england'],'England source properties'),('eligible_area_count',counts['eligible_area'],'England source properties with IMD 2025 quintile')]:
        out.append(rec('A15',k,r,loc,'England and Wales' if k=='sample_count' else 'England',pop,p,'not monetary',comp,v,'source_inventory','descriptive_sample_inventory'))
    return out,checks+['A15 exact 40-row frozen witness; balanced and annual membership counts PASS'],{'A15_financing_groups.csv':detail,'A15_financing_balance.csv':balances,'A15_sample_audit.csv':audit},{'source_properties':counts['all'],'england_properties':counts['england'],'balanced_properties':len(balanced),'annual_valid_properties':{str(y):len(annual[y]) for y in YEARS},'witness_rows':len(witness_rows),'balance_checks':len(balances),'max_abs_property_balance_GBP':str(max(abs(x['property_balance_GBP']) for x in balances)),'max_abs_group_balance_GBP':str(max(abs(x['group_balance_GBP']) for x in balances))}
