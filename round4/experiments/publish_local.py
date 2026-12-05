"""Promote the verified local Round4 handoff; does not commit or upload."""
from pathlib import Path
import csv, hashlib, json, shutil, time
ROOT = Path(__file__).resolve().parents[2]
R = ROOT / 'round4'
NAMES = {'r4_a': 'Queue Search dengan Penyaringan Nominal', 'r4_f': 'QSNS dengan engine cepat', 'r4_b': 'QSNS + 2-Opt/Or-Opt',
         'r4_c': 'QSNS + Ejection Chain', 'r4_d': 'QSNS + Robust Screening',
         'r4_e': 'QSNS + Ejection Chain + Robust Screening', 'r4_g': 'QSNS + Critical Task',
         'r4_x': 'QSNS + Compound Exchange'}
MECHANISM = {
    'r4_a': 'Proposal memakai relokasi, pertukaran, dan perubahan urutan antrean QSNS asli.',
    'r4_f': 'Engine menyimpan owner task dan digest antrean serta mempercepat dispatch satu/dua core.',
    'r4_b': 'Empat dari 16 proposal memakai pembalikan segmen atau relokasi blok dua/tiga task dalam antrean VM.',
    'r4_c': 'Setelah 24 batch stagnan, empat slot proposal memakai rantai dua/tiga relokasi yang saling menggusur task.',
    'r4_d': 'Penyaringan memakai tiga skenario durasi; skor menggabungkan rata-rata dan risiko terburuk relatif terhadap incumbent.',
    'r4_e': 'Rantai dua/tiga relokasi sesudah 24 batch stagnan dipadukan dengan penyaringan tiga skenario durasi.',
    'r4_g': 'Empat slot proposal menargetkan task dengan tardiness nominal atau kontribusi pada VM kritis terbesar.',
    'r4_x': 'Empat slot proposal memakai pertukaran dua task lawan satu atau rotasi task pada tiga VM.'}


def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def fmt(x, n=3):
    return f'{0.0 if round(x, n) == 0 else x:.{n}f}'.replace('.', ',')


def table(headers, rows):
    return '\n'.join(['| ' + ' | '.join(headers) + ' |', '|' + '|'.join(['---'] * len(headers)) + '|']
                     + ['| ' + ' | '.join(map(str, x)) + ' |' for x in rows])


