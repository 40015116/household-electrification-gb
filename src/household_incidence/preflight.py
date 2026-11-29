"""P1 infrastructure only; no scientific estimand executed."""
import argparse, json, platform, sys, resource, shutil, csv, os, subprocess, tempfile, zipfile
from pathlib import Path
from .provenance import authenticate, require, rows, file_digest
from .schema import Authority

def rss_bytes(who=resource.RUSAGE_SELF):
    n=resource.getrusage(who).ru_maxrss
    return n if sys.platform=='darwin' else n*1024

def main():
    p=argparse.ArgumentParser(); p.add_argument('--design',required=True,type=Path); p.add_argument('--run',required=True,type=Path); p.add_argument('--require-mac',action='store_true'); a=p.parse_args()
    base=Path(__file__).resolve().parents[2]
    require(sys.version_info[:3] in ((3,13,5),(3,13,16)),'P1 requires Python 3.13.5 or 3.13.16')
    native=platform.system()=='Darwin' and platform.machine()=='arm64'
    if a.require_mac: require(native,'native ARM64 macOS required')
    require(a.run.parent.is_dir(),'run parent missing'); require(shutil.disk_usage(a.run.parent).free>=2*1024**3,'less than 2 GiB free')
    # RLIMIT_AS works on Linux; macOS resource usage is measured (not a live watchdog).
    if sys.platform=='linux':
        cap=8*1024**3; soft,hard=resource.getrlimit(resource.RLIMIT_AS); resource.setrlimit(resource.RLIMIT_AS,(min(cap,hard) if hard!=-1 else cap,hard))
    require(file_digest(base/'config/source_map.csv')=='2a777712e55a9869382c8c4b2e8bb17da9a226fdb3d3a7a843cc0a264c123def','source map pin mismatch')
    reg, report=authenticate(a.design,base/'config/source_map.csv',base/'contracts',a.run)
    auth=Authority(rows((base/'contracts/active_model_contract.csv').read_bytes()))
    for k in ('A16','A17'):
        try: auth.dispatch(k,{k:lambda:1})
        except RuntimeError: pass
        else: raise RuntimeError('disabled guard failed')
    # Run only the pinned v3 witness after authentication, never older archived code.
    with tempfile.TemporaryDirectory() as td:
        t=Path(td)
        with zipfile.ZipFile(a.design) as z:
            for n in z.namelist():
                if n=='reproduce_sample_financing_witness.py' or n=='checks/NEED_sample_financing_witness.csv' or ('External_Source_Admission' in n and n.endswith('.zip')):
                    d=t/n; d.parent.mkdir(parents=True,exist_ok=True); d.write_bytes(z.read(n))
        wit=subprocess.run([sys.executable,'-B',str(t/'reproduce_sample_financing_witness.py')],capture_output=True,text=True,check=True)
    require('40 group-year-cohort rows, 8 revenue identities' in wit.stdout,'witness marker absent')
    report.update(python=platform.python_version(),platform=platform.platform(),machine=platform.machine(),native_mac_arm64=native,peak_self_rss_bytes=rss_bytes(),peak_child_rss_bytes=rss_bytes(resource.RUSAGE_CHILDREN),witness=wit.stdout.strip(),scientific_modules_executed=0,disabled_guards=2,status='PASS_P1_PREFLIGHT_MAC' if native else 'PASS_P1_PREFLIGHT_NON_MAC',source_map_sha256=file_digest(base/'config/source_map.csv'))
    require(max(report['peak_self_rss_bytes'],report['peak_child_rss_bytes'])<8*1024**3,'memory limit exceeded')
    (a.run/'source_registry.json').write_text(json.dumps(reg,indent=2)+'\n')
    (a.run/'preflight.json').write_text(json.dumps(report,indent=2)+'\n'); print(json.dumps(report,indent=2))
if __name__=='__main__': main()
