"""Frozen-contract publication renderer. No scientific re-estimation.
All main panels are selections/pivots of authenticated P6 results. Display
rounding and unit rescaling occur only in presentation; backing CSVs stay exact.
"""
from __future__ import annotations
import argparse,csv,hashlib,html,io,json,platform,shutil,zipfile,importlib.metadata as md
from decimal import Decimal as D
from pathlib import Path
from collections import defaultdict
from .provenance import require,file_digest

BASE=Path(__file__).resolve().parents[2]
DESIGN_PIN='96a65e2f9a83d53ed8f3acff57f7a3f78ca7d2b8e29f19f752d8bb48bcd341f6'
IDS=[f'{p}{i}' for p,n in [('T',5),('F',5),('S',6)] for i in range(1,n+1)]
COLORS=['#126782','#b75a24','#4a7b47','#785b94','#666666']

def digest(b):return hashlib.sha256(b).hexdigest()
def read(b):return list(csv.DictReader(io.StringIO(b.decode('utf-8-sig'))))
def csvbytes(rows):
    require(bool(rows),'empty output table');f=io.StringIO(newline='');w=csv.DictWriter(f,fieldnames=list(rows[0]),lineterminator='\n');w.writeheader();w.writerows(rows);return f.getvalue().encode()
def pick(rows,**filters):return [r for r in rows if all(r[k]==v for k,v in filters.items())]
def one(rows,**filters):
    x=pick(rows,**filters);require(len(x)==1,f'expected unique result: {filters}, got {len(x)}');return x[0]
def val(rows,**filters):
    r=one(rows,**filters);require(r['value']!='' and not r['missing_reason'],'cannot plot missing result');return r['value']
def project(rows,fields):return [{label:r[key] for key,label in fields} for r in rows]
def fmt(v,n=2):
    d=D(v);return f'{abs(d) if d==0 else d:,.{n}f}'
def escaped(v):return html.escape(str(v))

class Inputs:
    def __init__(self,design,results=None):
        require(file_digest(design)==DESIGN_PIN,'design archive hash mismatch');self.design=design
        self.report=json.loads((BASE/'evidence/P6_development_report.json').read_text());self.expected=self.report['outputs'];require(len(self.expected)==36,'P6 file inventory mismatch')
        self.data={}
        for name,h in self.expected.items():
            paths=[results/name] if results else list((BASE/'evidence').glob('p*_results/'+name))
            require(len(paths)==1 and paths[0].is_file() and not paths[0].is_symlink(),f'missing/ambiguous input: {name}')
            b=paths[0].read_bytes();require(digest(b)==h,f'P6 output hash mismatch: {name}');self.data[name]=b
        self.registry=(results/'source_registry.json' if results else BASE/'evidence/P6_source_registry.json').read_bytes()
        require(self.registry==(BASE/'evidence/P6_source_registry.json').read_bytes(),'source registry mismatch')
        with zipfile.ZipFile(design) as z:
            for p in (BASE/'contracts').glob('*.csv'):
                require(p.read_bytes()==z.read('registers/'+p.name),f'frozen contract mismatch: {p.name}')
            require((BASE/'contracts/IMPLEMENTATION_CONTRACT.md').read_bytes()==z.read('IMPLEMENTATION_CONTRACT.md'),'implementation contract mismatch')
        self.contract=read((BASE/'contracts/manuscript_output_contract.csv').read_bytes());require([r['output_id'] for r in self.contract]==IDS,'output contract order mismatch')
        self.canon=[r for i in range(2,7) for r in self.table(f'canonical_P{i}.csv')];require(len(self.canon)==3133,'canonical count mismatch');require(all(r['active_id'] in [f'A{i:02}' for i in range(1,16)] for r in self.canon),'disabled/unknown result')
    def table(self,name):return read(self.data[name])
    def a(self,id,**kw):return pick(self.canon,active_id=id,**kw)

