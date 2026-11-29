"""P2: source-pinned chronology, annualised reference bills and EBSS ledger.
No national causal calculation. Standard-library only; cached XLSX cells are read, not recalculated by Excel.
"""
import csv, io, json, zipfile, posixpath, xml.etree.ElementTree as ET
from decimal import Decimal as D, localcontext
from pathlib import Path
from .provenance import require, rows, SourceStore
from .schema import Record

class Inputs:
    def __init__(self, store): self.store=store
    def get(self,a,suffix):
        hits=[r for r in self.store.registry if r['active_id']==a and json.loads(r['chain'])[-1].endswith(suffix)]
        require(len(hits)==1, 'ambiguous or missing source '+suffix)
        r=hits[0]; return r,self.store.read(a,json.loads(r['chain']))
    def table(self,a,suffix):
        r,b=self.get(a,suffix); return r,rows(b)

class Workbook:
    def __init__(self,b): self.b=b
    def cells(self,sheet,addresses):
        with zipfile.ZipFile(io.BytesIO(self.b)) as z:
            sh=[s for s in ET.fromstring(z.read('xl/workbook.xml')).findall('.//{*}sheet') if s.get('name')==sheet]
            require(len(sh)==1,'missing sheet '+sheet)
            rid=sh[0].get('{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id')
            rel=[r for r in ET.fromstring(z.read('xl/_rels/workbook.xml.rels')) if r.get('Id')==rid]
            require(len(rel)==1 and rel[0].get('Type').endswith('/worksheet'),'bad sheet relationship')
            target=rel[0].get('Target'); path=posixpath.normpath(target.lstrip('/') if target.startswith('/') else 'xl/'+target)
            require(path.startswith('xl/worksheets/'),'bad worksheet path')
            root=ET.fromstring(z.read(path)); found={c.get('r'):c for c in root.findall('.//{*}c') if c.get('r') in addresses}
            require(set(found)==set(addresses),'missing cell')
            ss=None; out={}
            for k,c in found.items():
                v=c.findtext('{*}v'); require(v is not None,'missing cached value '+k)
                if c.get('t')=='s':
                    if ss is None: ss=[''.join(t.text or '' for t in s.findall('.//{*}t')) for s in ET.fromstring(z.read('xl/sharedStrings.xml'))]
                    out[k]=ss[int(v)]
                else:
                    require(c.get('t') in (None,'n'),'non-numeric cached cell '+k)
                    out[k]=D(v); require(out[k].is_finite(),'nonfinite cell')
            return out

# Fixed admissible estimands and units; text-only chronology uses its own schema.
UNITS={('A02',k):u for k,u in {
 'cap_reference':'GBP/year annualised','cap_published':'GBP/year annualised','cap_rounding_residual':'GBP/year annualised',
 'epg_reference':'GBP/year annualised','cap_minus_epg_reference':'GBP/year annualised','electricity_reference':'kWh/year','gas_reference':'kWh/year',
 'electricity_standing':'GBP/year annualised','gas_standing':'GBP/year annualised','electricity_rate':'GBP/kWh','gas_rate':'GBP/kWh',
 'desnz_electricity':'GBP/year','desnz_gas':'GBP/year','desnz_combined':'GBP/year'}.items()}
UNITS.update({('A03',k):u for k,u in {'supplier_allocations':'GBP','delivered_credits':'GBP','payment_instances':'instances','unredeemed_vouchers':'instances','allocation_minus_delivery':'GBP','meter_category_residual_GBP':'GBP','meter_category_residual_instances':'instances','estimated_instances':'instances','exception_instances':'instances'}.items()})

def rec(a,k,r,loc,geo,pop,start,end,label,basis,comp,v,scenario='reported',reason=''):
    return Record(a,k,'derived_accounting' if scenario.startswith('derived') else 'archived_reference_or_admin',r['chain'],json.loads(r['chain'])[-1],loc,geo,pop,start,end,label,UNITS[a,k],basis,comp,v,reason,scenario,r['sha256'])

def near(x,y,tol): require(abs(x-y)<=D(tol),f'benchmark mismatch {x} vs {y}, tolerance {tol}')

