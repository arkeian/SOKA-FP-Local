"""Seal the complete Round4 handoff without altering frozen solver sources."""
from pathlib import Path
import hashlib, json, shutil, time, zipfile
ROOT = Path(__file__).resolve().parents[2]
R = ROOT / 'round4'


def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def main():
    audit = json.loads((R / 'results/completion-audit.json').read_text())
    assert audit['all_passed'] and not audit['remaining_required_work']
    freeze = json.loads((R / 'experiments/frozen-deployment.json').read_text())
    assert sha(R / 'FINAL_DELIVERY/solver.py') == freeze['default_sha256']
    assert sha(R / 'FINAL_DELIVERY/control.py') == freeze['control_sha256']
    candidate = json.loads((R / 'results/candidate-cli-verification.json').read_text())
    assert candidate['passed'] == candidate['total'] == 2
    assert sha(R / 'FINAL_DELIVERY/candidate_solver.py') == sha(R / 'solvers/r4_l.py') == candidate['source_sha256']
    assert all((R / name).exists() for name in ['README.md', 'reports/decision-summary.json', 'reports/diagnostics.json', 'reports/engine-microbenchmark.json'])
    # Preserve the previous handoff bytes before any later root promotion.
    protected = json.loads((R / 'experiments/prior-handoff-preservation.json').read_text())
    for rel in ['README.md', 'solver.py', 'fallback_solver.py', '.gitignore', 'tools/verify_handoff.py', 'evidence/handoff-manifest.json']:
        target = R / 'evidence/prior-handoff' / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        if target.exists():
            assert sha(target) == protected[rel], 'Prior snapshot no longer matches the original handoff'
        else:
            assert sha(ROOT / rel) == protected[rel]
            shutil.copy2(ROOT / rel, target)
    fd = R / 'FINAL_DELIVERY'
    shutil.copy2(R / 'results/completion-audit.json', fd / 'completion-audit.json')
    files = sorted(p for p in R.rglob('*') if p.is_file() and 'deliverables' not in p.relative_to(R).parts and 'confirmation' not in p.relative_to(R).parts
                   and '__pycache__' not in p.parts and p.name not in ['EVIDENCE_MANIFEST.json', 'SHA256SUMS.txt', 'CONTEXT.MD']
                   and (p.suffix != '.log' or p.name.startswith('tests-')))
    evidence = {'created_epoch': time.time(), 'files': {str(p.relative_to(ROOT)): sha(p) for p in files}}
    (fd / 'EVIDENCE_MANIFEST.json').write_text(json.dumps(evidence, indent=2) + '\n')
    checksum_files = sorted(p for p in fd.iterdir() if p.is_file() and p.name != 'SHA256SUMS.txt')
    (fd / 'SHA256SUMS.txt').write_text(''.join(sha(p) + '  ' + p.name + '\n' for p in checksum_files))
    files.extend([fd / 'EVIDENCE_MANIFEST.json', fd / 'SHA256SUMS.txt'])
    members = {str(p.relative_to(ROOT)): sha(p) for p in sorted(set(files))}
    out = R / 'deliverables'
    out.mkdir(exist_ok=True)
    bundle = out / 'round4-study.zip'
    with zipfile.ZipFile(bundle, 'w', zipfile.ZIP_DEFLATED, compresslevel=6) as z:
        for rel in members:
            z.write(ROOT / rel, rel)
    with zipfile.ZipFile(bundle) as z:
        assert set(z.namelist()) == set(members) and len(z.namelist()) == len(members)
        assert all(hashlib.sha256(z.read(rel)).hexdigest() == value for rel, value in members.items())
    manifest = {'created_epoch': time.time(), 'path': 'evidence/round4-study.zip', 'bundle_sha256': sha(bundle),
                'member_count': len(members), 'members': members, 'bytes': bundle.stat().st_size,
                'default_sha256': freeze['default_sha256'], 'control_sha256': freeze['control_sha256'],
                'winner': freeze['winner'], 'control': freeze['control'],
                'reproduction': 'Extract evidence/study-records.zip into .study-archive/; extract evidence/round4-study.zip at project root. The latter creates round4/; the former supplies historical generator and CloudSim dependencies.'}
    session = json.loads((R / 'experiments/session.json').read_text())
    assert time.time() < session['started_epoch'] + session['ceiling_seconds'], 'Packaging exceeded operational ceiling'
    manifest['elapsed_minutes'] = (time.time() - session['started_epoch']) / 60
    (out / 'MANIFEST.json').write_text(json.dumps(manifest, indent=2) + '\n')
    (out / 'SHA256SUMS.txt').write_text(manifest['bundle_sha256'] + '  round4-study.zip\n')
    shutil.copy2(bundle, ROOT / 'evidence/round4-study.zip')
    shutil.copy2(out / 'MANIFEST.json', ROOT / 'evidence/round4-manifest.json')
    shutil.copy2(R / 'reports/decision-summary.json', ROOT / 'evidence/round4-summary.json')
    print(json.dumps({'bundle': str(bundle.relative_to(ROOT)), 'sha256': manifest['bundle_sha256'], 'members': len(members), 'MB': bundle.stat().st_size / 1e6}))


if __name__ == '__main__':
    main()
