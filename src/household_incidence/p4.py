"""A07–A09: restricted new-list comparisons, energy scenarios and entitlement rules."""
import json
from decimal import Decimal as D, localcontext
from .schema import Record
from .provenance import require
from .p2 import Workbook,near

PRICE_KEYS=('petrol_list','ev_net_list','included_grant','ev_gross_list','net_premium','gross_premium')
UNITS={('A07',k):'GBP/advertised vehicle' for k in PRICE_KEYS}
UNITS.update({('A08',k):u for k,u in {'mileage':'miles/year','distance':'km/year','petrol_efficiency':'L/100km','ev_efficiency':'kWh/100km','petrol_rate':'pence/L','home_rate':'pence/kWh','public_rate':'pence/kWh','public_share':'fraction','effective_rate':'pence/kWh','petrol_cost':'GBP/year','ev_energy_cost':'GBP/year','energy_saving':'GBP/year','break_even_rate':'pence/kWh','break_even_share':'fraction','residual_threshold_3yr':'GBP/vehicle','residual_threshold_5yr':'GBP/vehicle','used_reference_value':'GBP/used vehicle'}.items()})
UNITS.update({('A09',k):u for k,u in {'maximum_entitlement':'GBP/eligible order','price_ceiling':'GBP/vehicle','old_entitlement':'GBP/order','new_entitlement':'GBP/order','entitlement_change':'GBP/order'}.items()})
PAIR='B05_Historical_Manufacturer_Price_Comparators_v1_5.csv'
SRC='B05_Source_And_Admissibility_Register_v2_2.csv'
MID='B05_2024_Charging_Mix_And_Residual_Thresholds_v2_2.csv'
END='B05_Original_Energy_Breakeven_v1_5.csv'
EXPECTED={'C21_ELITE':8570,'C22_GS':6665,'C23_DESIGN':11920,'C23_GS':11175,'C24_YES':8390,'M24_GRIFFIN100':7940,'M24_GRIFFIN136':6740}

def rec(a,k,r,loc,geo,pop,period,basis,comp,v,scenario,cls):
    return Record(a,k,cls,r['chain'],json.loads(r['chain'])[-1],loc,geo,pop,*period,UNITS[a,k],basis,comp,D(v),'',scenario,r['sha256'])

def price_values(p,e,g):
    require(all(isinstance(x,D) and x.is_finite() for x in (p,e,g)) and p>0 and e>0 and g>=0,'invalid advertised prices')
    return (p,e,g,e+g,e-p,e+g-p)

def acquisition(inp):
    r,src=inp.table('A07',PAIR); require(len(src)==7 and {x['id'] for x in src}==set(EXPECTED),'price pair inventory'); out=[]; detail=[]
    for i,x in enumerate(src,2):
        k=x['id']; p,e,g=map(D,(x['petrol'],x['ev'],x['grant'])); values=price_values(p,e,g)
        require(values[3:]==tuple(map(D,(x['ev_gross_without_grant_GBP'],x['ev_minus_petrol_net_OTR_GBP'],x['ev_minus_petrol_before_grant_GBP']))),'archived premium identity')
        require(values[4]==EXPECTED[k] and g=={'C21_ELITE':3000,'C22_GS':1500}.get(k,0),'frozen premium or grant anchor'); require(x['grant_status']==('included_in_EV_net_price' if g else 'no_general_PiCG_for_new_private_cars'),'grant status mismatch'); require(x['causal_post2020_status']=='NOT_IDENTIFIED','unexpected causal flag')
        loc=f'CSV row {i}; {k}'; per=(x['source_date'],x['source_date'],f"{x['year']} model vintage; guide dated {x['source_date']}")
        comp=x['petrol_variant']+' versus '+x['ev_variant']+'; '+x['match_quality']+('; alternative comparator, not separate cohort' if k.startswith('M24') else '')
        for field,v in zip(PRICE_KEYS,values): out.append(rec('A07',field,r,loc,'UK manufacturer price reference',x['pair'],per,'nominal advertised OTR/RRP; not transaction',comp,v,k,'advertised_reference_or_derived_premium'))
        detail.append(dict(x,source_archive=r['chain'],member=json.loads(r['chain'])[-1],source_cell_or_row=loc,data_sha256=r['sha256']))
    return out,['A07 seven price pairs: gross/net/grant identities and anchors PASS'],detail