class Writer:
    def __init__(self,out,inp):self.out=out;self.inp=inp;self.cover={};self.sections=[];self.captions=[];self.paths=set()
    def put(self,id,name,b):
        p=self.out/id/name;require(str(p.relative_to(self.out)) not in self.paths,'duplicate output path');p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(b);self.paths.add(str(p.relative_to(self.out)));return p
    def table(self,id,name,rows):return self.put(id,name,csvbytes(rows))
    def copy(self,id,name):return self.put(id,name,self.inp.data[name])
    def canon(self,id,active):return self.table(id,'canonical_backing.csv',[r for r in self.inp.canon if r['active_id'] in active])
    def begin(self,id,caption):
        c=one(self.inp.contract,output_id=id);self.cover[id]={'title':c['title'],'placement':c['placement'],'active_equations':c['active_equations'],'content_and_axes':c['content_and_axes'],'stop_rule':c['stop_rule'],'caption':caption};self.captions.append({'output_id':id,'caption':caption});self.sections.append(f'<section id="{id}"><h2>{id}. {escaped(c["title"])}</h2><p class="caption">{escaped(caption)}</p>')
    def panel(self,id,name,title,rows,display=None):
        self.table(id,name+'.csv',rows);d=display if display is not None else rows
        cols=list(d[0]);self.sections.append('<h3>'+escaped(title)+'</h3><div class="scroll"><table><thead><tr>'+''.join('<th>'+escaped(c)+'</th>' for c in cols)+'</tr></thead><tbody>'+''.join('<tr>'+''.join('<td>'+escaped(r[c])+'</td>' for c in cols)+'</tr>' for r in d)+'</tbody></table></div>')
    def note(self,text):self.sections.append('<p class="note">'+escaped(text)+'</p>')
    def end(self,id):self.sections.append(f'<p class="link"><a href="{id}/">Backing files: {id}/</a></p></section>')
    def figure(self,id,fig):
        import matplotlib.pyplot as plt
        # Fixed metadata, deterministic fonts and layout; no timestamps in PDF.
        p=self.out/id;p.mkdir(parents=True,exist_ok=True)
        for ext,kw in [('pdf',{'metadata':{'CreationDate':None,'ModDate':None,'Creator':'household-incidence P7'}}),('png',{'dpi':300,'metadata':{'Software':'household-incidence P7'}})]:
            name=f'{id}.{ext}';fig.savefig(p/name,**kw);self.paths.add(f'{id}/{name}')
        plt.close(fig);self.sections.append(f'<img class="figure" src="{id}/{id}.png" alt="{escaped(self.cover[id]["caption"])}"><p class="link"><a href="{id}/{id}.pdf">Vector PDF</a> · <a href="{id}/{id}.png">300 dpi PNG</a></p>')
    def finish(self):
        require(set(self.cover)==set(IDS),'incomplete output coverage');require(all(any(x.startswith(id+'/') for x in self.paths) for id in IDS),'empty output group')
        captions=csvbytes(self.captions);(self.out/'captions.csv').write_bytes(captions)
        cover=[{'output_id':id,**self.cover[id],'files':'; '.join(sorted(p for p in self.paths if p.startswith(id+'/')))} for id in IDS];(self.out/'output_coverage.csv').write_bytes(csvbytes(cover))
        nav=' '.join(f'<a href="#{i}">{i}</a>' for i in IDS)
        css='''body{font:14px/1.48 Arial,sans-serif;color:#182532;max-width:1180px;margin:36px auto;padding:0 22px}header{border-bottom:2px solid #126782;padding-bottom:20px}h1{font-size:28px;line-height:1.2}h2{font-size:21px;color:#163d51;border-bottom:1px solid #b6c8d0;padding-bottom:7px}h3{font-size:15px;margin:18px 0 7px}section{margin:34px 0 46px}nav{display:flex;flex-wrap:wrap;gap:14px;margin-top:16px}a{color:#126782}table{border-collapse:collapse;width:100%;font-variant-numeric:tabular-nums;font-size:12px}th{background:#eaf1f4;color:#183c4d;text-align:left;border-bottom:1.5px solid #597d8e}td,th{padding:6px 8px;vertical-align:top;border-bottom:1px solid #dce4e8}td{overflow-wrap:anywhere}tr:nth-child(even){background:#f8fafb}.scroll{overflow:auto}.caption{color:#344d59;max-width:100ch}.note,.link{font-size:12px;color:#51626c}.figure{display:block;width:min(100%,920px);height:auto;margin:18px auto}.meta{color:#526b77;font-size:13px}@media print{body{margin:10mm;font-size:10pt}nav,.link{display:none}section{break-before:page}thead{display:table-header-group}tr{break-inside:avoid}table{font-size:8pt}.figure{width:100%}}'''
        body='<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Household financial incidence — v1.0.0</title><style>'+css+'</style><body><header><p class="meta">2026_ENERGY_POLICY | Restricted v3.0 | v1.0.0 private production release</p><h1>Historical financial flows and conditional household incentives in Great Britain’s decarbonisation transition, 2021–2024</h1><p>Manuscript tables, figures and supplementary evidence. Private review only. No national causal net cost, population extrapolation or submission authorisation.</p><nav>'+nav+'</nav></header>'+''.join(self.sections)+'</body></html>\n'
        (self.out/'manuscript_outputs.html').write_text(body,encoding='utf-8')
        files=[{'path':str(p.relative_to(self.out)),'bytes':p.stat().st_size,'sha256':file_digest(p)} for p in sorted(self.out.rglob('*')) if p.is_file()];(self.out/'output_manifest.csv').write_bytes(csvbytes(files))
        return cover,files

def tariff_panels(i):
    windows=[]
    for period,q in [('2021 Apr–Sep','2900'),('2022 Oct–Dec','2900'),('2023Q4','2700'),('2024Q4','2700')]:
        base=one([r for r in i.a('A02',estimand_id='cap_reference',geography='GB',period_label=period) if r['comparator'].startswith(q+' electricity')]);rs=i.a('A02',period_label=period,geography='GB',comparator=base['comparator']);windows.append({'Window':period,'Electricity kWh/year':val(rs,estimand_id='electricity_reference'),'Gas kWh/year':val(rs,estimand_id='gas_reference'),'Cap GBP/year':base['value'],'Basis':base['comparator'],'VAT':base['price_basis']})
    epg=i.a('A02',geography='GB Eastern region');e=[{'Window':'2022 Oct–Dec','Scope':'Eastern; annualised; 2900/12000 kWh; VAT included','Measure':k,'GBP/year':val(epg,estimand_id=k)} for k in ['cap_reference','epg_reference','cap_minus_epg_reference']]
    des=[{'Calendar year':y,**{k+' GBP/year':val(i.a('A02',period_label=y),estimand_id='desnz_'+k) for k in ['electricity','gas','combined']}} for y in ['2021','2022','2023','2024']]
    return windows,e,des

def grant_panel(i):
    out=[]
    for tech in ['ASHP','GSHP']:
        for a in ['0','0.5','1']:
            rs=i.a('A05',scenario_id=f'{tech}_retention_{a}');out.append({'Technology':tech,'Retention':a,'Old grant GBP':val(rs,estimand_id='old_grant'),'New grant GBP':val(rs,estimand_id='new_grant'),'Household cost change GBP':val(rs,estimand_id='consumer_cost_change'),'Fiscal grant change GBP':val(rs,estimand_id='fiscal_grant_change')})
    return out

