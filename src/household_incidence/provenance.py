"""Authenticate the immutable design and materialize exact mapped members only."""
import csv, hashlib, io, json, os, stat, zipfile
from pathlib import Path, PurePosixPath

ROOT_SHA = '96a65e2f9a83d53ed8f3acff57f7a3f78ca7d2b8e29f19f752d8bb48bcd341f6'
class GateError(RuntimeError): pass

def require(ok, msg):
    if not ok: raise GateError(msg)

def digest(b): return hashlib.sha256(b).hexdigest()
def file_digest(p):
    with Path(p).open('rb') as f: return hashlib.file_digest(f, 'sha256').hexdigest()
def rows(b): return list(csv.DictReader(io.StringIO(b.decode('utf-8-sig'))))
def safe_name(n):
    p=PurePosixPath(n)
    require(not p.is_absolute() and '..' not in p.parts and '\\' not in n and ':' not in n and str(p)==n.rstrip('/'), f'unsafe archive path {n}')

def check_zip(z):
    names=z.namelist(); require(len(names)==len(set(names)), 'duplicate zip names')
    for i in z.infolist():
        safe_name(i.filename)
        require(not stat.S_ISLNK(i.external_attr >> 16), 'symlink in archive')
    require(z.testzip() is None, 'zip CRC failure')

def check_manifest(z, name, base=''):
    records=rows(z.read(name)); seen=set()
    for r in records:
        n=base+(r.get('path') or r.get('relative_path') or r.get('file'))
        safe_name(n); require(n not in seen,'duplicate manifest member'); seen.add(n)
        b=z.read(n); require(len(b)==int(r.get('bytes') or r.get('size_bytes')) and digest(b)==r['sha256'], f'manifest mismatch {n}')
    return len(records)

def resolve(z, chain):
    require(bool(chain),'empty source chain')
    for n in chain: safe_name(n)
    b=z.read(chain[0])
    for n in chain[1:]:
        with zipfile.ZipFile(io.BytesIO(b)) as child: b=child.read(n)
    return b

def authenticate(archive, config, contracts, dest):
    require(file_digest(archive)==ROOT_SHA,'frozen design ZIP hash mismatch')
    dest=Path(dest); require(not dest.exists(),'destination already exists; use a fresh run directory')
    mapping=rows(Path(config).read_bytes()); seen=set(); cache={}; registry=[]
    with zipfile.ZipFile(archive) as z:
        check_zip(z); count=check_manifest(z,'manifest_sha256.csv')
        manifest=rows(z.read('manifest_sha256.csv'))
        require({r['path'] for r in manifest}=={n for n in z.namelist() if not n.endswith('/') and n!='manifest_sha256.csv'},'root inventory mismatch')
        require(count==28,'root manifest count')
        # Confirm all distributed contract copies, not only the active register.
        for p in Path(contracts).iterdir():
            n=p.name if p.suffix=='.md' else 'registers/'+p.name
            require(p.read_bytes()==z.read(n),f'contract mismatch {p.name}')
        hist=total=crc=0
        for a in rows(z.read('registers/archive_provenance.csv')):
            # first column is the archive name; header varies from other manifests.
            n='evidence/'+next(iter(a.values())); b=z.read(n)
            require(digest(b)==a['sha256'],'historical archive mismatch '+n)
            with zipfile.ZipFile(io.BytesIO(b)) as child:
                check_zip(child); crc+=1
                ms=[x for x in child.namelist() if PurePosixPath(x).name=='manifest_sha256.csv']
                if ms:
                    require(len(ms)==1,'ambiguous archive manifest'); m=ms[0]
                    base='' if m.startswith('08_MANIFEST/') else m.rpartition('/')[0]+('/' if '/' in m else '')
                    total+=check_manifest(child,m,base); hist+=1
        require((hist,total,crc)==(14,223,16),'historical counts mismatch')
        ext=next(n for n in z.namelist() if 'External_Source_Admission' in n and n.endswith('.zip'))
        with zipfile.ZipFile(io.BytesIO(z.read(ext))) as e:
            with zipfile.ZipFile(io.BytesIO(e.read('raw_external.zip'))) as r:
                check_zip(r); external=rows(e.read('results/Source_Hash_Audit_v1_2.csv'))
                for x in external:
                    b=r.read(x['archive_path']); require(len(b)==int(x['bytes']) and digest(b)==x['sha256'],'external source mismatch')
                require(len(external)==10,'external count mismatch')
        active={r['id'] for r in rows(z.read('registers/active_model_contract.csv'))}
        require({r['active_id'] for r in mapping}==active,'source-map coverage mismatch')
        for r in mapping:
            chain=tuple(json.loads(r['chain'])); k=(r['active_id'],chain)
            require(k not in seen,'duplicate source map key'); seen.add(k)
            if chain not in cache:
                b=resolve(z,chain); require(len(b)==int(r['bytes']) and digest(b)==r['sha256'],'source map mismatch '+str(chain))
                cache[chain]=(r['sha256'],len(b))
            require(cache[chain]==(r['sha256'],int(r['bytes'])),'conflicting source pin')
            registry.append(dict(r,local_path='sources/'+r['sha256']+'/'+PurePosixPath(chain[-1]).name))
        # Only create output after all pins validate. No archive scripts executed here.
        dest.mkdir(parents=True)
        for r in registry:
            p=dest/r['local_path']
            if not p.exists():
                p.parent.mkdir(parents=True,exist_ok=True)
                p.write_bytes(resolve(z,json.loads(r['chain']))); p.chmod(0o444)
                require(file_digest(p)==r['sha256'],'materialized hash mismatch')
        for p in sorted((dest/'sources').rglob('*'),reverse=True):
            if p.is_dir(): p.chmod(0o555)
        (dest/'sources').chmod(0o555)
    return registry, dict(root_entries=count,historical_manifests=hist,historical_entries=total,archive_crc=crc,external_hashes=len(external),source_assignments=len(registry),unique_chains=len(cache),design_sha256=ROOT_SHA)

class SourceStore:
    def __init__(self, run, registry): self.run=Path(run); self.registry=registry
    def read(self, active_id, chain):
        hits=[r for r in self.registry if r['active_id']==active_id and json.loads(r['chain'])==list(chain)]
        require(len(hits)==1,'unadmitted source request'); r=hits[0]
        p=self.run/r['local_path']; require(not p.is_symlink() and p.is_file(),'source missing or symlink')
        b=p.read_bytes(); require(digest(b)==r['sha256'] and len(b)==int(r['bytes']),'source changed before parse'); return b