F=(D('5.2'),D('5.3')); E=(D('15.7'),D('16.3')); MILES=(D(6200),D(8900)); SHARES=tuple(map(D,('0','.25','.5','.75','1'))); PUB=(D(56),D(80)); P=D('141.5'); HOME=D('24.9'); PREMIUM=D(8390)

def energy(m,f,e,h,pub):
    require(all(isinstance(x,D) and x.is_finite() for x in (m,f,e,h,pub)),'invalid numeric scenario')
    require(m in MILES and f in (*F,sum(F)/2) and e in (*E,sum(E)/2) and h in SHARES and pub in PUB,'scenario outside approved grid')
    require((f==sum(F)/2)==(e==sum(E)/2),'mixed midpoint/endpoint case not admitted')
    with localcontext() as ctx:
        ctx.prec=40
        d=D('1.609344')*m; rate=(1-h)*HOME+h*pub; ice=d*f*P/10000; ev=d*e*rate/10000; s=ice-ev; be=f*P/e; hs=(be-HOME)/(pub-HOME)
        near(d*e*be/10000,ice,'1e-8'); near(HOME+hs*(pub-HOME),be,'1e-8'); near(d*e*(HOME+hs*(pub-HOME))/10000,ice,'1e-8')
        return dict(mileage=m,distance=d,petrol_efficiency=f,ev_efficiency=e,petrol_rate=P,home_rate=HOME,public_rate=pub,public_share=h,effective_rate=rate,petrol_cost=ice,ev_energy_cost=ev,energy_saving=s,break_even_rate=be,break_even_share=hs,residual_threshold_3yr=PREMIUM-3*s,residual_threshold_5yr=PREMIUM-5*s)