def main_tables(w,i):
    w.begin('T1','Selected chronology and evidence map. P0 legacy, P1 incremental rule change, P2 emergency intervention, P3 external shock, P4 excluded or unidentified increment. Dates and scopes as recorded in frozen evidence; not a complete policy inventory.')
    r=i.table('A01_policy_chronology.csv');w.copy('T1','A01_policy_chronology.csv')
    # Display-only restricted-scope corrections. Raw chronology remains byte-identical.
    amendments={
        'P15':{'admitted_claim':'Observed administrative EBSS delivery and payment instances only; no observed household bill incidence','comparator':'Emergency relief; distinguish delivered credits, allocations and fiscal outlays; not a decarbonisation benefit'},
        'P16':{'admitted_claim':'Illustrative annualised cap/EPG reference comparison only; no observed household bill incidence','comparator':'Eastern-region cap and EPG on a common reference basis; not a fiscal payment'},
        'VAT_03':{'event':'Existing residential: outside prior social-condition categories; installer purchase cost of materials <=60% of total customer charge','comparator':'5% of qualifying integrated installation supply vs zero'},
        'VAT_04':{'event':'Existing residential: outside prior social-condition categories; installer purchase cost of materials >60% of total customer charge','comparator':'20% of allocated taxable materials sale value and 5% of remaining supply vs zero'},
    }
    require(all(len(pick(r,policy_id=k))==1 for k in amendments),'T1 correction target missing or ambiguous')
    display=[dict(x,**amendments.get(x['policy_id'],{})) for x in r]
    w.panel('T1','policy_map','A. Policy chronology',project(display,[('policy_id','ID'),('event','Event'),('date_scope','Effective date / scope'),('active_class','Class'),('comparator','Comparator'),('admitted_claim','Admitted estimand'),('excluded_claim','Excluded claim')]))
    w.note('BOUNDARY marks the 18 November 2020 cut-off, not a policy category. The legal 60% test uses installer purchase cost divided by total customer charge, not taxable materials sale share. Four rows have restricted-scope display clarifications; A01_policy_chronology.csv in T1 and S1 preserves the original archived wording as evidence, not as admitted claims. See S6 legal register.')
    w.copy('T1','A09_entitlement_comparisons.csv');w.panel('T1','PiCG','B. Conditional PiCG adjacent rule comparisons',project(i.table('A09_entitlement_comparisons.csv'),[(k,k) for k in ['old_rule','new_rule','price_band','old_entitlement','new_entitlement','entitlement_change','qualification']]));w.canon('T1',['A09']);w.end('T1')
    w.begin('T2','Nominal pounds. Annualised GB tariff reference windows use their own consumption bases; UK DESNZ annual reported benchmarks and GB EBSS October 2022–March 2023 administrative flows are separate measures, not additive. The Eastern EPG comparison is illustrative, not a fiscal payment.');windows,epg,des=tariff_panels(i);w.panel('T2','cap_windows','A. Ofgem reference windows',windows,[dict(r,**{'Cap GBP/year':fmt(r['Cap GBP/year'])}) for r in windows]);w.panel('T2','eastern_epg','B. Eastern regional comparison',epg,[dict(r,**{'GBP/year':fmt(r['GBP/year'])}) for r in epg]);w.panel('T2','desnz_annual','C. DESNZ annual reported benchmark (UK published basis)',des)
    ebss=i.a('A03');r=[{'Measure':x['estimand_id'],'Population / meter category':x['population'],'Value':x['value'],'Unit':x['unit']} for x in ebss];w.panel('T2','ebss','D. Final EBSS administrative release, including unallocated residuals',r,[dict(x,Value=fmt(x['Value'],0)) for x in r]);w.note('Payment instances are not distinct households. Allocation minus delivery is not audited fiscal saving. No additional deduction from already net-paid expenditure.');w.canon('T2',['A02','A03']);w.end('T2')
    w.begin('T3','England and Wales BUS paid grants by scheme year; cumulative March 2025 includes a period beyond the central window. Conditional BUS and GB solar VAT comparisons are per fixed eligible installation, with assumed retention, not realised household savings.');r=[{'Measure':x['estimand_id'],'Scope':x['population'],'Period':x['period_label'],'Value':x['value'],'Unit':x['unit']} for x in i.a('A04') if x['estimand_id'] in ('paid_grants','domestic_status_count')];w.panel('T3','bus_counts','A. Reported paid grants and domestic status',r,[dict(x,Value=fmt(x['Value'],0)) for x in r]);w.panel('T3','bus_grants','B. October 2023 grant rule scenarios (GBP/eligible installation)',grant_panel(i));vat=i.table('A12_VAT_scenarios.csv');vd=project(vat,[(k,k.replace('_',' ')) for k in ['prior_legal_regime','materials_sale_share','consumer_retention','prior_vat','household_cost_change','supplier_receipts_change','tax_receipts_change']]);w.panel('T3','vat','C. April 2022 VAT rule scenarios (GBP/eligible supply; net pre-reform invoice £10,000)',vd,[{k:fmt(v,2) if k in ['prior vat','household cost change','supplier receipts change','tax receipts change'] else v for k,v in r.items()} for r in vd]);w.note('Fiscal reporting vintages are retained separately in S6; no historical cash-flow reconciliation or quote-to-saving inference. The VAT legal category is established independently of materials sale share; 100% is a limiting case. Blank sale share is not applicable.');w.canon('T3',['A04','A05','A12']);w.end('T3')
    w.begin('T4','Seven UK manufacturer advertised on-the-road price comparisons, nominal GBP/vehicle. Prices are not observed transactions or a representative cohort. Model year is not necessarily source publication year; Mokka rows are alternative comparators.');pairs=i.table('A07_price_pairs.csv');w.copy('T4','A07_price_pairs.csv');r=project(pairs,[('year','Model year'),('pair','Pair'),('petrol_variant','Petrol variant'),('ev_variant','EV variant'),('petrol','Petrol GBP'),('ev','EV net GBP'),('grant','Included grant GBP'),('ev_gross_without_grant_GBP','EV gross GBP'),('ev_minus_petrol_net_OTR_GBP','Net premium GBP'),('source_date','Publication date'),('match_quality','Comparator limitation')]);w.panel('T4','price_comparisons','A. Advertised vehicle price pairs',r)
    s=i.table('A08_charging_scenarios.csv');r=[]
    for case in ['standard','rapid']:
        m=one(s,scenario_id=f'MID_6200_all_public_{case}');r.append({'Public charging':case,'Public p/kWh':m['public_rate'],'Effective electricity break-even p/kWh':m['break_even_rate'],'Public energy share at break-even':m['break_even_share']})
    w.panel('T4','corsa_thresholds','B. 2024 Corsa YES midpoint energy thresholds only',r,[dict(x,**{'Effective electricity break-even p/kWh':fmt(x['Effective electricity break-even p/kWh'],3),'Public energy share at break-even':fmt(D(x['Public energy share at break-even'])*100,2)+'%'}) for x in r]);w.note('Grant vintage comparisons are in T1; all switching values and endpoint sensitivities in S6. 2021 guide published November 2020. No pooling, cohort depreciation or full TCO.');w.canon('T4',['A07','A08','A09']);w.end('T4')
    w.begin('T5','England NEED balanced panel, 36,944 properties, February–January electricity years. Hypothetical £1/MWh volumetric charge versus equal-property charge. IMD 2025 area quintiles (1 most deprived); not income groups. Positive changes mean increased charge. No actual levy or tax incidence.');g=pick(i.table('A15_financing_groups.csv'),cohort='balanced');b=pick(i.table('A15_financing_balance.csv'),cohort='balanced');fields=[('NEED_electricity_year_Feb_to_Jan','NEED year'),('IMD_2025_area_quintile','IMD quintile'),('n_properties','Properties'),('baseline_GBP_per_property','Old GBP/property'),('flat_GBP_per_property','New GBP/property'),('delta_GBP_per_property','Change GBP/property')];r=project(g,fields);w.panel('T5','balanced_groups','A. Group means',r,[{k:fmt(v,3) if 'GBP' in k else v for k,v in x.items()} for x in r]);r=project(b,[('NEED_electricity_year_Feb_to_Jan','NEED year'),('n_properties','N'),('sample_total_revenue_GBP','Sample revenue GBP'),('flat_GBP_per_property','Equal charge GBP/property'),('property_balance_GBP','Property residual GBP'),('group_balance_GBP','Group residual GBP')]);w.panel('T5','balanced_balance','B. Sample revenue and balance',r,[dict(x,**{'Sample revenue GBP':fmt(x['Sample revenue GBP']),'Equal charge GBP/property':fmt(x['Equal charge GBP/property'],6)}) for x in r]);w.note('The numerical residuals are reported, not rounded to zero in backing data. Annual-valid sensitivity is in S6; no weights or population expansion.');w.canon('T5',['A15']);w.end('T5')

