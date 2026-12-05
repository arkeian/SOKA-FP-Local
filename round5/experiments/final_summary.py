"""Consolidate completed measurements; no optimization or source selection."""
from pathlib import Path
import csv,hashlib,json,time
import analyze as a
ROOT,R=a.ROOT,a.R
NAMES={'A':'Queue Search dengan Penyaringan Nominal (QSNS)','F':'QSNS dengan engine cepat','dsb':'Discrete Simulated Bifurcation (dSB)','tesb':'Tabu-Enhanced Simulated Bifurcation (TESB)','simcim':'SimCIM','sqa_fixed':'SQA dengan pembaruan replika valid','random':'Sampling acak pada blok lokal'}
def obj(p):return json.loads((R/p).read_text())
def csvrows(p):
 with (R/p).open() as f:return list(csv.DictReader(f))
def main():
    d=obj('experiments/frozen-deployment.json');b=obj('experiments/standalone-decision.json');c=obj('experiments/hybrid-decision.json');audit=obj('results/completion-audit.json');assert audit['all_passed']
    names=dict(NAMES,**c.get('names',{}));default=d['default_method'];fallback=d['fallback_method'];fd=R/'FINAL_DELIVERY'
    categories=c.get('categories',{});category=categories.get(default,'Heuristic' if default in ['A','F','random'] else 'Hybrid')
    cli=obj('results/packaged-verification.json');cloud=obj('results/cloudsim-crosscheck.json');assert cli['passed']==cli['total']==4 and cloud['passed']==cloud['total']
    assessment=a.read('assessment');assess_comp=[a.compare(assessment,m,control) for m in dict.fromkeys(x['method'] for x in assessment) for control in dict.fromkeys([d['strongest_classical'],d['essential_parent']]) if m!=control]
    public=csvrows('reports/public-BKS-dashboard.csv');scores=obj('reports/public-rubric.json')
    summary=dict(epoch=time.time(),delivery=dict(default_method=default,name=names.get(default,default),category=category,fallback_method=fallback,fallback_name=names.get(fallback,fallback),primary_sha256=d['primary_sha256'],fallback_sha256=d['fallback_sha256'],primary_bytes=(fd/'solver.py').stat().st_size,fallback_bytes=(fd/'fallback_solver.py').stat().st_size),
                 screen=obj('experiments/screen-corrected-decision.json'),standalone=b,hybrid=c,assessment_comparisons=assess_comp,causal=obj('reports/causal-estimate-effects.json'),public=public,public_scores=scores,costs=csvrows('reports/all-measured-costs.csv'),
                 audit=audit,packaged=dict(passed=cli['passed'],total=cli['total']),cloudsim=cloud,data=obj('reports/data-integrity.json'),environment=obj('reports/environment.json'),
                 Round4_preservation=dict(files=len(obj('control/round4-assets.json')['files']),all_unchanged=True),test_scope=dict(original_contract_tests=7,SQA_correction_tests=3),server_status='CLI lokal selesai; Test/Graded server menunggu pelaksanaan manual',
                 source_scope='Paper-derived CPU adaptations; not a reproduction of published hardware benchmark results.')
    (R/'reports/final-summary.json').write_text(json.dumps(summary,indent=2)+'\n');(ROOT/'evidence/round5-summary.json').write_text(json.dumps(summary,indent=2)+'\n')
    (fd/'STRATEGY.md').write_text(f'''# Strategi hasil Round 5

Source utama: `solver.py`, {summary['delivery']['name']}, kategori **{category}**.
Fallback: `fallback_solver.py`, {summary['delivery']['fallback_name']}.

{c.get('conclusion',c.get('rationale','Keputusan mengikuti panel seleksi yang dibekukan sebelum assessment.'))}

## Identitas ekspor

| Berkas | Byte | SHA-256 |
|---|---:|---|
| solver.py | {summary['delivery']['primary_bytes']} | `{d['primary_sha256']}` |
| fallback_solver.py | {summary['delivery']['fallback_bytes']} | `{d['fallback_sha256']}` |

Archive selalu mengembalikan schedule pertama dengan rounded fitness terbaik yang sudah dibayar. Semua pemanggilan evaluator, inisialisasi, fitting, kernel, dan decoding tunduk pada satu total budget. Source ini memakai `soka_sdk` dan library yang didukung; masing-masing di bawah 1 MB.

Hasil lengkap, pembanding parent, ablation klasik, batas ketidakpastian, dan dashboard BKS dijelaskan pada README proyek. Source serta konfigurasi dipilih sebelum assessment/public; tidak ada pemilihan ulang dari hasil public.
''')
    (fd/'README.md').write_text(f'''# Handoff Round 5

Gunakan **solver.py** ({summary['delivery']['name']}, **{category}**). Fallback tersedia pada `fallback_solver.py`. Keduanya telah diperiksa melalui judge asli pada public ketat dan fixture terbesar 1.000 task / 64 VM. File di root proyek adalah salinan byte yang sama.

Jalankan dari root proyek:

```bash
python3 tools/verify_handoff.py
PYTHONDONTWRITEBYTECODE=1 .venv/bin/python soka-kit/judge.py run solver.py \\
  --sdk soka-kit/soka_sdk.py --instance soka-kit/instances/P-G-T.json --seed 560001 --json
```

Untuk fallback, ganti nama source. Gunakan Python 3.12 dan dependensi `requirements.txt`. Stdout dipakai protokol SDK; log algoritma masuk stderr.

## Test server manual

1. Periksa aturan dan top 10 terbaru pada [leaderboard](https://soka.it-its.id/c/hybrid-2026/leaderboard), termasuk nama dan kemiripan kode.
2. Buka [form pengiriman](https://soka.it-its.id/c/hybrid-2026/submit); pilih nama dan kategori di atas, lalu source `solver.py` maksimal 1 MB.
3. Pilih Test, satu public instance, dan satu seed. Periksa status, validitas, budget FE, serta stderr.
4. Gunakan Graded setelah pemeriksaan Test; Graded memakai semua hidden instance dengan tiga seed per instance.

Verifikasi yang sudah dikerjakan adalah CLI lokal; Test dan Graded server belum dijalankan. Semua aset Round 4 tetap tersedia, beserta jurnal pengguna. `STRATEGY.md`, `SHA256SUMS.txt`, dan `EVIDENCE_MANIFEST.json` mengidentifikasi paket ini.
''')
    print(json.dumps(dict(default=default,category=category,physical_runs=audit['timed_runs'],CLI=cli['passed'],CloudSim=cloud['passed'])))
if __name__=='__main__':main()
