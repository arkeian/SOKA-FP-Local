"""Seal completed evidence and export the already verified exact artifacts."""
from pathlib import Path
import hashlib,json,shutil,time,zipfile
from preserve_round4_extra import extras
ROOT=Path(__file__).resolve().parents[2];R=ROOT/'round5'
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
def save(p,v):p.write_text(json.dumps(v,indent=2)+'\n')

def main():
    audit=json.loads((R/'results/completion-audit.json').read_text());assert audit['all_passed']
    cli=json.loads((R/'results/packaged-verification.json').read_text());assert cli['passed']==cli['total']==4
    cloud=json.loads((R/'results/cloudsim-crosscheck.json').read_text());assert cloud['passed']==cloud['total']
    fd=R/'FINAL_DELIVERY';frozen=json.loads((R/'experiments/frozen-deployment.json').read_text())
    for file,key in [('solver.py','primary_sha256'),('fallback_solver.py','fallback_sha256')]:assert sha(fd/file)==frozen[key]
    previous=json.loads((R/'control/evidence/handoff-manifest.json').read_text())
    preserved=json.loads((R/'control/round4-assets.json').read_text())['files'];assert all(sha(ROOT/p)==v for p,v in preserved.items())
    evidence={str(p.relative_to(ROOT)):sha(p) for p in fd.rglob('*') if p.is_file() and p.name not in ['EVIDENCE_MANIFEST.json','SHA256SUMS.txt']}
    save(fd/'EVIDENCE_MANIFEST.json',dict(epoch=time.time(),files=evidence,default=frozen['default_method'],fallback=frozen['fallback_method']))
    (fd/'SHA256SUMS.txt').write_text(''.join(f'{sha(p)}  {p.name}\n' for p in sorted(fd.iterdir()) if p.is_file() and p.name!='SHA256SUMS.txt'))
    bundle=ROOT/'evidence/round5-study.zip'
    paths=[p for p in R.rglob('*') if p.is_file() and '__pycache__' not in p.parts and 'deliverables' not in p.parts and not p.name.endswith(('.pyc','.pyo','-progress.log'))]
    paths+= [ROOT/p for p in extras()]
    members={str(p.relative_to(ROOT)):sha(p) for p in sorted(paths)}
    with zipfile.ZipFile(bundle,'w',compression=zipfile.ZIP_DEFLATED,compresslevel=6) as z:
        for rel in members:z.write(ROOT/rel,rel)
    meta=dict(created_epoch=time.time(),path=str(bundle.relative_to(ROOT)),bundle_sha256=sha(bundle),member_count=len(members),members=members,bytes=bundle.stat().st_size,
              default_sha256=frozen['primary_sha256'],fallback_sha256=frozen['fallback_sha256'],default_method=frozen['default_method'],fallback_method=frozen['fallback_method'],timed_runs=audit['timed_runs'],all_Round4_assets_retained=True,
              reproduction='python3 -m zipfile -e evidence/round5-study.zip .; PYTHONDONTWRITEBYTECODE=1 .venv/bin/python round5/experiments/audit_v2.py')
    save(ROOT/'evidence/round5-manifest.json',meta)
    shutil.copyfile(fd/'solver.py',ROOT/'solver.py');shutil.copyfile(fd/'fallback_solver.py',ROOT/'fallback_solver.py')
    shutil.copyfile(R/'experiments/handoff_verifier_v2.py',ROOT/'tools/verify_handoff.py')
    # A user's incomplete browser download remains on disk but is omitted from Git.
    ignore=ROOT/'.gitignore'
    if 'Journals/.*.crdownload*' not in ignore.read_text():ignore.write_text(ignore.read_text()+'\nJournals/.*.crdownload*\n')
    roots=[ROOT/p for p in ['.gitignore','README.md','solver.py','fallback_solver.py','requirements.txt']]
    for directory in ['soka-kit','Journals','tools','evidence']:
        roots += [p for p in (ROOT/directory).rglob('*') if p.is_file() and '__pycache__' not in p.parts and '.crdownload' not in p.name and p.name!='handoff-manifest.json']
    files={str(p.relative_to(ROOT)):sha(p) for p in roots}
    out=dict(created_epoch=time.time(),files=files,archive=previous['archive'],round4=previous['round4'],confirmation=previous['confirmation'],round5=meta,
             delivery=dict(default_method=frozen['default_method'],fallback_method=frozen['fallback_method'],primary_member='round5/FINAL_DELIVERY/solver.py',fallback_member='round5/FINAL_DELIVERY/fallback_solver.py',primary_sha256=frozen['primary_sha256'],fallback_sha256=frozen['fallback_sha256']),
             completion=dict(Round4_timed_runs=516,Round5_timed_runs=audit['timed_runs'],all_passed=audit['all_passed']))
    save(ROOT/'evidence/handoff-manifest.json',out)
    print(json.dumps(dict(sealed=True,round5_members=len(members),round5_bytes=bundle.stat().st_size,default=frozen['default_method'],preserved_Round4_files=len(preserved))))
if __name__=='__main__':main()