def plot_setup():
    import matplotlib as mpl
    mpl.use('Agg',force=True);mpl.rcParams.update({'font.family':'DejaVu Sans','font.size':9,'axes.labelsize':9,'axes.titlesize':10,'axes.titleweight':'semibold','axes.spines.top':False,'axes.spines.right':False,'axes.grid':False,'axes.axisbelow':True,'pdf.fonttype':42,'ps.fonttype':42,'figure.facecolor':'white','savefig.facecolor':'white','figure.dpi':110,'legend.fontsize':8,'xtick.labelsize':8,'ytick.labelsize':8,'path.simplify':False})
    import matplotlib.pyplot as plt
    return plt

def grid(ax):ax.grid(axis='y',color='#dbe2e7',linewidth=.6);ax.set_axisbelow(True)
def main_figures(w,i):
    plt=plot_setup();import numpy as np
    w.begin('F1','A: DESNZ published annual UK nominal bill benchmarks. B: GB direct-debit annualised cap references at source-vintage consumption bases (electricity/gas kWh/year shown below points); Eastern October 2022 EPG and matching cap shown separately. Reference points are unconnected, not actual bills or quarterly expenditure.');windows,e,des=tariff_panels(i);w.table('F1','cap_windows.csv',windows);w.table('F1','eastern_epg.csv',e);w.table('F1','desnz_annual.csv',des);w.canon('F1',['A02']);fig,axs=plt.subplots(1,2,figsize=(7.4,3.4),layout='constrained');ax=axs[0];ax.bar(range(4),[float(x['combined GBP/year']) for x in des],color=COLORS[0],width=.58);ax.set(xticks=range(4),xticklabels=[x['Calendar year'] for x in des],ylabel='Published benchmark (£/year)',title='(a) DESNZ annual benchmarks',ylim=(0,2400));grid(ax);ax=axs[1];ax.scatter(range(4),[float(x['Cap GBP/year']) for x in windows],s=42,color=COLORS[0],label='GB cap');ax.scatter([1.13],[float(e[0]['GBP/year'])],s=48,marker='s',facecolors='none',edgecolors=COLORS[1],label='Eastern cap');ax.scatter([1.13],[float(e[1]['GBP/year'])],s=45,marker='D',color=COLORS[1],label='Eastern EPG');ax.set(xticks=range(4),xticklabels=['Apr–Sep 21\n2900/12000','Oct–Dec 22\n2900/12000','Oct–Dec 23\n2700/11500','Oct–Dec 24\n2700/11500'],ylabel='Annualised reference (£/year)',title='(b) Ofgem cap and EPG',ylim=(0,4100));ax.tick_params(axis='x',labelsize=7);ax.legend(loc='lower right',frameon=False);grid(ax);w.figure('F1',fig);w.end('F1')
    w.begin('F2','Conditional household cost change (negative = lower cost) per fixed eligible installation under 0%, 50% and 100% assumed consumer retention. A: October 2023 ASHP/GSHP grant uplift, England and Wales. B: April 2022 qualifying GB solar VAT comparison, hypothetical £10,000 net pre-reform supply. Prior legal category is separate from materials sale share; 100% materials is a limiting case. Not observed average benefits.');gr=grant_panel(i);vat=i.table('A12_VAT_scenarios.csv');w.table('F2','bus_scenarios.csv',gr);w.copy('F2','A12_VAT_scenarios.csv');w.canon('F2',['A05','A12']);fig,axs=plt.subplots(1,2,figsize=(7.6,3.8),layout='constrained',sharey=True);x=np.arange(3);ax=axs[0];
    for j,t in enumerate(['ASHP','GSHP']):ax.bar(x+(j-.5)*.32,[float(one(gr,Technology=t,Retention=a)['Household cost change GBP']) for a in ['0','0.5','1']],.32,label=t,color=COLORS[j],hatch=['','//'][j]);
    ax.set(xticks=x,xticklabels=['0%','50%','100%'],xlabel='Assumed consumer retention',ylabel='Household cost change (£/installation)',title='(a) BUS grant uplift');ax.legend(frameon=False,loc='lower left');ax.axhline(0,color='#333333',lw=.7);grid(ax)
    ax=axs[1]
    # Resolve legal-regime labels directly from frozen table; shares exact strings.
    groups=[('already_zero',''),('fully_reduced',''),('split_reduced_standard','0.61'),('split_reduced_standard','0.8'),('split_reduced_standard','1.0')];require(set(groups)=={(r['prior_legal_regime'],r['materials_sale_share']) for r in vat},'VAT categories');labels=['Already zero','Reduced 5%','Split 61%','Split 80%','Split 100%*'];
    for j,((reg,share),label) in enumerate(zip(groups,labels)):
        rs=pick(vat,prior_legal_regime=reg,materials_sale_share=share);rs=sorted(rs,key=lambda r:D(r['consumer_retention']));require(len(rs)==3,'VAT retention grid');ax.bar(x+(j-2)*.15,[float(r['household_cost_change']) for r in rs],.15,label=label,color=COLORS[j],hatch=['','//','\\\\','..','xx'][j]);
    ax.set(xticks=x,xticklabels=['0%','50%','100%'],xlabel='Assumed consumer retention',title='(b) Solar VAT reform');ax.legend(frameon=False,loc='lower left',ncol=1);ax.axhline(0,color='#333333',lw=.7);grid(ax);axs[0].set_ylim(-2850,130);w.figure('F2',fig);w.end('F2')
    w.begin('F3','2024 Corsa YES equal-mileage energy-only scenarios, 6,200 and 8,900 miles/year (England NTS anchors). Public share is share of charged kWh. Petrol annual reference 141.5p/L, home reference 24.9p/kWh, standard/rapid public September 2024 snapshots 56/80p/kWh. Midpoint certified efficiencies 5.25 L/100 km and 16 kWh/100 km; shaded ranges from four approved efficiency endpoints, not confidence intervals. Positive is EV energy saving; no full TCO or additional loss assumption.');s=i.table('A08_charging_scenarios.csv');w.copy('F3','A08_charging_scenarios.csv');w.canon('F3',['A08']);fig,axs=plt.subplots(1,2,figsize=(7.5,3.5),layout='constrained',sharey=True);back=[]
    for ax,m in zip(axs,['6200','8900']):
        for j,case in enumerate(['standard','rapid']):
            pts=[]
            for h in ['0','0.25','0.5','0.75','1']:
                c='home_shared' if h=='0' else case;rs=pick(s,mileage=m,public_case=c,public_share=h);mid=[r for r in rs if r['scenario_id'].startswith('MID_')];end=[r for r in rs if r['scenario_id'].startswith('END_')];require(len(mid)==1 and len(end)==4,'charging plot grid');lo=min(end,key=lambda r:D(r['energy_saving']));hi=max(end,key=lambda r:D(r['energy_saving']));pts.append({'mileage':m,'public_case':case,'public_share':h,'mid_GBP_year':mid[0]['energy_saving'],'low_GBP_year':lo['energy_saving'],'high_GBP_year':hi['energy_saving'],'mid_scenario_id':mid[0]['scenario_id'],'low_scenario_id':lo['scenario_id'],'high_scenario_id':hi['scenario_id']})
            back+=pts;x=[100*float(r['public_share']) for r in pts];mid=[float(r['mid_GBP_year']) for r in pts];lo=[float(r['low_GBP_year']) for r in pts];hi=[float(r['high_GBP_year']) for r in pts];ax.fill_between(x,lo,hi,color=COLORS[j],alpha=.15,linewidth=0);ax.plot(x,mid,color=COLORS[j],ls=['-','--'][j],marker=['o','s'][j],ms=3,label=f'{case.capitalize()} ({[56,80][j]}p/kWh)')
        ax.axhline(0,color='#333333',lw=.8,ls=':');ax.set(xlabel='Public charging energy share (%)',xticks=[0,25,50,75,100],title=f'({"a" if m=="6200" else "b"}) {int(m):,} miles/year');grid(ax);ax.legend(frameon=False,loc='lower left')
    axs[0].set_ylabel('EV energy saving (£/year)');w.table('F3','plot_points.csv',back);w.figure('F3',fig);w.end('F3')
    w.begin('F4','Independent administrative and deployment panels. A/B: GB LCCC eligible settled MWh and signed net payments (positive to generator), 2021–2024, Investment Contracts/AR1/AR2; not physical output or household levy. C: 89 restricted REPD candidates, reported capacity by September 2020 snapshot presence, not induced build. D: GB MCS certified domestic solar installations, 2019–2024; not all installations or generation. No common denominator or causal attribution.');cf=[r for r in i.table('A10_year_round.csv') if r['allocation_round']=='ALL' and r['calendar_year'] in ['2021','2022','2023','2024']];require(len(cf)==4,'CfD year grid');rep=[r for r in i.table('A11_REPD_summary.csv') if r['cohort'] in ['2020_PRELISTED_BUT_NOT_OPERATIONAL','2020_NOT_LISTED__DATE_ONLY_CANDIDATE']];require(len(rep)==2,'REPD categories');mcs=pick(i.table('A11_MCS_annual.csv'),country='GB');require(len(mcs)==6,'GB MCS years');w.table('F4','cfd_annual.csv',cf);w.table('F4','repd_capacity.csv',rep);w.table('F4','mcs_domestic.csv',mcs);w.canon('F4',['A10','A11']);fig,axs=plt.subplots(2,2,figsize=(7.4,5.5),layout='constrained');a,b,c,d=axs.flat;years=[r['calendar_year'] for r in cf];a.bar(years,[float(r['eligible_MWh'])/1e6 for r in cf],color=COLORS[0],width=.62);a.set(title='(a) CfD eligible settled generation',ylabel='TWh (million MWh)');grid(a);p=[float(r['signed_payment'])/1e9 for r in cf];b.bar(years,p,color=[COLORS[0] if v>=0 else COLORS[1] for v in p],width=.62);b.axhline(0,color='#333333',lw=.7);b.set(title='(b) Signed net CfD payments',ylabel='£ billion, nominal');grid(b);c.bar([f'{label}\n(n={r["candidate_count"]})' for label,r in zip(['Present','Absent'],rep)],[float(r['reported_capacity_MW']) for r in rep],color=[COLORS[0],COLORS[1]],width=.55);c.set(title='(c) REPD: September 2020 records',ylabel='Reported capacity (MW)');grid(c);d.bar([r['year'] for r in mcs],[float(r['domestic'])/1000 for r in mcs],color=COLORS[2],width=.65);d.set(title='(d) MCS domestic solar',ylabel='Certified installations (thousands)');grid(d);w.figure('F4',fig);w.end('F4')
    w.begin('F5','England NEED balanced sample (36,944 properties; identical membership in all four years). Mean change in GBP/property after equal-property rather than volumetric allocation of a hypothetical £1/MWh electricity charge. NEED years February–January (2024 includes January 2025). IMD 2025 LSOA area quintile 1 most deprived, 5 least; not income or tax incidence. Positive means higher charge.');g=pick(i.table('A15_financing_groups.csv'),cohort='balanced');require(len(g)==20,'balanced plot rows');w.table('F5','balanced_groups.csv',g);w.copy('F5','A15_financing_balance.csv');w.canon('F5',['A15']);fig,ax=plt.subplots(figsize=(5.7,3.7),layout='constrained');
    for j,y in enumerate(['2021','2022','2023','2024']):
        rs=sorted(pick(g,NEED_electricity_year_Feb_to_Jan=y),key=lambda r:r['IMD_2025_area_quintile']);require(len(rs)==5,'IMD plot grid');ax.plot([int(r['IMD_2025_area_quintile']) for r in rs],[float(r['delta_GBP_per_property']) for r in rs],color=COLORS[j],marker=['o','s','^','D'][j],ls=['-','--','-.',':'][j],ms=4,label=y)
    ax.axhline(0,color='#333333',lw=.8);ax.set(xticks=range(1,6),xticklabels=['1\nMost deprived','2','3','4','5\nLeast deprived'],xlabel='IMD 2025 area deprivation quintile',ylabel='Change (£/property per £1/MWh)');ax.legend(ncol=2,frameon=False,loc='upper right');grid(ax);w.figure('F5',fig);w.end('F5')

