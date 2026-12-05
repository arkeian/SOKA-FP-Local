"""Read-only artifact/source/coverage verification for the final local handoff."""
from pathlib import Path, PurePosixPath
from contextlib import ExitStack
import ast, hashlib, json, re, sys, zipfile
ROOT = Path(__file__).resolve().parents[1]
digest = lambda data: hashlib.sha256(data).hexdigest()


def main():
    manifest = json.loads((ROOT / 'evidence/handoff-manifest.json').read_text())
    for rel, expected in manifest['files'].items():
        assert digest((ROOT / rel).read_bytes()) == expected, rel
    with ExitStack() as stack:
        archives = {}
        member_count = 0
        for label in ['archive', 'round4', 'confirmation']:
            meta = manifest[label]
            if 'bundle_sha256' in meta:
                assert digest((ROOT / meta['path']).read_bytes()) == meta['bundle_sha256']
            z = stack.enter_context(zipfile.ZipFile(ROOT / meta['path']))
            assert len(z.namelist()) == len(set(z.namelist())) == len(meta['members'])
            assert set(z.namelist()) == set(meta['members'])
            for rel, expected in meta['members'].items():
                p = PurePosixPath(rel)
                assert not p.is_absolute() and '..' not in p.parts
                assert digest(z.read(rel)) == expected, rel
            archives[label] = z
            member_count += len(meta['members'])
        def read(rel):
            for label in ['confirmation', 'round4']:
                if rel in manifest[label]['members']:
                    return archives[label].read(rel)
            p = ROOT / rel
            if p.is_file():
                return p.read_bytes()
            legacy = rel.removeprefix('.study-archive/')
            return archives['archive'].read(legacy)
        def obj(rel):
            return json.loads(read(rel))
        for rel in ['round4/experiments/source-freeze.json', 'round4/experiments/controller-freeze.json',
                    'round4/confirmation/experiments/source-freeze.json']:
            freeze = obj(rel)
            assert all(digest(read(p)) == expected for p, expected in freeze['files'].items()), rel
        core = obj('round4/results/completion-audit.json')
        confirm = obj('round4/confirmation/results/completion-audit.json')
        assert core['all_passed'] and all(core['checks'].values()) and core['timed_runs'] == 408
        assert confirm['all_passed'] and all(confirm['checks'].values()) and confirm['timed_runs'] == 108
        total = 0
        for prefix, roles in [('round4', ['training','selection','assessment','public','causal','controller']),
                              ('round4/confirmation', ['validation','public'])]:
            for role in roles:
                plan = obj(prefix + '/experiments/' + role + '-plan.json')
                jobs = {(x['method'],x['path'],x['seed']):x for x in plan['jobs']}
                rows = [json.loads(x) for x in read(prefix + '/results/' + role + '.jsonl').decode().splitlines()]
                saved = {(x['method'],x['path'],x['seed']):x for x in rows}
                assert len(rows) == len(saved) == len(jobs) and saved.keys() == jobs.keys()
                for key, row in saved.items():
                    assert row['status'] == 'OK' and row['feasible'] and not row['solver_exception']
                    assert row['fe_used'] <= row['budget'] and row['final_already_paid'] and row['final_first_best_rounded']
                    assert row['invalid_calls'] == row['duplicate_calls'] == 0
                    assert row['solver_sha256'] == digest(read(jobs[key]['solver_path']))
                    assert row['data_sha256'] == digest(read(row['path']))
                total += len(rows)
        assert total == 516
        for rel in ['round4/FINAL_DELIVERY/EVIDENCE_MANIFEST.json',
                    'round4/confirmation/FINAL_DELIVERY/EVIDENCE_MANIFEST.json']:
            evidence = obj(rel)
            assert all(digest(read(p)) == expected for p, expected in evidence['files'].items())
        protected = obj('round4/experiments/prior-handoff-preservation.json')
        for rel, expected in protected.items():
            p = ROOT / rel
            if p.is_file() and digest(p.read_bytes()) == expected:
                continue
            assert digest(read('round4/evidence/prior-handoff/' + rel)) == expected, rel
        prior = obj('round4/confirmation/evidence/prior-core-files.json')
        for rel, expected in prior.items():
            p = ROOT / rel
            if p.is_file() and digest(p.read_bytes()) == expected:
                continue
            assert digest(read('round4/confirmation/evidence/prior-core/' + rel)) == expected, rel
        decision = obj('round4/confirmation/experiments/release-decision.json')
        assert decision['default_sha256'] == manifest['delivery']['default_sha256']
        assert decision['control_sha256'] == manifest['delivery']['control_sha256']
        for local, member, expected in [
            ('solver.py', manifest['delivery']['default_member'], decision['default_sha256']),
            ('fallback_solver.py', manifest['delivery']['control_member'], decision['control_sha256'])]:
            data = (ROOT / local).read_bytes()
            assert len(data) <= 1_000_000 and digest(data) == digest(read(member)) == expected
            imports = set()
            for node in ast.walk(ast.parse(data)):
                if isinstance(node,ast.Import):imports.update(x.name.split('.')[0] for x in node.names)
                elif isinstance(node,ast.ImportFrom):imports.add(node.module.split('.')[0])
            assert 'soka_sdk' in imports and imports <= sys.stdlib_module_names | {'soka_sdk'}
        candidate = obj('round4/results/candidate-cli-verification.json')
        assert candidate['passed'] == candidate['total'] == 2
        assert all(x['returncode'] == 0 and x['environment_valid'] and x['exact_source_unchanged']
                   and x['result']['status'] == 'OK' and x['result']['feasible'] for x in candidate['runs'])
        assert digest(read('round4/solvers/r4_l.py')) == candidate['source_sha256']
    for target in re.findall(r'\[[^\]]+\]\(([^)]+)\)', (ROOT / 'README.md').read_text()):
        if target.startswith(('http://','https://','#')):
            continue
        assert (ROOT / target.partition('#')[0]).exists(), target
    print(json.dumps({'status':'OK','files':len(manifest['files']),'timed_runs':total,
                      'archive_members':member_count,'default':decision['default_method'],
                      'source_bytes':(ROOT/'solver.py').stat().st_size}))


if __name__=='__main__':
    main()