def chronology(inp):
    r,src=inp.table('A01','D2_Policy_Chronology_Register_v1_0.csv'); out=[]
    # Preserve original classifications verbatim. Refine only explicit admitted components; no categorical promotion of unresolved cohorts.
    cls={'P01':'P0','P02':'P0','P03':'P0','P04':'P0','P05':'P4','P06':'P1','P07':'P4','P08':'P4','P09':'P4','P10':'P4','P11':'P4','P12':'P4','P13':'P1','P14':'P1','P15':'P2','P16':'P2','P17':'P4','P18':'P4','P19':'P4','P20':'P4','P21':'P3'}
    def add(r,loc,id,event,date,old,cl,comp,claim,excluded,url):
        out.append(dict(active_id='A01',policy_id=id,event=event,date_scope=date,archived_class=old,active_class=cl,comparator=comp,admitted_claim=claim,excluded_claim=excluded,reference=url,source_archive=r['chain'],member=json.loads(r['chain'])[-1],source_cell_or_row=loc,data_sha256=r['sha256']))
    require({x['ID'] for x in src}==set(cls),'D2 row mismatch')
    for i,x in enumerate(src,2):
        k=x['ID']; claim=x['central_usage']; comp=x['Model treatment / caution']
        if k=='P12': claim='Round chronology only; see AR4 component rows; unresolved incremental generation.'
        if k=='P06': claim='Fixed eligible grant-rule change only; A05 retention scenarios.'
        if k=='P14': claim='Withdrawal of legacy grant; fixed eligibility rule comparison A09 only.'
        if k=='P05': claim='Scheme chronology and A04 observed administrative grants; aggregate increment unidentified.'
        add(r,f'CSV row {i}; ID {k}',k,x['Intervention / commitment'],x['Date / jurisdiction'],x['Class'],cls[k],comp,claim,'No identified household causal amount; '+x['specific_falsification'],x['Source'])
    r,src=inp.table('A01','B09_2020_Policy_Chronology_v1_7.csv')
    classes=['P0','BOUNDARY','P4','P4','P4','P2','P2']; require(len(src)==len(classes),'AR4 row count')
    for i,(x,c) in enumerate(zip(src,classes),2): add(r,f'CSV row {i}',f'AR4_{i-1:02}',x['action'],x['date'],x['initial_classification'],c,'Pre-cutoff commitment / specific rule or regime',x['relevance'],'No attributable national generation or household price',x['published_official_url'])
    r,src=inp.table('A01','VAT_Legal_Eligibility_Register_v2_1.csv')
    for i,x in enumerate(src,2):
        c={'No':'P0','Yes':'P1','Not assumed':'P4'}[x['treatment_new_2022']]
        add(r,f'CSV row {i}',f'VAT_{i-1:02}',x['case'],'April 2022; GB qualifying supply',x['pre_2022_regime'],c,x['pre_2022_vat_rate_parts']+' vs '+x['post_2022_regime'],x['causal_scope'] if c!='P4' else 'Excluded until qualification established', 'No realised pass-through or uptake; legal 60% purchase-cost test distinct from sale-value allocation','v2.1 archived eligibility register')
    r,src=inp.table('A01','B05_Source_And_Admissibility_Register_v2_2.csv'); x=next(x for x in src if x['id']=='SRC11')
    add(r,'CSV ID SRC11','PICG_LEGACY','Legacy PiCG entitlements','2021–2022', 'legacy programme','P0','Same eligible order; included grant not counted twice',x['value'],'No induced adoption; no perpetual legacy grant',x['url'])
    require(len({x['policy_id'] for x in out})==len(out),'duplicate policy ID')
    return out

