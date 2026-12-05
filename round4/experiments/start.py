"""Freeze and execute training only; later stages use study.py."""
import json
import run, study, analyze

if __name__ == '__main__':
    study.freeze()
    manifest = json.loads((run.R / 'experiments/data-manifest.json').read_text())
    run.make_plan('training', study.ALL, [x['path'] for x in manifest['roles']['training']], [104001])
    run.execute('training')
    analyze.summarize('training')
    print('TRAINING_COMPLETE', flush=True)
