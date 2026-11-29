"""Canonical 18-field record; Decimal values; explicit nulls and scoped keys."""
from dataclasses import dataclass, fields, asdict
from decimal import Decimal
from datetime import date
import csv, io, re
from .provenance import require, GateError

@dataclass(frozen=True, slots=True)
class Record:
    active_id: str
    estimand_id: str
    evidence_class: str
    source_archive: str
    member: str
    source_cell_or_row: str
    geography: str
    population: str
    time_start: str
    time_end: str
    period_label: str
    unit: str
    price_basis: str
    comparator: str
    value: Decimal | None
    missing_reason: str
    scenario_id: str
    data_sha256: str

    def validate(self, authority, registry, units):
        authority.require_enabled(self.active_id)
        for f in fields(self):
            if f.name=='value': continue
            v=getattr(self,f.name); require(isinstance(v,str),f'{f.name} must be string')
            if f.name!='missing_reason': require(bool(v.strip()),f'empty {f.name}')
        require(self.value is None or isinstance(self.value,Decimal) and self.value.is_finite(),'invalid numeric value')
        require(bool(self.missing_reason.strip())==(self.value is None),'null must have reason; numeric must not')
        require(date.fromisoformat(self.time_start)<=date.fromisoformat(self.time_end),'reversed period')
        require(re.fullmatch('[0-9a-f]{64}',self.data_sha256) is not None,'invalid hash')
        require((self.active_id,self.estimand_id) in units and units[self.active_id,self.estimand_id]==self.unit,'unregistered estimand or unit mismatch')
        require(any(r['active_id']==self.active_id and r['sha256']==self.data_sha256 and r['chain']==self.source_archive and self.member==__import__('json').loads(r['chain'])[-1] for r in registry),'source not admitted for module')
    def key(self):
        return (self.active_id,self.estimand_id,self.geography,self.population,self.time_start,self.time_end,self.period_label,self.price_basis,self.comparator,self.scenario_id)

class Authority:
    def __init__(self, records):
        self.records={r['id']:r for r in records}
        require(len(records)==len(self.records)==17 and set(self.records)=={f'A{i:02}' for i in range(1,18)},'invalid authority IDs')
        require({k for k,v in self.records.items() if v['status']=='DISABLED'}=={'A16','A17'},'disabled contract mismatch')
        require(self.records['A13']['status']=='SUPPLEMENT','A13 status mismatch')
    def require_enabled(self, active_id):
        require(active_id in self.records,'unknown active ID')
        require(self.records[active_id]['status']!='DISABLED',f'{active_id}: disabled estimand, no execution')
    def dispatch(self, active_id, implementations, *args, **kwargs):
        self.require_enabled(active_id)
        require(active_id in implementations, f'{active_id}: module not implemented')
        return implementations[active_id](*args,**kwargs)

NAMES=[f.name for f in fields(Record)]
def canonical_csv(records, authority, registry, units):
    seen=set(); records=list(records)
    for r in records:
        r.validate(authority,registry,units); require(r.key() not in seen,'duplicate canonical key'); seen.add(r.key())
    s=io.StringIO(newline=''); w=csv.DictWriter(s,fieldnames=NAMES,lineterminator='\n'); w.writeheader()
    for r in sorted(records,key=lambda r:r.key()):
        d=asdict(r); d['value']='' if r.value is None else format(r.value,'f'); w.writerow(d)
    return s.getvalue().encode('utf-8')

def read_canonical(b, authority, registry, units):
    r=csv.DictReader(io.StringIO(b.decode('utf-8'))); require(r.fieldnames==NAMES,'canonical header mismatch'); out=[]
    for x in r:
        require(set(x)==set(NAMES) and all(v is not None for v in x.values()),'invalid canonical row'); x['value']=None if x['value']=='' else Decimal(x['value']); out.append(Record(**x))
    canonical_csv(out,authority,registry,units); return out

def require_common_scope(left,right):
    """Necessary, not sufficient, join/aggregation precondition; module-specific checks still required."""
    for f in ('geography','population','time_start','time_end','period_label','unit','price_basis'):
        require(getattr(left,f)==getattr(right,f),f'incompatible {f}')