def tariffs(inp):
    out=[]; checks=[]
    def emit(r,k,loc,v,period,geo,pop,comp,scenario='reported',basis='nominal GBP; VAT included'):
        out.append(rec('A02',k,r,loc,geo,pop,*period,basis,comp,v,scenario))
    with localcontext() as ctx:
        ctx.prec=40
        for year,fn,bench,period in [(2021,'default_tariff_cap_level_v1.8.xlsx','Household_Incidence_2021H1_Ofgem_Validation_v0_9.csv',('2021-04-01','2021-09-30','2021 Apr–Sep')),(2022,'Default_tariff_cap_level_v1.13.xlsx','Household_Incidence_2022Q4_Reconciliation_v0_8.csv',('2022-10-01','2022-12-31','2022 Oct–Dec'))]:
            r,b=inp.get('A02',fn); br,bs=inp.table('A02',bench); w=Workbook(b)
            for row,geo in [(29,'GB')]+([(23,'GB Eastern region')] if year==2022 else []):
                c=w.cells('1a Default tariff cap',[f'{k}{row}' for k in 'CDGH']); sc_e,tot_e,sc_g,tot_g=[c[f'{k}{row}'] for k in 'CDGH']; vat=D('1.05') if row==23 else D(1)
                e_rate=(tot_e-sc_e)/D(3100)*vat; g_rate=(tot_g-sc_g)/D(12000)*vat; sc_e*=vat; sc_g*=vat
                for q in ([2900,3100] if row==29 else [2900]):
                    val=sc_e+sc_g+D(q)*e_rate+D(12000)*g_rate; comp=f'{q} electricity / 12000 gas kWh/year; source standard single-rate direct debit'; pop='regulated reference customer, not observed expenditure'; loc=f'1a Default tariff cap!C{row},D{row},G{row},H{row}; '+('5% VAT applied' if row==23 else 'VAT already included')
                    if year==2021: exp=D(bs[0 if q==3100 else 1]['Value'])
                    else: exp=D(bs[0 if row==29 and q==2900 else 1 if row==29 else 2]['numeric_value'])
                    near(val,exp,'0.00000001'); checks.append(f'{year} {geo} {q}: reconstructed vs archive PASS')
                    for k,v in [('cap_reference',val),('electricity_reference',D(q)),('gas_reference',D(12000)),('electricity_standing',sc_e),('gas_standing',sc_g),('electricity_rate',e_rate),('gas_rate',g_rate)]: emit(r,k,loc,v,period,geo,pop,comp,'derived_cap')
                    if year==2021 and q==2900:
                        published=D(bs[2]['Value']); near(val,published,'0.5'); emit(br,'cap_published','CSV row 4; GB published Ofgem cap',published,period,geo,pop,comp); emit(r,'cap_rounding_residual',loc+'; published benchmark in linked check',val-published,period,geo,pop,comp,'derived_residual')
                    if row==23:
                        # Frozen EPG benchmark stores rates and exact archived reference; no extrapolation.
                        er=D('.33388')*vat; gr=D('.09819')*vat; epg=sc_e+sc_g+D(q)*er+D(12000)*gr
                        near(epg,D(bs[3]['numeric_value']),'0.00000001'); near(val-epg,D(bs[4]['numeric_value']),'0.00000001')
                        emit(br,'epg_reference','CSV row 5; Eastern SC from linked cap workbook; DESNZ EPG rates',epg,period,geo,pop,comp,'derived_epg'); emit(br,'cap_minus_epg_reference','CSV rows 4–6; linked cap workbook',val-epg,period,geo,pop,comp,'derived_epg_gap'); checks.append('2022 Eastern EPG and gap PASS')
        r,bs=inp.table('A02','Ofgem_2023Q4_2024_Official_Rate_Benchmark.csv')
        for i,x in enumerate(bs,2):
            if x['period'] not in ('2023Q4','2024Q4'): continue
            period=(x['start'],x['end'],x['period']); comp='2700 electricity / 11500 gas kWh/year; national average standard variable direct debit single-rate'; pop=x['population_scope']; loc=f'CSV row {i}; {x["period"]}; 365-day annualisation'; sc_e=D(x['electricity_standing_p_per_day'])*D(365)/100; sc_g=D(x['gas_standing_p_per_day'])*D(365)/100; er=D(x['electricity_unit_p_per_kwh'])/100; gr=D(x['gas_unit_p_per_kwh'])/100; val=sc_e+sc_g+2700*er+11500*gr; pub=D(x['published_typical_annual_cap_gbp']); near(val,D(x['reconstructed_typical_annual_cap_gbp']),'0.005'); near(val-pub,D(x['residual_gbp']),'0.005')
            for k,v in [('cap_reference',val),('cap_published',pub),('cap_rounding_residual',val-pub),('electricity_reference',D(2700)),('gas_reference',D(11500)),('electricity_standing',sc_e),('gas_standing',sc_g),('electricity_rate',er),('gas_rate',gr)]: emit(r,k,loc,v,period,'GB',pop,comp,'derived_cap' if k!='cap_published' else 'reported')
            checks.append(x['period']+' official rate reconstruction PASS')
        r,bs=inp.table('A02','DESNZ_Reported_Annual_Bill_Benchmarks_2021_2024_v1_1.csv')
        require([x['calendar_year'] for x in bs]==['2021','2022','2023','2024'],'DESNZ period mismatch')
        for i,x in enumerate(bs,2):
            y=x['calendar_year']; v=[D(x[k+'_GBP']) for k in ('electricity','gas','combined')]; require(v[0]+v[1]==v[2],'DESNZ sum mismatch'); require(v[2]==D([1286,1903,2051,1728][i-2]),'DESNZ anchor')
            for k,n in zip(('electricity','gas','combined'),v): emit(r,'desnz_'+k,f'CSV row {i}; {k}_GBP',n,(y+'-01-01',y+'-12-31',y),'UK published annual report basis','published annual bill benchmark; not invoices','separate DESNZ annual series',basis=x['basis'])
        checks.append('DESNZ four annual benchmarks and fuel sums PASS')
    return out,checks