def supplements(w,i):
    w.begin('S1','Full source, policy, equation and historical registers, version and hash mapping. D1–D9 are historical evidence, not executable defaults; v3.0 active_model_contract.csv prevails. Disabled A16/A17 are unidentified, never zeros. Private evidence only; public licence review pending.')
    for p in sorted((BASE/'contracts').iterdir()):
        if p.is_file():w.put('S1','active/'+p.name,p.read_bytes())
    with zipfile.ZipFile(i.design) as z:
        n=next(n for n in z.namelist() if 'Model_Design_v1_0_Restricted_Freeze' in n);historic=[]
        with zipfile.ZipFile(io.BytesIO(z.read(n))) as a:
            for p in sorted(a.namelist()):
                if p.startswith('registers/') or p in ['manifest_sha256.csv','IMPLEMENTATION_CONTRACT_v1_0.md','Implementation_Interfaces_v1_0.json']:
                    data=a.read(p);w.put('S1','historical_v1_0/'+p,data);historic.append({'outer_member':n,'inner_member':p,'sha256':digest(data),'authority':'historical evidence; v3.0 supersedes conflicts'})
        require(sum(Path(r['inner_member']).name[:2] in [f'D{j}' for j in range(1,10)] for r in historic)==9,'missing D1-D9 registers');w.table('S1','historical_register_mapping.csv',historic)
        # Preserve other archived source/equation/parameter registers, not private correspondence or raw data.
        extra=[]
        for n in sorted(z.namelist()):
            if not (n.startswith('evidence/') and n.endswith('.zip') and 'Household_Incidence_' in n and 'Model_Design_v1_0' not in n):continue
            with zipfile.ZipFile(io.BytesIO(z.read(n))) as a:
                for p in sorted(a.namelist()):
                    name=Path(p).name.lower()
                    if not name.endswith(('.csv','.json','.txt')) or not any(x in name for x in ('register','source_registry','source_inventory','source_provenance','source_manifest','manifest_sha256','dependencies_and_version_pin','source_locators','source_acquisition_contract','source_admission','source_and_gates','source_download','source_hash_audit','estimand_and_equation_contract','qualification_gates','gate_decisions','module_admission','scientific_decision','policy_chronology','fiscal_and_usage_memoranda','benchmark_and_validation_catalogue','blocker_status','blocker_resolution','retail_transmission_admission','qualification_decisions')):continue
                    # Preserve distinct paths and hash; never extract by raw archive path.
                    data=a.read(p);dest='historical_other/'+Path(n).stem+'/'+p.replace('/','__');w.put('S1',dest,data);extra.append({'outer_member':n,'inner_member':p,'path':dest,'sha256':digest(data),'authority':'historical evidence; v3.0 supersedes conflicts'})
        w.table('S1','additional_register_mapping.csv',extra)
        for p in ['manifest_sha256.csv','checks/integration_audit.csv']:
            w.put('S1','design/'+Path(p).name,z.read(p))
    w.put('S1','source_registry.json',i.registry);w.put('S1','source_map.csv',(BASE/'config/source_map_p5.csv').read_bytes());w.put('S1','P6_development_report.json',(BASE/'evidence/P6_development_report.json').read_bytes());w.copy('S1','A01_policy_chronology.csv');
    for k in range(2,7):w.copy('S1',f'P{k}_lineage.csv');w.copy('S1',f'canonical_P{k}.csv')
    disabled=pick(read((BASE/'contracts/active_model_contract.csv').read_bytes()),status='DISABLED');w.table('S1','disabled_estimands.csv',[{'active_id':r['id'],'value':'','missing_reason':r['hard_boundary'],'status':'DISABLED'} for r in disabled]);w.note('All D1–D9 registers, active overrides and source mapping are supplied in S1. Full precision canonical records include missing-reason fields. The original frozen design ZIP remains the authority for the complete archive; not duplicated here.');w.panel('S1','active_scope','Active contract index',project(read((BASE/'contracts/active_model_contract.csv').read_bytes()),[('id','ID'),('status','Status'),('output_id','Outputs'),('hard_boundary','Hard boundary')]));w.end('S1')
    w.begin('S2','Unweighted England and Wales NEED property sample; valid V flags only, with gas weather corrected and electricity not weather corrected. Separate annual windows, counts, means, medians and paired 2024–2021 property changes. No extrapolation or causal savings.');rs=i.a('A06');fields=[('population','Population / fuel'),('period_label','NEED period'),('estimand_id','Measure'),('scenario_id','Scenario / flag'),('value','Value'),('unit','Unit')];
    for fuel in ['gas','electricity']:
        # Population strings identify fuel; use exact membership rather than matching estimand names.
        f=[r for r in rs if ('gas_weather_corrected' if fuel=='gas' else 'electricity_not_weather_corrected') in r['population']];require(len(f)==43,f'NEED {fuel} count {len(f)}');annual=[r for r in f if r['estimand_id'] in ['sample_count','valid_count','mean_consumption','median_consumption']];paired=[r for r in f if 'paired' in r['estimand_id']];flags=[r for r in f if r['estimand_id']=='flag_count'];
        for name,title,rows in [('annual','annual valid summaries',annual),('paired','paired changes',paired),('flags','validity flags',flags)]:
            data=project(rows,fields);w.panel('S2',fuel+'_'+name,f'{fuel.capitalize()}: {title}',data,[dict(r,Value=fmt(r['Value'],3) if r['Unit'].startswith('kWh') else r['Value']) for r in data])
    w.canon('S2',['A06']);w.end('S2')
    w.begin('S3','Historical qualification evidence: REPD screen and exclusion, LCCC contract crosswalks and AR4 checks, MCS administrative reconciliations, GB–NI and GB category negative identification diagnostics. Previously qualified results retained; no causal re-estimation.');
    names=[n for n in i.data if n.startswith(('A10_','A11_'))];require(len(names)==15,'S3 inventory');
    for n in names:w.copy('S3',n)
    with zipfile.ZipFile(i.design) as z:
        for key, members in [('MCS_VAT_Source_and_Identification',['exploratory_diagnostics_v1_8.json','scientific_decision_v1_9.json','MCS_to_User_Panel_208_row_check.csv']),('B09_GB_Comparator_Qualification',['B09_GB_MCS_Comparator_v2_0_20261118/outputs/summary.json']),('B09_VAT_Adoption_Qualification',['B09_VAT_Source_And_Gates_v1_8.csv'])]:
            n=next(n for n in z.namelist() if key in n and n.endswith('.zip'))
            with zipfile.ZipFile(io.BytesIO(z.read(n))) as a:
                for member in members:w.put('S3','archived_diagnostics/'+Path(member).name,a.read(member))
    w.canon('S3',['A10','A11']);w.panel('S3','repd_screen','REPD screening summary',project(i.table('A11_REPD_summary.csv'),[('cohort','Screen class'),('candidate_count','Projects'),('reported_capacity_MW','MW')]));w.note('All crosswalks, special-project checks, MCS monthly/annual reconciliations, pre-policy slopes and historical noncausal sensitivity models are in the backing files. The non-domestic category discontinuity prevents a causal comparator. AR4 zero eligible settlements do not imply zero physical generation.');w.end('S3')
    w.begin('S4','Archived v1.6 conditional APX/Nord Pool day-ahead wind-price associations (£/MWh per forecast GW), with approximate month-cluster 95% intervals. Full 2021–2023, matched split, annual and partial 2024 sensitivity. No regression refit, universal coefficient or retail conversion.');w.copy('S4','A13_wholesale_sensitivity.csv');w.canon('S4',['A13']);data=project(i.table('A13_wholesale_sensitivity.csv'),[(k,k.replace('_',' ')) for k in ['sample','split','outcome','dup_policy','demand','beta_gbp_MWh_per_GW','cluster_se','ci95_low','ci95_high','n','month_clusters']]);w.panel('S4','estimates','All 26 imported estimates',data,[{k:fmt(v,3) if k in ['beta gbp MWh per GW','cluster se','ci95 low','ci95 high'] else v for k,v in r.items()} for r in data]);
    with zipfile.ZipFile(i.design) as z:
        n=next(n for n in z.namelist() if 'Raw_Audit_and_Matched_Replication' in n)
        with zipfile.ZipFile(io.BytesIO(z.read(n))) as a:
            for p in ['B09_Raw_Source_Integrity_v1_6.json','DEPENDENCIES_AND_VERSION_PIN.txt','README_B09_AUDIT_v1_6.md']:w.put('S4',p,a.read(p))
    w.note('2024 duplicate audit: 106,096 rows, 105,211 unique half-hour timestamps; 883 duplicate groups and 885 excess rows, all in partial 2024. Estimated load differs in all 885 repeated rows; prices and wind/solar forecasts agree. Last timestamp 21 April 2024. Exact source audit and dependencies attached.');w.end('S4')
    w.begin('S5','UK LCF financial years ending 2021–2024, gross and disposable income deciles separately. Weekly nominal mean expenditure in GBP/household and ratios of group means. Housing net/fuel/power includes housing; transport covers all modes. Not England-only, energy-only, individual budget shares or NEED-linked incidence.');r=i.table('A14_LCF_context.csv');w.copy('S5','A14_LCF_context.csv');w.canon('S5',['A14']);
    for definition in ['gross_household_income_decile','disposable_household_income_decile']:
        data=project(pick(r,income_definition=definition),[('FYE','FYE'),('decile','Decile'),('housing_net_fuel_power','Housing, fuel, power GBP/week'),('transport_all_modes','Transport GBP/week'),('total_all','Total GBP/week'),('ratio_housing_net_fuel_power','Housing ratio'),('ratio_transport_all_modes','Transport ratio')]);require(len(data)==40,'LCF definition grid');w.panel('S5',definition,definition.replace('_',' ').capitalize(),data,[{k:fmt(D(v)*100,2)+'%' if 'ratio' in k else fmt(v,2) if 'GBP' in k else v for k,v in x.items()} for x in data])
    w.end('S5')
    w.begin('S6','Scenario endpoints and accounting. All values conditional on frozen comparators; deterministic sensitivities rather than probability distributions. EBSS unallocated residual; BUS fiscal vintages separately; VAT prior legal eligibility and financial partition; all EV charging and resale switching values; annual-valid NEED property sensitivity. No national sum or full TCO.');
    for name in ['A08_charging_scenarios.csv','A09_entitlement_comparisons.csv','A12_VAT_scenarios.csv','A12_VAT_legal_register.csv','A15_financing_groups.csv','A15_financing_balance.csv','A15_sample_audit.csv']:w.copy('S6',name)
    w.canon('S6',['A03','A04','A05','A08','A09','A12','A15']);w.panel('S6','bus_fiscal_vintages','BUS reported fiscal vintages — not reconciled',project([r for r in i.a('A04') if r['estimand_id'] in ['reported_budget_spent','reported_annual_systems']],[('scenario_id','Reporting vintage'),('estimand_id','Measure'),('value','Reported value'),('unit','Unit'),('source_cell_or_row','Source locator')]));w.note('Contemporary annual report figure is the frozen specification quotation, not an independently verified raw annual report cell. The monthly update is a separate source vintage; no final audited cash total selected.');w.panel('S6','bus_retention','BUS conditional grant scenarios',grant_panel(i));w.panel('S6','ebss_residuals','EBSS residual accounting',project([r for r in i.a('A03') if r['estimand_id'] in ['meter_category_residual_GBP','meter_category_residual_instances','allocation_minus_delivery']],[('estimand_id','Measure'),('value','Value'),('unit','Unit')]));data=project(i.table('A15_financing_groups.csv'),[('cohort','Cohort'),('NEED_electricity_year_Feb_to_Jan','NEED year'),('IMD_2025_area_quintile','IMD quintile'),('n_properties','Properties'),('baseline_GBP_per_property','Old GBP/property'),('flat_GBP_per_property','New GBP/property'),('delta_GBP_per_property','Change GBP/property')]);w.panel('S6','financing_sensitivity','Balanced and annual-valid sample comparison',data,[{k:fmt(v,3) if 'GBP' in k else v for k,v in x.items()} for x in data]);w.note('All 90 EV charging cases (including certified efficiency endpoint grid and 3/5-year resale thresholds), 15 VAT partitions and the full legal register are in the backing CSVs. No unmatched used-car valuation applied.');w.end('S6')

