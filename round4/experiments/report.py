"""Compact Indonesian handoff from complete frozen records, without reselection."""
from pathlib import Path
import collections, csv, hashlib, json, math, statistics, time
import analyze as a
R, ROOT = a.R, a.ROOT
NAMES = {'r4_a': 'A · QSNS asli', 'r4_f': 'F · engine', 'r4_b': 'B · 2-Opt/Or-Opt',
         'r4_c': 'C · ejection chain', 'r4_d': 'D · robust screening', 'r4_e': 'E · chain + robust',
         'r4_g': 'G · critical-task', 'r4_x': 'X · compound exchange', 'r4_l': 'L · Late Acceptance'}


def fmt(x, n=3):
    return '—' if x is None else f'{0.0 if round(x, n) == 0 else x:.{n}f}'.replace('.', ',')


def table(headers, rows):
    return '\n'.join(['| ' + ' | '.join(headers) + ' |', '|' + '|'.join(['---'] * len(headers)) + '|']
                     + ['| ' + ' | '.join(map(str, r)) + ' |' for r in rows])


def effect(x):
    return f"{fmt(x['improvement_pct'])}% [{fmt(x['low_pct'])}; {fmt(x['high_pct'])}]"


def main():
    freeze = json.loads((R / 'experiments/frozen-deployment.json').read_text())
    audit = json.loads((R / 'results/completion-audit.json').read_text())
    assert audit['all_passed'], audit['remaining_required_work']
    candidate_cli = json.loads((R / 'results/candidate-cli-verification.json').read_text())
    assert candidate_cli['passed'] == candidate_cli['total'] == 2
    data = {role: a.read(role) for role in ['training', 'selection', 'assessment', 'public', 'causal', 'controller']}
    summaries = {}
    for role, rows in data.items():
        plan = json.loads((R / 'experiments' / (role + '-plan.json')).read_text())
        assert len(rows) == len(plan['jobs'])
        summaries[role] = a.summarize(role)
    diag = json.loads((R / 'reports/diagnostics.json').read_text())
    micro = json.loads((R / 'reports/engine-microbenchmark.json').read_text())
    w, c = freeze['winner'], freeze['control']
    assessment_methods = {x['method']: x for x in summaries['assessment']['methods']}
    engine = {'micro_speedup_min': min(x['speedup'] for x in micro['cases']),
              'micro_speedup_max': max(x['speedup'] for x in micro['cases']),
              'assessment_child_CPU_reduction_pct': 100 * (1 - assessment_methods['r4_f']['mean_child_CPU_s'] / assessment_methods['r4_a']['mean_child_CPU_s']),
              'assessment_FE_per_child_CPU_ratio': assessment_methods['r4_f']['evaluations_per_child_CPU_second'] / assessment_methods['r4_a']['evaluations_per_child_CPU_second']}
    final, public_cmp = a.compare(data['assessment'], w, c), a.compare(data['public'], w, c)
    selected = [x for x in csv.DictReader((R / 'reports/public-BKS-dashboard.csv').open()) if x['method'] == w]
    assert len(selected) == 6 and all(int(x['seeds']) == 3 for x in selected)
    scores = json.loads((R / 'reports/public-rubric.json').read_text())
    hits = sum(int(x['exact_BKS_hits']) for x in selected)
    rounded = sum(int(x['rounded_feedback_BKS_hits']) for x in selected)
    lines = ['# SOKA Round 4 — hasil dan handoff', '',
        f"**Berkas utama: [solver.py](FINAL_DELIVERY/solver.py), {NAMES[w]}.** Kontrol: [control.py](FINAL_DELIVERY/control.py), {NAMES[c]}.", '',
        f"SHA-256 utama: `{freeze['default_sha256']}`.", '',
        f"Assessment terhadap kontrol: **{effect(final)}**, {final['wins']} menang / {final['ties']} seri / {final['losses']} kalah pada {final['workloads']} basis. Public: {effect(public_cmp)}. Nilai rubrik lokal enam public: **{scores[w]['nilai']}/100**. BKS hit **{hits}/18 exact, {rounded}/18 rounded**.", '',
        'Angka positif berarti pengurangan fitness. Interval 95% adalah bootstrap workload deskriptif. Pilihan berkas berasal dari seleksi baru; assessment/public mempertahankan keputusan tersebut.', '',
        '## Perbandingan utama', '']
    rows = []
    for role in ['training', 'selection', 'assessment']:
        for m, control in [('r4_f', 'r4_a'), ('r4_b', 'r4_f'), ('r4_c', 'r4_f'), ('r4_d', 'r4_f'), ('r4_e', 'r4_f'), ('r4_e', 'r4_c'), ('r4_e', 'r4_d'), ('r4_g', 'r4_f'), ('r4_x', 'r4_f')]:
            methods = {x['method'] for x in data[role]}
            if not {m, control} <= methods:
                continue
            x = a.compare(data[role], m, control)
            rows.append([role, NAMES[m] + ' / ' + NAMES[control], x['workloads'], effect(x), f"{x['wins']}/{x['ties']}/{x['losses']}"])
    lines += [table(['Panel', 'Metode / parent', 'Basis', 'Pengurangan [interval]', 'M/S/K'], rows), '',
              'F memisahkan efek engine. F/C/D/E membentuk ablation 2×2; B, G dan X mengubah proposal secara terpisah. G/X mengikuti gate training yang tersimpan di `experiments/training-advance.json`.', '',
              '## Interaksi chain dan robust', '']
    rows = []
    for role in ['training', 'selection', 'assessment']:
        x = diag['roles'][role]['interaction']
        rows.append([role, x['bases'], fmt(x.get('interaction_pct')) + '%', f"[{fmt(x.get('low_pct'))}; {fmt(x.get('high_pct'))}]"])
    lines += [table(['Panel', 'Basis', 'Interaksi', 'Interval 95%'], rows), '',
              'Interaksi dihitung dari log(E)+log(F)−log(C)−log(D); persentase positif menunjukkan hasil lebih baik dari efek komponen yang dikalikan. Ini estimasi eksploratif, bukan bukti umum hybrid synergy.', '',
              '## Controller tambahan setelah seleksi core', '']
    controller = {parent: a.compare(data['controller'], 'r4_l', parent) for parent in ['r4_a', 'r4_f']}
    lines += [table(['Pembanding Late Acceptance', 'Basis baru', 'Pengurangan [interval]', 'M/S/K'],
        [[NAMES[parent], x['workloads'], effect(x), f"{x['wins']}/{x['ties']}/{x['losses']}"] for parent, x in controller.items()]), '',
        'Karena seluruh kandidat gagal gerbang seleksi, prioritas ketujuh diuji pada 12 workload baru × satu seed, tiga metode (36 run). L memakai history 50 batch dengan penerimaan memburuk/seri pada current; archive tetap strict best paid. F mengontrol engine, A mengontrol QSNS asli. Parameter dan data dibekukan sebelum run L. Ini diagnostik terpisah; pilihan utama tetap hasil seleksi core.', '',
        table(['Penerimaan current L', 'Membaik', 'Memburuk', 'Seri'], [["Semua 12 run", *[diag['roles']['controller']['methods']['r4_l'][k] for k in ['accepted_better', 'accepted_worse', 'accepted_neutral']]]]), '',
        'Source siap diuji: [candidate_solver.py](FINAL_DELIVERY/candidate_solver.py), identik dengan `round4/solvers/r4_l.py`. Rencana dan freeze terpisah: `round4/experiments/controller-*.json`.', '',
        'Rancangan konfirmasi: 12 workload baru × dua seed × A/F/L (72 run), ditambah enam public × tiga seed × A/L (36 run). Source dan history 50 tetap; pengujian ini memeriksa apakah gain pilot bertahan pada data independen.', '',
        '## Public dan BKS', '']
    lines += [table(['Public', 'Seed', 'BKS', 'Median', 'Best', 'Worst', 'Gap median', 'Reduksi perlu', 'Hit exact/rounded'],
        [[x['instance'], x['seeds'], fmt(float(x['BKS']), 6), fmt(float(x['median']), 6), fmt(float(x['best']), 6), fmt(float(x['worst']), 6),
          fmt(float(x['median_gap_pct']), 2) + '%', fmt(float(x['median_required_reduction_pct']), 2) + '%',
          x['exact_BKS_hits'] + '/' + x['rounded_feedback_BKS_hits']] for x in selected]), '',
        'Gap=(median−BKS)/BKS; reduksi perlu=(median−BKS)/median. Fitness exact berasal dari schedule final; rounded hit memakai paid feedback empat angka penting.', '',
        table(['Metode', 'Q', 'S', 'E', 'K', 'Nilai'], [[NAMES[m], *[fmt(scores[m][k], 2) for k in ['Q', 'S', 'E', 'K']], scores[m]['nilai']] for m in [w, c]]), '',
        '## FE, CPU dan kualitas awal', '']
    rows = []
    for role in ['selection', 'assessment', 'public', 'controller']:
        for x in summaries[role]['methods']:
            rows.append([role, NAMES[x['method']], x['runs'], fmt(100 * x['mean_FE_fraction'], 1), fmt(x['mean_child_CPU_s'], 2), fmt(x['mean_wall_s'], 2), x['peak_RSS_kib'], x['failures']])
    lines += [table(['Panel', 'Metode', 'Run', 'FE% mean', 'CPU anak s', 'Wall s', 'Peak RSS KiB', 'Gagal'], rows), '']
    rows = []
    for checkpoint in ['10%', '25%', '50%']:
        aa = [dict(x, fitness=x['checkpoints'][checkpoint]) for x in data['assessment']]
        e = a.compare(aa, w, c)
        by = collections.defaultdict(dict)
        for x in aa:
            if x['method'] in [w, c]:
                by[(x['path'], x['seed'])][x['method']] = x
        reached = sum(all(v[m]['checkpoints_reached'][checkpoint] for m in [w, c]) for v in by.values())
        rows.append([checkpoint, effect(e), f'{reached}/{len(by)}'])
    lines += [table(['Checkpoint FE', 'Pengurangan versus kontrol', 'Kedua metode mencapai checkpoint'], rows), '',
              'Checkpoint yang belum tercapai memakai padding terminasi resmi. CPU tabel adalah proses anak; evaluator parent, komunikasi dan observer harness juga memakai wall time.', '',
              '## Engine dan aktivitas fitur', '']
    lines += [table(['n', 'State per repeat', 'CPU median asli s', 'CPU median fast s', 'Speedup nominal'],
        [[x['n'], x['states'], fmt(x['median_CPU_s']['baseline'], 4), fmt(x['median_CPU_s']['fast'], 4), fmt(x['speedup'], 2) + '×'] for x in micro['cases']]), '',
        'Microbenchmark mengukur state/cache/hash pada urutan antrean yang sama, dengan paritas nominal exact. Dampak terhadap kualitas dan FE throughput dilihat pada baris F/A, bukan disimpulkan dari speedup ini saja.', '']
    rows = []
    for m, md in diag['roles']['assessment']['methods'].items():
        for kind, counts in md['feature_counts'].items():
            if kind == 'base' or not any(counts.values()):
                continue
            rows.append([NAMES[m], kind, counts.get('generated', 0), counts.get('paid', 0), counts.get('improved', 0)])
    lines += [table(['Metode', 'Proposal tambahan', 'Dibuat', 'Dibayar', 'Strict improvements'], rows), '',
              'Aktivitas fitur dan detail tiap panel tersimpan pada `reports/diagnostics.json`. Bentuk kedua subtype exchange serta reversal/block-relocation diperiksa oleh tes terpisah.', '',
              table(['Metode', 'Kandidat dinilai robust', 'Batch beralih ke nominal saat guard'],
                  [[NAMES[m], md['robust_scored'], md['robust_truncated_batches']]
                   for m, md in diag['roles']['assessment']['methods'].items() if md['robust_scored']]), '',
              '## Kasus terburuk tiap tambahan mekanisme', '']
    worst_rows = []
    for role, method in [('assessment', 'r4_b'), ('assessment', 'r4_c'), ('assessment', 'r4_d'), ('assessment', 'r4_e'), ('training', 'r4_g'), ('selection', 'r4_x'), ('controller', 'r4_l')]:
        e = a.compare(data[role], method, 'r4_f')
        x = min(e['per_workload'], key=lambda x: x['improvement_pct'])
        worst_rows.append([role, NAMES[method], x['base_id'], fmt(x['improvement_pct']) + '%', x['paired_runs']])
    lines += [table(['Panel', 'Metode / F', 'Basis', 'Pengurangan', 'Pasangan seed'], worst_rows), '',
              'Metrik makespan/cost/DI/SLA/penalty per schedule tersedia pada `reports/assessment-components.csv`; komponen BKS tidak tersedia. Panel kausal berbagi dua basis dengan actual jobs/VM/deadline/cap/normalizer tetap; public sudah pernah dipakai pada putaran sebelumnya.', '',
              '## Diagnostik perubahan estimasi', '']
    manifest = json.loads((R / 'experiments/data-manifest.json').read_text())
    variants = {x['path']: x['beta'] for x in manifest['roles']['causal']}
    strata = diag['roles']['assessment']['uncertainty_strata']
    lines += [table(['Keluarga error assessment', 'Basis', 'D/F: robust tanpa chain', 'E/C: robust dengan chain'],
        [[family, x['robust_without_chain']['workloads'], effect(x['robust_without_chain']), effect(x['robust_with_chain'])]
         for family, x in strata.items()]), '',
        'Setiap keluarga berisi tiga basis dengan dua seed. Stratifikasi ini deskriptif; faktor VM, distribusi dan constraint juga bervariasi. Slope error tercapai dan rasio estimasi/aktual disimpan dalam diagnostics.', '']
    causal_rows = []
    for beta in sorted(set(variants.values())):
        pair_rows = [x for x in data['causal'] if variants[x['path']] == beta]
        contrast = a.compare(pair_rows, w, c)
        causal_rows.append([fmt(beta, 2), contrast['workloads'], effect(contrast),
                           f"{contrast['wins']}/{contrast['ties']}/{contrast['losses']}"])
    lines += [table(['Eksponen error', 'Basis', 'Pengurangan pasangan final [interval]', 'M/S/K'], causal_rows), '',
              'Diagnostik ini menguji pasangan final, bukan seluruh komponen robust. Dua basis memberi pemeriksaan sensitivitas dengan cakupan terbatas; analisis D/F pada panel utama memakai semua keluarga error.', '',
              '## Rancangan dan reproduksi', '',
              'Training 12 basis × 1 seed menguji delapan metode; seleksi 12 basis × 1 seed memilih berkas; assessment 12 basis × 2 seed menguji core dan priority control terpilih. Public enam instance × 3 seed menguji pasangan final. Enam fixture kausal adalah tiga varian estimates pada dua basis, bukan enam workload independen. Semua limit resmi, optimizer serial, mains/performance dan first-environment-valid retention.', '',
              f"Cakupan selesai: **{audit['primary_timed_runs']} run utama + {audit['controller_timed_runs']} run controller**. Detail attempt, kegagalan, hash, power dan pemeriksaan berada pada `results/completion-audit.json`. Tujuh tes kontrak prarun, dua tes bentuk move dan tiga tes controller lulus; empat CLI utama/kontrol, dua CLI kandidat, serta 15 sampel CloudSim diperiksa.", '',
              'Dari root proyek:', '', '```bash',
              'PYTHONDONTWRITEBYTECODE=1 .venv/bin/python soka-kit/judge.py run round4/FINAL_DELIVERY/solver.py \\',
              '  --sdk soka-kit/soka_sdk.py --instance soka-kit/instances/P-G-T.json --seed 109001 --json',
              '```', '',
              'Untuk membuka studi lengkap dari paket GitHub:', '', '```bash',
              'python3 -m zipfile -e evidence/study-records.zip .study-archive',
              'python3 -m zipfile -e evidence/round4-study.zip .', '```', '',
              'Sumber/config: `round4/experiments/source-freeze.json`. Data/seed: `round4/experiments/data-manifest.json` dan setiap `*-plan.json`. Raw schedule/trace/attempt: `round4/results/*.jsonl`. Penjelasan mekanisme dan sumber: [METHODS.md](METHODS.md). Rerun optimizer pada host lain dapat berbeda karena batas wall time.', '',
              'Deklarasi AI: Codex membantu riset, implementasi, pengujian, eksperimen, analisis dan dokumentasi. Metode terpilih mengikuti kode dan sumber beku di atas.']
    (R / 'README.md').write_text('\n'.join(lines) + '\n')
    concise = {'created_epoch': time.time(), 'winner': w, 'control': c, 'default_sha256': freeze['default_sha256'],
               'assessment': final, 'public': public_cmp, 'scores': scores, 'exact_BKS_hits': hits,
               'rounded_BKS_hits': rounded, 'timed_runs': audit['timed_runs'], 'primary_timed_runs': audit['primary_timed_runs'],
               'controller_timed_runs': audit['controller_timed_runs'], 'controller': controller, 'engine': engine,
               'interaction': {k: v['interaction'] for k, v in diag['roles'].items()}}
    (R / 'reports/decision-summary.json').write_text(json.dumps(concise, indent=2) + '\n')
    for name in ['README.md', 'METHODS.md']:
        content = (R / name).read_text()
        if name == 'README.md':
            content = content.replace('(FINAL_DELIVERY/solver.py)', '(solver.py)').replace('(FINAL_DELIVERY/control.py)', '(control.py)').replace('(FINAL_DELIVERY/candidate_solver.py)', '(candidate_solver.py)')
        (R / 'FINAL_DELIVERY' / name).write_text(content)
    print(json.dumps({'winner': w, 'assessment': effect(final), 'public_score': scores[w]['nilai'], 'BKS_exact': hits, 'BKS_rounded': rounded}))


if __name__ == '__main__':
    main()
