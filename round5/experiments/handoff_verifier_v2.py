"""Read-only integrity and measured-coverage checks for the consolidated handoff."""
from pathlib import Path,PurePosixPath
from contextlib import ExitStack
import ast,hashlib,json,re,sys,zipfile
ROOT=Path(__file__).resolve().parents[1]  # Installed as root/tools/verify_handoff.py.
sha=lambda data:hashlib.sha256(data).hexdigest()


def main():
    manifest=json.loads((ROOT/'evidence/handoff-manifest.json').read_text())
    for p,expected in manifest['files'].items():assert sha((ROOT/p).read_bytes())==expected,p
    with ExitStack() as stack:
        archives={};members=0
        for label in ['archive','round4','confirmation','round5']:
            meta=manifest[label]
            if 'bundle_sha256' in meta:assert sha((ROOT/meta['path']).read_bytes())==meta['bundle_sha256']
            z=stack.enter_context(zipfile.ZipFile(ROOT/meta['path']));names=z.namelist()
            assert len(names)==len(set(names))==len(meta['members']) and set(names)==set(meta['members'])
            for p,expected in meta['members'].items():
                path=PurePosixPath(p);assert not path.is_absolute() and '..' not in path.parts
                assert sha(z.read(p))==expected,p
            archives[label]=z;members+=len(names)
        def read(p):
            for label in ['round5','confirmation','round4']:
                if p in manifest[label]['members']:return archives[label].read(p)
            local=ROOT/p
            if local.is_file():return local.read_bytes()
            return archives['archive'].read(p.removeprefix('.study-archive/'))
        def obj(p):return json.loads(read(p))
        freezes=['round4/experiments/source-freeze.json','round4/experiments/controller-freeze.json','round4/confirmation/experiments/source-freeze.json']
        freezes += [p for p in manifest['round5']['members'] if p.startswith('round5/freezes/') and p.endswith('.json')]
        for p in freezes:assert all(sha(read(rel))==expected for rel,expected in obj(p)['files'].items()),p
        original_count=0
        for prefix,roles in [('round4',['training','selection','assessment','public','causal','controller']),('round4/confirmation',['validation','public']),('round5',['screen','probes','screen-sqa-fixed','probes-sqa-fixed','selection','hybrid','assessment','causal','public'])]:
            subtotal=0
            for role in roles:
                planfile=prefix+'/experiments/'+('selection-corrected-plan.json' if prefix=='round5' and role=='selection' else role+'-plan.json')
                if prefix=='round5' and planfile not in manifest['round5']['members']:continue
                plan=obj(planfile);jobs={(x['method'],x['path'],x['seed']):x for x in plan['jobs']}
                rows=[json.loads(x) for x in read(prefix+'/results/'+role+'.jsonl').decode().splitlines()]
                saved={(x['method'],x['path'],x['seed']):x for x in rows}
                assert len(rows)==len(saved)==len(jobs) and saved.keys()==jobs.keys()
                for key,row in saved.items():
                    assert row['status']=='OK' and row['feasible'] and not row['solver_exception']
                    assert row['fe_used']<=row['budget'] and row['final_already_paid'] and row['final_first_best_rounded']
                    assert row['duplicate_calls']==row['invalid_calls']==0
                    assert row['solver_sha256']==sha(read(jobs[key]['solver_path'])) and row['data_sha256']==sha(read(row['path']))
                subtotal+=len(rows)
            audit=obj(prefix+'/results/completion-audit.json')
            assert audit['all_passed'] and all(audit['checks'].values()) and audit['timed_runs']==subtotal
            if prefix=='round5':r5count=subtotal
            else:original_count+=subtotal
        assert original_count==516
        for p in ['round4/FINAL_DELIVERY/EVIDENCE_MANIFEST.json','round4/confirmation/FINAL_DELIVERY/EVIDENCE_MANIFEST.json','round5/FINAL_DELIVERY/EVIDENCE_MANIFEST.json']:
            assert all(sha(read(rel))==expected for rel,expected in obj(p)['files'].items())
        for index,prefix in [('round4/experiments/prior-handoff-preservation.json','round4/evidence/prior-handoff/'),
                             ('round4/confirmation/evidence/prior-core-files.json','round4/confirmation/evidence/prior-core/')]:
            for rel,expected in obj(index).items():
                local=ROOT/rel
                if local.is_file() and sha(local.read_bytes())==expected:continue
                assert sha(read(prefix+rel))==expected,rel
        # Every previous committed handoff byte remains unchanged or in its snapshot.
        previous=obj('round5/control/evidence/handoff-manifest.json')
        for rel,expected in previous['files'].items():
            local=ROOT/rel
            if local.is_file() and sha(local.read_bytes())==expected:continue
            assert sha(read('round5/control/'+rel))==expected,rel
        for rel,expected in obj('round5/control/preserved-files.json').items():
            if '.crdownload' in rel:continue  # User's incomplete download is not a research input.
            local=ROOT/rel
            if local.is_file() and sha(local.read_bytes())==expected:continue
            assert sha(read('round5/control/'+rel))==expected,rel
        for rel,expected in obj('round5/control/round4-assets.json')['files'].items():
            assert sha(read(rel))==expected,rel
        delivery=manifest['delivery'];frozen=obj('round5/experiments/frozen-deployment.json')
        for local,member,field in [('solver.py','primary_member','primary_sha256'),('fallback_solver.py','fallback_member','fallback_sha256')]:
            data=(ROOT/local).read_bytes();assert sha(data)==sha(read(delivery[member]))==frozen[field]==delivery[field]
            imports=set()
            for node in ast.walk(ast.parse(data)):
                if isinstance(node,ast.Import):imports.update(x.name.split('.')[0] for x in node.names)
                elif isinstance(node,ast.ImportFrom):imports.add(node.module.split('.')[0])
            assert len(data)<=1_000_000 and 'soka_sdk' in imports and imports<=sys.stdlib_module_names|{'soka_sdk','numpy','scipy'}
        cli=obj('round5/results/packaged-verification.json');assert cli['passed']==cli['total']==4
        assert all(x['returncode']==0 and x['environment_valid'] and x['exact_source_unchanged'] and x['result']['status']=='OK' and x['result']['feasible'] for x in cli['runs'])
        cloud=obj('round5/results/cloudsim-crosscheck.json');assert cloud['passed']==cloud['total'] and all(x['passed'] for x in cloud['cases'])
    for target in re.findall(r'\[[^\]]+\]\(([^)]+)\)',(ROOT/'README.md').read_text()):
        if not target.startswith(('https://','http://','#')):assert (ROOT/target.partition('#')[0]).exists(),target
    print(json.dumps({'status':'OK','files':len(manifest['files']),'archive_members':members,'Round4_timed_runs':original_count,'Round5_timed_runs':r5count,'default':delivery['default_method'],'source_bytes':(ROOT/'solver.py').stat().st_size}))


if __name__=='__main__':main()
