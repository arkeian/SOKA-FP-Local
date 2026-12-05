"""Verifikasi integritas handoff dan bukti arsip; tidak menjalankan solver."""
from pathlib import Path, PurePosixPath
import ast
import hashlib
import json
import re
import sys
import zipfile

ROOT = Path(__file__).resolve().parents[1]
EXPECTED = {
    'solver.py': '8bc70821c3e4c2cae5c7aaade772e64e855c4c1b3d9148edb5fca46564087133',
    'fallback_solver.py': '9e2b8c9c9c625281b588661336924e9a7aa74248e1e3073667e5487e3e96f854',
}


def digest(data):
    return hashlib.sha256(data).hexdigest()


def main():
    manifest = json.loads((ROOT / 'evidence/handoff-manifest.json').read_text())
    for rel, expected in manifest['files'].items():
        p = ROOT / rel
        assert p.is_file() and digest(p.read_bytes()) == expected, rel
    for rel, expected in EXPECTED.items():
        data = (ROOT / rel).read_bytes()
        assert len(data) <= 1_000_000 and digest(data) == expected, rel
        tree = ast.parse(data)
        imports = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                imports.update(x.name.split('.')[0] for x in node.names)
            if isinstance(node, ast.ImportFrom):
                imports.add(node.module.split('.')[0])
        assert 'soka_sdk' in imports and imports <= sys.stdlib_module_names | {'soka_sdk'}, rel
    archive = manifest['archive']
    with zipfile.ZipFile(ROOT / archive['path']) as z:
        names = z.namelist()
        assert len(names) == len(set(names)) == archive['member_count']
        assert set(names) == set(archive['members'])
        for name, expected in archive['members'].items():
            path = PurePosixPath(name)
            assert not path.is_absolute() and '..' not in path.parts, name
            assert digest(z.read(name)) == expected, name
        for rel, expected in EXPECTED.items():
            assert digest(z.read('round3/FINAL_DELIVERY/' + rel)) == expected
        for round_name, audit_name in [('round2', 'completion-audit.json')]:
            audit = json.loads(z.read(round_name + '/results/' + audit_name))
            assert audit['all_passed'] and all(audit['checks'].values()), round_name
        stop = json.loads(z.read('round3/results/handoff-stop.json'))
        assert stop['completed_main_runs'] == 277
        cli = json.loads(z.read('round3/results/packaged-verification.json'))
        assert cli['passed'] == cli['total'] == 4
        assert '\nOK\n' in z.read('round3/results/tests-final.log').decode()
        for preservation in ['experiments/original_hashes.json', 'round2/experiments/round1-preservation.json', 'round3/experiments/round2-preservation.json']:
            protected = json.loads(z.read(preservation))
            protected = protected.get('files', protected)
            assert all(digest(z.read(rel)) == expected for rel, expected in protected.items()), preservation
        analysis = json.loads((ROOT / 'evidence/results.json').read_text())
        assert all(digest(z.read(rel)) == expected for rel, expected in analysis['inputs'].items())
        unique = {}
        for role in ['training-initial', 'training-remaining', 'training-branch', 'selection', 'assessment', 'public', 'causal']:
            rel = f'round3/results/{role}.jsonl'
            rr = [json.loads(line) for line in z.read(rel).decode().splitlines()] if rel in names else []
            for r in rr:
                key = (r['method'], r['path'], r['seed'])
                assert key not in unique
                unique[key] = r
                assert r['status'] == 'OK' and r['feasible'] and not r['solver_exception']
                assert r['fe_used'] <= r['budget']
                assert r['final_already_paid'] and r['final_first_best_rounded']
                assert r['invalid_calls'] == r['duplicate_calls'] == 0
                assert r['solver_sha256'] == digest(z.read(next(j['solver_path'] for j in json.loads(z.read(f'round3/experiments/{role}-plan.json'))['jobs'] if (j['method'], j['path'], j['seed']) == key)))
                assert r['data_sha256'] == digest(z.read(r['path']))
        assert len(unique) == 277
    text = (ROOT / 'README.md').read_text()
    anchors = set(re.findall(r'<a id="([^"]+)"', text))
    for target in re.findall(r'\[[^\]]+\]\(([^)]+)\)', text):
        if target.startswith(('http://', 'https://')):
            continue
        rel, _, fragment = target.partition('#')
        if rel:
            assert (ROOT / rel).exists(), target
        elif fragment:
            assert fragment in anchors, target
    assert 'sedang dituntaskan' not in text and 'akan dicantumkan di sini' not in text
    print(json.dumps({'status': 'OK', 'files_verified': len(manifest['files']),
                      'archive_members_verified': archive['member_count'], 'R3_unique_runs': len(unique),
                      'main_bytes': (ROOT / 'solver.py').stat().st_size,
                      'fallback_bytes': (ROOT / 'fallback_solver.py').stat().st_size,
                      'server_acceptance_verified': False}, ensure_ascii=False))


if __name__ == '__main__':
    main()
