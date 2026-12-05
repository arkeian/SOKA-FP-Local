"""Seal confirmation separately, retaining the verified core checkpoint."""
from pathlib import Path
import hashlib, json, shutil, time, zipfile
C = Path(__file__).resolve().parents[1]
CORE, ROOT = C.parent, C.parent.parent
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()


def main():
    audit = json.loads((C / 'results/completion-audit.json').read_text())
    decision = json.loads((C / 'experiments/release-decision.json').read_text())
    assert audit['all_passed'] and audit['timed_runs'] == 108
    assert sha(C / 'FINAL_DELIVERY/solver.py') == decision['default_sha256']
    assert sha(C / 'FINAL_DELIVERY/control.py') == decision['control_sha256']
    assert (C / 'README.md').exists() and (C / 'reports/decision-summary.json').exists()
    old = json.loads((ROOT / 'evidence/handoff-manifest.json').read_text())
    prior = C / 'evidence/prior-core'
    prior.mkdir(parents=True, exist_ok=True)
    index_path = C / 'evidence/prior-core-files.json'
    paths = ['README.md', 'solver.py', 'fallback_solver.py', 'candidate_solver.py', '.gitignore', 'tools/verify_handoff.py', 'evidence/handoff-manifest.json']
    if index_path.exists():
        index = json.loads(index_path.read_text())
    else:
        index = {rel: sha(ROOT / rel) for rel in paths}
        assert all(index[rel] == old['files'][rel] for rel in paths if rel != 'evidence/handoff-manifest.json')
        index_path.write_text(json.dumps(index, indent=2) + '\n')
    for rel, expected in index.items():
        target = prior / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        if target.exists():
            assert sha(target) == expected
        else:
            assert sha(ROOT / rel) == expected
            shutil.copy2(ROOT / rel, target)
    fd = C / 'FINAL_DELIVERY'
    shutil.copy2(C / 'README.md', fd / 'README.md')
    shutil.copy2(C / 'results/completion-audit.json', fd / 'completion-audit.json')
    files = sorted(p for p in C.rglob('*') if p.is_file() and 'deliverables' not in p.relative_to(C).parts
                   and '__pycache__' not in p.parts and p.name not in ['EVIDENCE_MANIFEST.json', 'SHA256SUMS.txt', 'CONTEXT.MD']
                   and (p.suffix != '.log' or p.name.startswith('tests-')))
    evidence = {'created_epoch': time.time(), 'files': {str(p.relative_to(ROOT)): sha(p) for p in files}}
    (fd / 'EVIDENCE_MANIFEST.json').write_text(json.dumps(evidence, indent=2) + '\n')
    checksum_files = sorted(p for p in fd.iterdir() if p.is_file() and p.name != 'SHA256SUMS.txt')
    (fd / 'SHA256SUMS.txt').write_text(''.join(sha(p) + '  ' + p.name + '\n' for p in checksum_files))
    files += [fd / 'EVIDENCE_MANIFEST.json', fd / 'SHA256SUMS.txt']
    members = {str(p.relative_to(ROOT)): sha(p) for p in sorted(set(files))}
    out = C / 'deliverables'
    out.mkdir(exist_ok=True)
    bundle = out / 'round4-confirmation.zip'
    with zipfile.ZipFile(bundle, 'w', zipfile.ZIP_DEFLATED, compresslevel=6) as z:
        for rel in members:
            z.write(ROOT / rel, rel)
    with zipfile.ZipFile(bundle) as z:
        assert len(z.namelist()) == len(set(z.namelist())) == len(members)
        assert set(z.namelist()) == set(members)
        assert all(hashlib.sha256(z.read(rel)).hexdigest() == expected for rel, expected in members.items())
    session = json.loads((C / 'experiments/session.json').read_text())
    assert time.time() < session['started_epoch'] + session['ceiling_seconds']
    manifest = {'created_epoch': time.time(), 'path': 'evidence/round4-confirmation.zip', 'bundle_sha256': sha(bundle),
        'member_count': len(members), 'members': members, 'bytes': bundle.stat().st_size,
        'released': decision['released'], 'default_method': decision['default_method'], 'control_method': decision['control_method'],
        'default_sha256': decision['default_sha256'], 'control_sha256': decision['control_sha256'],
        'elapsed_minutes': (time.time() - session['started_epoch']) / 60,
        'reproduction': 'Extract legacy study-records.zip into .study-archive, core round4-study.zip at root, then this supplement at root.'}
    (out / 'MANIFEST.json').write_text(json.dumps(manifest, indent=2) + '\n')
    (out / 'SHA256SUMS.txt').write_text(manifest['bundle_sha256'] + '  round4-confirmation.zip\n')
    shutil.copy2(bundle, ROOT / 'evidence/round4-confirmation.zip')
    shutil.copy2(out / 'MANIFEST.json', ROOT / 'evidence/round4-confirmation-manifest.json')
    shutil.copy2(C / 'reports/decision-summary.json', ROOT / 'evidence/round4-confirmation-summary.json')
    print(json.dumps({'path': manifest['path'], 'members': len(members), 'MB': manifest['bytes'] / 1e6,
                      'SHA256': manifest['bundle_sha256'], 'released': decision['released']}))


if __name__ == '__main__':
    main()
