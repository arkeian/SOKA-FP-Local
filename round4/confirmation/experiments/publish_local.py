"""Publish only the verified local delivery files and compact README."""
from pathlib import Path
import hashlib, json, shutil, time
C=Path(__file__).resolve().parents[1]
CORE,ROOT=C.parent,C.parent.parent
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
NAMES={'r4_a':'Queue Search dengan Penyaringan Nominal','r4_f':'QSNS dengan engine cepat','r4_l':'QSNS + Late Acceptance'}


def fmt(x,n=3):
    return f'{0.0 if round(x,n)==0 else x:.{n}f}'.replace('.',',')


def table(headers,rows):
    return '\n'.join(['| '+' | '.join(headers)+' |','|'+'|'.join(['---']*len(headers))+'|']+['| '+' | '.join(map(str,row))+' |' for row in rows])


def main():
    summary=json.loads((C/'reports/decision-summary.json').read_text())
    audit=json.loads((C/'results/completion-audit.json').read_text())
    assert audit['all_passed']
    bundle=json.loads((ROOT/'evidence/round4-confirmation-manifest.json').read_text())
    assert sha(ROOT/bundle['path'])==bundle['bundle_sha256']
    prior=C/'evidence/prior-core'
    old=json.loads((prior/'evidence/handoff-manifest.json').read_text())
    w,c=summary['default_method'],summary['control_method']
    assert sha(C/'FINAL_DELIVERY/solver.py')==summary['default_sha256']
    assert sha(C/'FINAL_DELIVERY/control.py')==summary['control_sha256']
    v=summary['validation']['r4_a']
    category='Hybrid' if w=='r4_l' else 'Heuristic'
    verdict='Late Acceptance melewati gate independen terhadap QSNS asli dan engine F.' if summary['released'] else 'Gate independen belum terpenuhi; QSNS asli dipertahankan.'
    lines=['# SOKA — Handoff Round 4','',f"**Pilihan: {NAMES[w]}.** {verdict}",'',
        table(['Keperluan','Berkas / isian'],[
            ['Source utama',f"**[solver.py](solver.py)** · {(C/'FINAL_DELIVERY/solver.py').stat().st_size} byte"],
            ['Nama algoritma',NAMES[w]],['Kategori',category],
            ['Kontrol pembanding',f"[fallback_solver.py](fallback_solver.py) · {NAMES[c]}"],
            ['Lingkungan','Python 3.12+, [requirements.txt](requirements.txt), [soka-kit](soka-kit/)'],
            ['Bukti terbaru','[Ringkasan](evidence/round4-confirmation-summary.json), [arsip konfirmasi](evidence/round4-confirmation.zip)'],
            ['Studi core dan pilot','[Arsip Round 4](evidence/round4-study.zip)'],
            ['Referensi PDF','[Journals](Journals/)']]),'',
        'Pencarian memakai EDD-MCT dan konstruktor berbatas waktu, pool hingga 16 kandidat, tiga kandidat nominal terbaik + satu kandidat acak, dan archive first strict rounded best. '+('Late Acceptance memakai history 50 batch dan menerima langkah current memburuk/seri untuk melanjutkan pencarian.' if w=='r4_l' else 'Penerimaan QSNS utama mengikuti strict actual improvement.'),'',
        f"SHA-256 utama: `{summary['default_sha256']}`.",'',
        '## Hasil utama','',
        f"L/A pada 12 workload validasi baru × dua seed: pengurangan fitness **{fmt(v['improvement_pct'])}% [{fmt(v['low_pct'])}; {fmt(v['high_pct'])}]**; {v['wins']} menang / {v['ties']} seri / {v['losses']} kalah. Interval 95% adalah bootstrap workload deskriptif. Public tidak mengubah keputusan.",'',
        f"Pada enam public, Late Acceptance memperoleh **{summary['scores']['r4_l']['nilai']}**, QSNS asli **{summary['scores']['r4_a']['nilai']}**. Keputusan rilis mengikuti gate validasi yang dibekukan sebelumnya. Source L tersedia dalam arsip konfirmasi sebagai `round4/confirmation/FINAL_DELIVERY/candidate.py`.",'',
        f"Rubrik lokal enam public, tiga seed per instance: **{summary['scores'][w]['nilai']}/100**. BKS hit **{summary['exact_BKS_hits']}/18 exact**, **{summary['rounded_BKS_hits']}/18 rounded**. Total **516 run**; 12 tes kontrak, enam CLI asli dan 24 sampel CloudSim lulus.",'',
        table(['Public source utama','BKS','Median','Best','Gap median'],[[x['instance'],fmt(float(x['BKS']),6),fmt(float(x['median']),6),fmt(float(x['best']),6),fmt(float(x['median_gap_pct']),2)+'%'] for x in summary['public_selected']]),'',
        '## Menjalankan','', '```bash','python3.12 -m venv .venv',
        '.venv/bin/python -m pip install -r requirements.txt','python3 tools/verify_handoff.py','',
        'PYTHONDONTWRITEBYTECODE=1 .venv/bin/python soka-kit/judge.py run solver.py \\',
        '  --sdk soka-kit/soka_sdk.py --instance soka-kit/instances/P-G-T.json --seed 109001 --json','```','',
        'Pengiriman memakai satu source `.py` maksimal 1 MB dengan `soka_sdk`; log solver ditulis ke stderr. Test memakai satu public dan satu seed. Graded memakai seluruh hidden dengan tiga seed per instance. Nama/kode mengikuti aturan top 10 penyelenggara.','',
        '<details>','<summary><strong>Hasil, resource, sensitivitas dan reproduksi konfirmasi</strong></summary>','',
        (C/'README.md').read_text(),'', '</details>','',
        '<details>','<summary><strong>Riwayat Round 1–4 core, ablation dan pilot</strong></summary>','',
        'Source, hash dan perintah pada bagian riwayat mengacu pada arsip masing-masing tahap.','']
    historical=(prior/'README.md').read_text()
    for name in ['solver.py','fallback_solver.py','candidate_solver.py']:
        historical=historical.replace('('+name+')','(evidence/round4-study.zip)')
    lines += [historical,'','</details>','']
    shutil.copy2(C/'FINAL_DELIVERY/solver.py',ROOT/'solver.py')
    shutil.copy2(C/'FINAL_DELIVERY/control.py',ROOT/'fallback_solver.py')
    # All candidate bytes remain in both research archives; two release sources suffice at root.
    candidate=ROOT/'candidate_solver.py'
    if candidate.exists():
        assert sha(candidate)==sha(CORE/'solvers/r4_l.py')
        candidate.unlink()
    shutil.copy2(CORE/'evidence/prior-handoff/.gitignore',ROOT/'.gitignore')
    shutil.copy2(C/'experiments/handoff_verifier.py',ROOT/'tools/verify_handoff.py')
    (ROOT/'README.md').write_text('\n'.join(lines))
    files={}
    for name in ['README.md','solver.py','fallback_solver.py','requirements.txt','.gitignore','soka-kit','Journals','evidence','tools']:
        p=ROOT/name
        for x in ([p] if p.is_file() else sorted(p.rglob('*'))):
            if x.is_file() and x.name!='handoff-manifest.json' and '__pycache__' not in x.parts:
                files[str(x.relative_to(ROOT))]=sha(x)
    delivery={'default_method':w,'control_method':c,'default_sha256':summary['default_sha256'],
        'control_sha256':summary['control_sha256'],'default_member':'round4/confirmation/FINAL_DELIVERY/solver.py',
        'control_member':'round4/confirmation/FINAL_DELIVERY/control.py'}
    manifest={'created_epoch':time.time(),'files':files,'archive':old['archive'],'round4':old['round4'],
        'confirmation':bundle,'delivery':delivery,'main_algorithm':NAMES[w],'category':category}
    (ROOT/'evidence/handoff-manifest.json').write_text(json.dumps(manifest,indent=2)+'\n')
    print(json.dumps({'default':w,'category':category,'files':len(files),'source_sha256':summary['default_sha256']}))


if __name__=='__main__':
    main()
