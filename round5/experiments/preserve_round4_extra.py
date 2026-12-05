"""List all original Round4 working bytes not covered by its sealed bundles."""
from pathlib import Path
import json
R=Path(__file__).resolve().parents[1];ROOT=R.parent

def extras():
    original=json.loads((R/'control/evidence/handoff-manifest.json').read_text())
    covered={p:h for k in ['round4','confirmation'] for p,h in original[k]['members'].items()}
    pinned=json.loads((R/'control/round4-assets.json').read_text())['files']
    return {p:h for p,h in pinned.items() if p.startswith('round4/') and covered.get(p)!=h}
if __name__=='__main__':print(json.dumps(extras(),indent=2))
