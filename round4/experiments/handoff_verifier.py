"""Template for tools/verify_handoff.py after Round4 root promotion."""
from pathlib import Path, PurePosixPath
import ast, hashlib, json, re, sys, zipfile
ROOT = Path(__file__).resolve().parents[1]


def digest(data):
    return hashlib.sha256(data).hexdigest()


def verify_archive(path, members):
    with zipfile.ZipFile(path) as z:
        assert len(z.namelist()) == len(set(z.namelist())) == len(members)
        assert set(z.namelist()) == set(members)
        for name, expected in members.items():
            p = PurePosixPath(name)
            assert not p.is_absolute() and '..' not in p.parts
            assert digest(z.read(name)) == expected, name


def main():
    manifest = json.loads((ROOT / 'evidence/handoff-manifest.json').read_text())
    for rel, expected in manifest['files'].items():
        assert digest((ROOT / rel).read_bytes()) == expected, rel
    legacy = manifest['archive']
    verify_archive(ROOT / legacy['path'], legacy['members'])
    current = manifest['round4']
    verify_archive(ROOT / current['path'], current['members'])
    with zipfile.ZipFile(ROOT / current['path']) as z:
        def evidence_bytes(rel):
            return z.read(rel) if rel in current['members'] else (ROOT / rel).read_bytes()

        deployment = json.loads(z.read('round4/experiments/frozen-deployment.json'))
        candidate = json.loads(z.read('round4/results/candidate-cli-verification.json'))
        assert candidate['passed'] == candidate['total'] == 2
        assert all(x['returncode'] == 0 and x['environment_valid'] and x['exact_source_unchanged']
                   and x['result']['status'] == 'OK' and x['result']['feasible'] for x in candidate['runs'])
        for local, member, expected in [
            ('solver.py', 'round4/FINAL_DELIVERY/solver.py', deployment['default_sha256']),
            ('fallback_solver.py', 'round4/FINAL_DELIVERY/control.py', deployment['control_sha256']),
            ('candidate_solver.py', 'round4/FINAL_DELIVERY/candidate_solver.py', candidate['source_sha256'])]:
            data = (ROOT / local).read_bytes()
            assert len(data) <= 1_000_000 and digest(data) == digest(z.read(member)) == expected
            imports = set()
            for node in ast.walk(ast.parse(data)):
                if isinstance(node, ast.Import):
                    imports.update(x.name.split('.')[0] for x in node.names)
                elif isinstance(node, ast.ImportFrom):
                    imports.add(node.module.split('.')[0])
            assert 'soka_sdk' in imports and imports <= sys.stdlib_module_names | {'soka_sdk'}
        freeze = json.loads(z.read('round4/experiments/source-freeze.json'))
        assert all(digest(z.read(rel)) == value for rel, value in freeze['files'].items())
        controller_freeze = json.loads(z.read('round4/experiments/controller-freeze.json'))
        assert all(digest(z.read(rel)) == value for rel, value in controller_freeze['files'].items())
        audit = json.loads(z.read('round4/results/completion-audit.json'))
        assert audit['all_passed'] and all(audit['checks'].values())
        count = 0
        for role in ['training', 'selection', 'assessment', 'public', 'causal', 'controller']:
            plan = json.loads(z.read(f'round4/experiments/{role}-plan.json'))
            jobs = {(x['method'], x['path'], x['seed']): x for x in plan['jobs']}
            rows = [json.loads(x) for x in z.read(f'round4/results/{role}.jsonl').decode().splitlines()]
            saved = {(x['method'], x['path'], x['seed']): x for x in rows}
            assert len(rows) == len(saved) == len(jobs) and saved.keys() == jobs.keys()
            for key, row in saved.items():
                assert row['status'] == 'OK' and row['feasible'] and not row['solver_exception']
                assert row['fe_used'] <= row['budget'] and row['final_already_paid'] and row['final_first_best_rounded']
                assert row['invalid_calls'] == row['duplicate_calls'] == 0
                assert row['solver_sha256'] == digest(z.read(jobs[key]['solver_path']))
                assert row['data_sha256'] == digest(evidence_bytes(row['path']))
            count += len(rows)
        assert count == audit['timed_runs']
        evidence = json.loads(z.read('round4/FINAL_DELIVERY/EVIDENCE_MANIFEST.json'))
        assert all(digest(z.read(rel)) == expected for rel, expected in evidence['files'].items())
        protected = json.loads(z.read('round4/experiments/prior-handoff-preservation.json'))
        for rel, expected in protected.items():
            p = ROOT / rel
            if p.is_file() and digest(p.read_bytes()) == expected:
                continue
            assert digest(z.read('round4/evidence/prior-handoff/' + rel)) == expected, rel
    text = (ROOT / 'README.md').read_text()
    for target in re.findall(r'\[[^\]]+\]\(([^)]+)\)', text):
        if target.startswith(('http://', 'https://', '#')):
            continue
        assert (ROOT / target.partition('#')[0]).exists(), target
    print(json.dumps({'status': 'OK', 'files': len(manifest['files']), 'R4_runs': count,
                      'archive_members': len(current['members']) + len(legacy['members']),
                      'winner': deployment['winner'], 'source_bytes': (ROOT / 'solver.py').stat().st_size}))


if __name__ == '__main__':
    main()