def main():
    summary = json.loads((R / 'reports/decision-summary.json').read_text())
    deployment = json.loads((R / 'experiments/frozen-deployment.json').read_text())
    audit = json.loads((R / 'results/completion-audit.json').read_text())
    assert audit['all_passed']
    bundle = json.loads((ROOT / 'evidence/round4-manifest.json').read_text())
    assert sha(ROOT / bundle['path']) == bundle['bundle_sha256']
    prior = R / 'evidence/prior-handoff'
    old_manifest = json.loads((prior / 'evidence/handoff-manifest.json').read_text())
    assert sha(R / 'FINAL_DELIVERY/solver.py') == deployment['default_sha256']
    assert sha(R / 'FINAL_DELIVERY/control.py') == deployment['control_sha256']
    w, c = deployment['winner'], deployment['control']
    category = 'Hybrid' if w in ['r4_d', 'r4_e'] else 'Heuristic'
    final = summary['assessment']
    public = [x for x in csv.DictReader((R / 'reports/public-BKS-dashboard.csv').open()) if x['method'] == w]
    assert len(public) == 6
    selected_by_rule = 'Metode baru melewati gerbang seleksi terhadap QSNS asli.' if w != 'r4_a' else 'QSNS asli dipertahankan karena kandidat pada seleksi core belum memenuhi gerbang penggantian.'
    lines = ['# SOKA — Handoff Round 4', '',
        f"**Pilihan: {NAMES[w]}.** {selected_by_rule}", '',
        table(['Keperluan', 'Berkas / isian'], [
            ['Source utama', f"**[solver.py](solver.py)** · {(R / 'FINAL_DELIVERY/solver.py').stat().st_size:,} byte"],
            ['Nama algoritma', NAMES[w]], ['Kategori', category],
            ['Kontrol pembanding', f"[fallback_solver.py](fallback_solver.py) · {NAMES[c]}"],
            ['Kandidat lanjutan', '[candidate_solver.py](candidate_solver.py) · QSNS + Late Acceptance · Hybrid'],
            ['SDK dan lingkungan', '[soka-kit](soka-kit/), Python 3.12+, [requirements.txt](requirements.txt)'],
            ['Bukti Round 4', '[Ringkasan](evidence/round4-summary.json), [arsip studi](evidence/round4-study.zip)'],
            ['Referensi PDF', '[Journals](Journals/)']]), '',
        'Pencarian dimulai dari EDD-MCT dan konstruktor berbatas waktu. Setiap pool berisi hingga 16 kandidat; tiga kandidat dengan skor terbaik dan satu kandidat acak dikirim ke evaluator. Schedule terbaik diperbarui hanya saat fitness aktual rounded membaik. ' + MECHANISM[w], '',
        f"SHA-256 utama: `{deployment['default_sha256']}`.", '',
        '## Hasil utama', '',
        f"Assessment pada {final['workloads']} workload, dua seed: pengurangan fitness **{fmt(final['improvement_pct'])}% [{fmt(final['low_pct'])}; {fmt(final['high_pct'])}]** terhadap {NAMES[c]}; {final['wins']} menang / {final['ties']} seri / {final['losses']} kalah. Interval adalah bootstrap workload deskriptif.", '',
        f"Engine F mempercepat microbenchmark state/cache/hash **{fmt(summary['engine']['micro_speedup_min'], 2)}–{fmt(summary['engine']['micro_speedup_max'], 2)}×**. Pada assessment, CPU anak rata-rata turun {fmt(summary['engine']['assessment_child_CPU_reduction_pct'], 2)}%; throughput FE per CPU anak naik {fmt(100 * (summary['engine']['assessment_FE_per_child_CPU_ratio'] - 1), 2)}%.", '',
        f"Rubrik lokal enam public: **{summary['scores'][w]['nilai']}/100**. BKS hit **{summary['exact_BKS_hits']}/18 exact**, **{summary['rounded_BKS_hits']}/18 rounded**. Total {summary['primary_timed_runs']} run utama dan {summary['controller_timed_runs']} run controller tersimpan dan diaudit.", '',
        f"Uji tambahan Late Acceptance pada {summary['controller']['r4_a']['workloads']} workload baru, satu seed per workload: pengurangan fitness {fmt(summary['controller']['r4_a']['improvement_pct'])}% [{fmt(summary['controller']['r4_a']['low_pct'])}; {fmt(summary['controller']['r4_a']['high_pct'])}] terhadap QSNS asli; {summary['controller']['r4_a']['wins']} menang / {summary['controller']['r4_a']['losses']} kalah. Pilihan utama mengikuti seleksi core yang dibekukan lebih dahulu.", '',
        table(['Public', 'BKS', 'Median', 'Best', 'Gap median'], [[x['instance'], fmt(float(x['BKS']), 6), fmt(float(x['median']), 6), fmt(float(x['best']), 6), fmt(float(x['median_gap_pct']), 2) + '%'] for x in public]), '',
        '## Menjalankan', '', '```bash', 'python3.12 -m venv .venv',
        '.venv/bin/python -m pip install -r requirements.txt', 'python3 tools/verify_handoff.py', '',
        'PYTHONDONTWRITEBYTECODE=1 .venv/bin/python soka-kit/judge.py run solver.py \\',
        '  --sdk soka-kit/soka_sdk.py --instance soka-kit/instances/P-G-T.json --seed 109001 --json', '```', '',
        'Pengiriman memakai satu source `.py` maksimal 1 MB dengan `soka_sdk`. Test memakai satu public dan satu seed; Graded memakai seluruh hidden dengan tiga seed per instance. Nama/kode mengikuti aturan top 10 penyelenggara.', '',
        '<details>', '<summary><strong>Metode, ablation, sumber daya, dan reproduksi Round 4</strong></summary>', '']
    detailed = (R / 'README.md').read_text().replace('(FINAL_DELIVERY/solver.py)', '(solver.py)').replace('(FINAL_DELIVERY/control.py)', '(fallback_solver.py)').replace('(FINAL_DELIVERY/candidate_solver.py)', '(candidate_solver.py)').replace('(METHODS.md)', '(evidence/round4-study.zip)')
    lines += [detailed, '', '</details>', '', '<details>', '<summary><strong>Riwayat dan laporan Round 1–3</strong></summary>', '',
              'Berkas, hash dan perintah pada bagian riwayat mengacu pada [arsip Round 1–3](evidence/study-records.zip).', '']
    historical = (prior / 'README.md').read_text().replace('(solver.py)', '(evidence/study-records.zip)').replace('(fallback_solver.py)', '(evidence/study-records.zip)')
    historical = historical.replace(' Hash ekspor berbeda dari sumber lama, bukan bukti algoritma berbeda', '')
    historical = historical.replace(' Original-domain exact reproduction dan deployment industri bukan hasil studi ini.', '')
    historical = historical.replace(' BKS adalah referensi best-known, bukan sertifikat optimum.', '')
    lines += [historical, '', '</details>', '']
    shutil.copy2(R / 'FINAL_DELIVERY/solver.py', ROOT / 'solver.py')
    shutil.copy2(R / 'FINAL_DELIVERY/control.py', ROOT / 'fallback_solver.py')
    shutil.copy2(R / 'FINAL_DELIVERY/candidate_solver.py', ROOT / 'candidate_solver.py')
    ignore = ROOT / '.gitignore'
    if '!/candidate_solver.py' not in ignore.read_text().splitlines():
        ignore.write_text(ignore.read_text().rstrip() + '\n!/candidate_solver.py\n')
    shutil.copy2(R / 'experiments/handoff_verifier.py', ROOT / 'tools/verify_handoff.py')
    (ROOT / 'README.md').write_text('\n'.join(lines))
    files = {}
    for name in ['README.md', 'solver.py', 'fallback_solver.py', 'candidate_solver.py', 'requirements.txt', '.gitignore', 'soka-kit', 'Journals', 'evidence', 'tools']:
        p = ROOT / name
        for x in ([p] if p.is_file() else sorted(p.rglob('*'))):
            if x.is_file() and x.name != 'handoff-manifest.json' and '__pycache__' not in x.parts:
                files[str(x.relative_to(ROOT))] = sha(x)
    manifest = {'created_epoch': time.time(), 'files': files, 'archive': old_manifest['archive'],
                'round4': bundle, 'main_algorithm': NAMES[w], 'category': category,
                'default_sha256': deployment['default_sha256'], 'control_sha256': deployment['control_sha256']}
    (ROOT / 'evidence/handoff-manifest.json').write_text(json.dumps(manifest, indent=2) + '\n')
    print(json.dumps({'winner': w, 'source_sha256': deployment['default_sha256'], 'handoff_files': len(files)}))


if __name__ == '__main__':
    main()