def versions():
    expected={}
    for l in (BASE/'requirements-p7.lock').read_text().splitlines():
        if l and not l.startswith('#'):k,v=l.split('==');expected[k]=v
    actual={k:md.version(k) for k in expected};require(actual==expected,'plotting dependency lock mismatch');return actual

def generate(design,out,results=None):
    require(not out.exists(),'fresh publication output directory required');deps=versions();i=Inputs(design,results);w=Writer(out,i);main_tables(w,i);main_figures(w,i);supplements(w,i);cover,files=w.finish();report={'status':'PASS_P7_GENERATION','scope':'restricted private manuscript outputs; submission HOLD','design_sha256':DESIGN_PIN,'input_mode':'fresh P6 results' if results else 'verified archived P6 outputs','input_hashes':i.expected,'output_ids':[r['output_id'] for r in cover],'output_count':len(cover),'files':len(files),'environment':{'python':platform.python_version(),'platform':platform.platform(),'packages':deps},'output_manifest_sha256':file_digest(out/'output_manifest.csv')};return report

def main():
    a=argparse.ArgumentParser();a.add_argument('--design',type=Path,required=True);a.add_argument('--output',type=Path,required=True);a.add_argument('--results',type=Path);args=a.parse_args();report=generate(args.design,args.output,args.results);print(json.dumps(report,indent=2))
if __name__=='__main__':main()