def ebss(inp):
    r,b=inp.get('A03','ebss_gb_final_2024.xlsx'); w=Workbook(b); a=w.cells('1',['B34'])['B34']; delivery=w.cells('2',['H34'])['H34']; c=w.cells('3',[f'{k}{i}' for i in range(7,12) for k in 'ABCDGH']); require(delivery==c['H11'],'EBSS cross-sheet delivery mismatch')
    out=[]; pop='GB EBSS supplier administrative scheme; not distinct households'; period=('2022-10-01','2023-03-31','Oct 2022–Mar 2023 scheme'); comp='reported administrative accounting; no household causal comparator'
    def emit(k,loc,v,group=pop,scenario='reported'): out.append(rec('A03',k,r,loc,'GB',group,*period,'nominal; final administrative release',comp,v,scenario))
    totals={'supplier_allocations':(a,'1!B34'),'delivered_credits':(delivery,'2!H34 = 3!H11'),'payment_instances':(c['G11'],'3!G11'),'unredeemed_vouchers':(c['D11'],'3!D11'),'allocation_minus_delivery':(a-delivery,'1!B34 minus 2!H34')}
    for k,(v,loc) in totals.items(): emit(k,loc,v,scenario='derived_allocation_gap' if k=='allocation_minus_delivery' else 'reported')
    require((a,delivery,c['G11'],c['D11'])==(D(11536409980),D(11363818700),D(170456350),D(1498190)),'EBSS anchors')
    br,bench=inp.table('A03','EBSS_GB_Administrative_Ledger_v1_2.csv'); require([D(x['value']) for x in bench]==[v for v,_ in totals.values()],'EBSS archive ledger mismatch')
    br,bench=inp.table('A03','EBSS_GB_By_Meter_Type_v1_2.csv')
    for i,x in enumerate(bench[:4],7):
        name=c[f'A{i}']; require(name==x['meter_type'],'meter type mismatch'); group=pop+'; '+name
        for k,col,bk in [('estimated_instances','B','estimated_payment_instances'),('exception_instances','C','exception_instances'),('unredeemed_vouchers','D','unredeemed_voucher_instances'),('payment_instances','G','delivered_instances'),('delivered_credits','H','delivered_GBP')]:
            v=c[f'{col}{i}']; require(v==D(x[bk]),'meter benchmark mismatch'); emit(k,f'3!{col}{i}',v,group)
    rg=delivery-sum(c[f'H{i}'] for i in range(7,11)); rn=c['G11']-sum(c[f'G{i}'] for i in range(7,11)); require((rg,rn)==(D(3515530),D(52700)),'EBSS residual mismatch'); require(rg==D(bench[4]['delivered_GBP']) and rn==D(bench[4]['delivered_instances']),'archived residual mismatch')
    emit('meter_category_residual_GBP','3!H11 − sum(H7:H10)',rg,scenario='derived_unallocated_residual'); emit('meter_category_residual_instances','3!G11 − sum(G7:G10)',rn,scenario='derived_unallocated_residual')
    return out,['EBSS aggregate cross-sheet and five ledger anchors PASS','EBSS 20 meter cells vs archive PASS','EBSS two unallocated residual identities PASS']
