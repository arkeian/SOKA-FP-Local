"""Build one-file candidates; refuse replacing frozen source files."""
from pathlib import Path
import hashlib, json, time
ROOT = Path(__file__).resolve().parents[2]
R = ROOT / 'round4'


def main():
    assert not (R / 'experiments/source-freeze.json').exists()
    original = (R / 'solvers/r4_a.py').read_text()
    prefix = original[:original.index('def solve(p,evaluate,rng):')]
    function = prefix[prefix.index('def perturb(s,rng):'):]
    function = function.replace('def perturb(s,rng):', 'def fast_perturb(s,rng):').replace('j=next(j for j,q in enumerate(s.q) if i in q)', 'j=s.owners()[i]')
    additions = (R / 'src/additions.py').read_text()
    modes = {'r4_f': 'engine', 'r4_b': 'queue', 'r4_c': 'chain', 'r4_d': 'robust',
             'r4_e': 'chain_robust', 'r4_g': 'critical', 'r4_x': 'exchange'}
    for name, mode in modes.items():
        (R / 'solvers' / (name + '.py')).write_text(prefix + '\n' + function + '\n' + additions.replace("MODE = 'engine'", 'MODE = ' + repr(mode)))
    result = {'created_epoch': time.time(), 'modes': modes,
              'sources': {str(p.relative_to(ROOT)): hashlib.sha256(p.read_bytes()).hexdigest()
                          for p in sorted((R / 'solvers').glob('*.py'))}}
    (R / 'experiments/build-manifest.json').write_text(json.dumps(result, indent=2) + '\n')
    print('Built', len(result['sources']), 'one-file solvers')


if __name__ == '__main__':
    main()