def scenarios(inp):
    ar,contract=inp.table('A08','active_model_contract.csv'); a=next(x for x in contract if x['id']=='A08'); require('6200/8900' in a['parameter_values_and_assumptions'] and 'midpoint base' in a['parameter_values_and_assumptions'],'A08 authority mismatch')
    sr,ss=inp.table('A08',SRC); src={x['id']:x for x in ss}; require(len(src)==len(ss)==11,'source IDs'); require(all(s in src[k]['value'] for k,s in [('SRC03','141.5'),('SRC04','24.9'),('SRC05','5.2–5.3'),('SRC05','15.7–16.3'),('SRC06','6200 and 8900'),('SRC07','56p/kWh'),('SRC07','80p/kWh')]),'archived scenario inputs mismatch')
    nr,nb=inp.get('A08','nts0901.xlsx'); cells=Workbook(nb).cells('NTS0901a_fuel_type_mileage',['A29','B29','F29']); require(cells=={'A29':D(2024),'B29':D(6200),'F29':D(8900)},'raw NTS mileage mismatch')
    _,nt=inp.table('A08','NTS_England_Mileage_by_Fuel_2021_2024_v1_2.csv'); require({x['fuel_type']:D(x['annual_car_miles']) for x in nt if x['survey_year']=='2024' and x['fuel_type'] in ('petrol','battery_electric')}=={'petrol':D(6200),'battery_electric':D(8900)},'archived NTS mismatch')
    pr,ps=inp.table('A08',PAIR); x=next(x for x in ps if x['id']=='C24_YES'); require(D(x['ev'])-D(x['petrol'])==PREMIUM,'Corsa premium mismatch')
    br,bs=inp.table('A08',MID); er,es=inp.table('A08',END); require(len(bs)==18 and len(es)==8,'benchmark row count'); out=[]; detail=[]; seen=set()
    period=('2024-01-01','2024-12-31','2024 price levels; public September snapshot; 3/5-year switching values not forecasts'); geo='England mileage anchors; UK petrol/manufacturer; GB home reference; September public snapshot'; comp='C24_YES equal mileage; certified consumption, no added loss; other net costs zero only for residual threshold; no TCO'; pop='Illustrative Corsa YES pair, not representative buyers'; basis='nominal 2024 reference prices, not actual charging tariff'
    def emit(d,scenario,r,loc,cls):
        require(scenario not in seen,'duplicate scenario'); seen.add(scenario)
        # Shared home-only case has no public-rate-specific switching share; store both in separate threshold records.
        for k,v in d.items():
            if d['public_share']==0 and (k in ('public_rate','break_even_share')): continue
            rr,ll=(nr,'NTS0901a_fuel_type_mileage!B29 or F29; equal distance anchor') if k in ('mileage','distance') else (r,loc)
            out.append(rec('A08',k,rr,ll,geo,pop,period,basis,comp,v,scenario,cls))
        detail.append(dict(scenario_id=scenario,**{k:format(v,'f') for k,v in d.items() if not(d['public_share']==0 and k in ('public_rate','break_even_share'))},public_case='home_shared' if d['public_share']==0 else ('standard' if d['public_rate']==56 else 'rapid'),evidence_class=cls))
    bm={'effective_rate':'effective_electricity_p_per_kWh','petrol_cost':'annual_petrol_cost_gbp','ev_energy_cost':'annual_ev_energy_cost_gbp','energy_saving':'annual_ev_energy_saving_gbp','break_even_rate':'energy_break_even_electricity_p_per_kWh','residual_threshold_3yr':'required_EV_minus_ICE_resale_value_3yr_gbp','residual_threshold_5yr':'required_EV_minus_ICE_resale_value_5yr_gbp'}
    for i,x in enumerate(bs,2):
        m=D(x['annual_equal_miles']); h=D(x['public_share_of_kWh']); case=x['charging_case']; pub=D(80 if 'rapid' in case else 56); d=energy(m,D('5.25'),D(16),h,pub)
        for k,c in bm.items(): near(d[k],D(x[c]),'0.005')
        emit(d,f'MID_{m}_{case}',br,f'CSV row {i}; {case}; independent recomputation','midpoint_scenario')
    for m in MILES:
        for f in F:
            for e in E:
                for pub in PUB:
                    for h in SHARES:
                        if h==0 and pub==80: continue
                        d=energy(m,f,e,h,pub); name=f'END_{m}_{f}_{e}_'+('all_home' if h==0 else f'{pub}_{h}')
                        if h==0:
                            hit=[x for x in es if D(x['equal_distance_miles'])==m and D(x['petrol_L_per_100km'])==f and D(x['ev_kWh_per_100km'])==e]; require(len(hit)==1,'missing original endpoint'); x=hit[0]
                            for k,c in {'petrol_cost':'petrol_cost_gbp_y','ev_energy_cost':'ev_energy_cost_gbp_y','energy_saving':'ev_energy_savings_gbp_y','break_even_rate':'break_even_charging_pence_kWh','residual_threshold_3yr':'three_year_residual_EV_minus_ICE_needed_gbp','residual_threshold_5yr':'five_year_residual_EV_minus_ICE_needed_gbp'}.items(): near(d[k],D(x[c]),'0.005')
                        emit(d,name,ar,'A08; endpoint Cartesian grid; source inputs linked','efficiency_endpoint_scenario')
    # Make shared-home rows rectangular without inventing a public rate or share threshold.
    for d in detail:
        d.setdefault('public_rate',''); d.setdefault('break_even_share','')
    require(len(seen)==90,'18 midpoint plus 72 endpoint cases required')
    require({(D(x['mileage']),D(x['public_share']),x['public_case']) for x in detail if x['evidence_class']=='midpoint_scenario'}=={(m,h,c) for m in MILES for h in SHARES for c in (('home_shared',) if h==0 else ('standard','rapid'))},'midpoint grid coverage')
    # Independent threshold table: no mileage dependence, no clipping to [0,1].
    for f,e in [(D('5.25'),D(16)),*((f,e) for f in F for e in E)]:
        for pub in PUB:
            d=energy(MILES[0],f,e,D(0),pub); sid=f'THRESHOLD_{f}_{e}_{pub}'
            for k in ('petrol_efficiency','ev_efficiency','public_rate','break_even_rate','break_even_share'):
                out.append(rec('A08',k,ar,'A08 threshold equations; linked SRC03–07',geo,pop,period,basis,comp,d[k],sid,'energy_switching_threshold'))
    ur,us=inp.table('A08','B05_2024_Used_Car_Reference_v2_2.csv'); require(len(us)==2 and {D(x['reference_value_gbp']) for x in us}=={D(9925),D(8750)},'used reference anchors')
    for i,x in enumerate(us,2): out.append(rec('A08','used_reference_value',ur,f'CSV row {i}','UK used-market reference',x['model']+'; 3 years; 36000 miles',('2024-08-01','2024-08-31','August 2024 used valuation'),'nominal reported Cap HPI valuation','Unmatched Ultimate trim/cohort; no join to new YES or depreciation estimate',x['reference_value_gbp'],f'USED_{i}','external_nonadditive_reference'))
    return out,['A08 NTS raw cells and archived mileage anchors PASS','A08 seven rounded columns x 18 midpoint cases PASS','A08 six rounded columns x 8 home efficiency endpoints PASS','A08 72 endpoint scenarios and 10 mileage-independent threshold pairs PASS','A08 separate unmatched used references PASS'],detail

