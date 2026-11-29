import csv,hashlib
from pathlib import Path
base=Path(__file__).resolve().parent
with (base/'manifest.csv').open() as f: rows=list(csv.DictReader(f))
expected={r['path'] for r in rows};assert len(expected)==len(rows)
actual={p.relative_to(base).as_posix() for p in base.rglob('*') if p.is_file() and not set(p.relative_to(base).parts[:-1]) & {'.git','__pycache__','external','inputs','full_results','display_results','example_results','.venv'} and p.name!='manifest.csv'}
assert actual==expected, f'inventory mismatch: {actual^expected}'
for r in rows:
 p=base/r['path']; assert p.is_file() and not p.is_symlink() and p.stat().st_size==int(r['bytes']) and hashlib.sha256(p.read_bytes()).hexdigest()==r['sha256'],r['path']
print(f'PASS {len(rows)} files')