# Conditional price bands deliberately exclude exact ceiling equality; the frozen register does not specify it.
RULES=(('legacy','2021-01-01','2021-03-31','Legacy rule before March 2021 change',3000,50000),('mar21','2021-03-01','2021-12-31','March 2021 rule until December change',2500,35000),('dec21','2021-12-01','2022-06-30','December 2021 rule until June 2022 closure',1500,32000),('jun22','2022-06-01','2022-06-30','June 2022 ordinary new-car grant closure',0,None))

def rule_comparisons(inp):
    r,rs=inp.table('A09','active_model_contract.csv'); x=next(x for x in rs if x['id']=='A09'); require(all(t in x['parameter_values_and_assumptions'] for t in ('3000/50000','2500/35000','1500/32000','June22 ordinary closure')),'PiCG rule authority mismatch')
    out=[]; detail=[]; geo='GB/UK scheme scope as frozen; ordinary new private car orders'; pop='Fixed vehicle/order otherwise meeting applicable scheme conditions; capped grant amount binding where eligible'; basis='nominal statutory entitlement, not household realised cost'; loc='A09 controlling contract; month precision only (date bounds are overlapping markers, not exact validity intervals); archived SRC11 and price guides linked'
    for name,start,end,label,grant,cap in RULES:
        for k,v in [('maximum_entitlement',grant),('price_ceiling',cap)]:
            if v is None: continue
            out.append(rec('A09',k,r,loc,geo,pop,(start,end,label),basis,'Rule chronology; no permanent legacy baseline',v,name,'conditional_statutory_rule'))
    for old,new in zip(RULES,RULES[1:]):
        on,_,_,_,og,oc=old; nn,start,end,label,ng,nc=new
        bands=[(f'price strictly below £{nc}',og,ng),(f'£{nc} < qualifying price < £{oc}',og,0),(f'price strictly above £{oc}',0,0)] if nc else [(f'price strictly below £{oc}',og,0),(f'price strictly above £{oc}',0,0)]
        for j,(band,v0,v1) in enumerate(bands,1):
            sid=f'{on}_to_{nn}_band{j}'; comp=band+'; same order otherwise eligible and capped grant amount binding in each eligible regime; no equality-at-ceiling inference; no adoption or pass-through claim'
            for k,v in [('old_entitlement',v0),('new_entitlement',v1),('entitlement_change',v1-v0)]: out.append(rec('A09',k,r,loc,geo,pop,(start,end,label),basis,comp,v,sid,'conditional_adjacent_rule_comparison'))
            detail.append(dict(scenario_id=sid,old_rule=on,new_rule=nn,price_band=band,old_entitlement=v0,new_entitlement=v1,entitlement_change=v1-v0,qualification=comp))
    require(len(detail)==8,'PiCG scenario coverage'); return out,['A09 four rule vintages and eight adjacent price-band entitlement identities PASS'],detail
