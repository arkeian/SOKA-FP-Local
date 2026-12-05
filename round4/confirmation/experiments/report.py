"""Concise Indonesian confirmation report; all comparisons derive from raw rows."""
from pathlib import Path
import collections, csv, json, statistics, sys, time
C = Path(__file__).resolve().parents[1]
CORE, ROOT = C.parent, C.parent.parent
sys.path.insert(0, str(CORE / 'experiments'))
import analyze as a
a.R = C
NAMES = {'r4_a': 'QSNS asli', 'r4_f': 'Engine F', 'r4_l': 'QSNS + Late Acceptance'}


def fmt(x, n=3):
    return '—' if x is None else f'{0.0 if round(x,n)==0 else x:.{n}f}'.replace('.', ',')


def effect(x):
    return f"{fmt(x['improvement_pct'])}% [{fmt(x['low_pct'])}; {fmt(x['high_pct'])}]"


def table(headers, rows):
    return '\n'.join(['| '+' | '.join(headers)+' |', '|'+'|'.join(['---']*len(headers))+'|']
                     + ['| '+' | '.join(map(str,row))+' |' for row in rows])


def main():
    audit = json.loads((C / 'results/completion-audit.json').read_text())
    assert audit['all_passed']
    decision = json.loads((C / 'experiments/release-decision.json').read_text())
    data = {role: a.read(role) for role in ['validation','public']}
    summaries = {role: a.summarize(role) for role in data}
    public = list(csv.DictReader((C / 'reports/public-BKS-dashboard.csv').open()))
    scores = json.loads((C / 'reports/public-rubric.json').read_text())
    pilot = json.loads((CORE / 'reports/decision-summary.json').read_text())
    winner, control = decision['default_method'], decision['control_method']
    selected = [x for x in public if x['method']==winner]
    assert len(selected)==6 and all(int(x['seeds'])==3 for x in selected)
    hits = sum(int(x['exact_BKS_hits']) for x in selected)
    rounded = sum(int(x['rounded_feedback_BKS_hits']) for x in selected)
    public_cmp = a.compare(data['public'],'r4_l','r4_a')
    comparisons = {x['control']: x for x in decision['comparisons']}
    lines = ['# Konfirmasi independen QSNS + Late Acceptance','',
        f"**Gerbang konfirmasi: {'lulus' if decision['released'] else 'tidak lulus'}. Source utama: {NAMES[winner]}; kontrol source: {NAMES[control]}.**",'',
        f"Pilot L: {effect(pilot['controller']['r4_a'])} pada 12 workload × satu seed. Konfirmasi memakai 12 workload baru × dua seed, dengan QSNS asli A dan engine F sebagai kontrol. History 50 dan seluruh kode peserta tetap sama.",'',
        table(['Kontras validasi','Basis','Pengurangan [interval 95%]','Menang/seri/kalah'],
            [[f"L / {NAMES[x['control']]}",x['workloads'],effect(x),f"{x['wins']}/{x['ties']}/{x['losses']}"] for x in decision['comparisons']]),'',
        'Gate dipatok sebelum outcome: untuk L/A dan L/F, pengurangan geometrik ≥1%, batas bawah bootstrap workload >0, mayoritas menang, dan nol kegagalan. Keputusan dicatat sebelum run public pertama. Public tidak mengubah pilihan atau parameter. Interval yang ditampilkan bersifat deskriptif.','',
        '## Public lengkap','',
        f"L versus A pada enam public: **{effect(public_cmp)}**, {public_cmp['wins']} menang / {public_cmp['ties']} seri / {public_cmp['losses']} kalah. Skor rubrik lokal source utama **{scores[winner]['nilai']}/100**; BKS **{hits}/18 exact**, **{rounded}/18 rounded**.",'',
        table(['Metode','Q','S','E','K','Nilai'],[[NAMES[m],*[fmt(scores[m][k],2) for k in ['Q','S','E','K']],scores[m]['nilai']] for m in ['r4_a','r4_l']]),'',
        table(['Public source utama','BKS','Median','Best','Worst','Gap median','Hit exact/rounded'],
            [[x['instance'],fmt(float(x['BKS']),6),fmt(float(x['median']),6),fmt(float(x['best']),6),fmt(float(x['worst']),6),fmt(float(x['median_gap_pct']),2)+'%',x['exact_BKS_hits']+'/'+x['rounded_feedback_BKS_hits']] for x in selected]),'',
        'Public menggunakan anchor penyelenggara yang sama dan sudah pernah dikonsumsi pada putaran sebelumnya. Nilai di atas dihitung dari tiga seed per instance dengan fungsi scoring kit asli.','',
        '## Biaya komputasi dan kualitas awal','']
    resource_rows=[]
    for role, summary in summaries.items():
        for x in summary['methods']:
            resource_rows.append([role,NAMES[x['method']],x['runs'],fmt(100*x['mean_FE_fraction'],1),fmt(x['mean_child_CPU_s'],2),fmt(x['mean_wall_s'],2),x['peak_RSS_kib']])
    lines += [table(['Panel','Metode','Run','FE%','CPU anak s','Wall s','Peak RSS KiB'],resource_rows),'']
    early=[]
    for cp in ['10%','25%','50%']:
        rows=[dict(x,fitness=x['checkpoints'][cp]) for x in data['validation']]
        cmp=a.compare(rows,'r4_l','r4_a')
        paired=collections.defaultdict(dict)
        for x in rows:
            if x['method'] in ['r4_a','r4_l']:paired[(x['path'],x['seed'])][x['method']]=x
        reached=sum(all(x[m]['checkpoints_reached'][cp] for m in ['r4_a','r4_l']) for x in paired.values())
        early.append([cp,effect(cmp),f'{reached}/{len(paired)}'])
    lines += [table(['Checkpoint FE','L/A pengurangan','Keduanya mencapai checkpoint'],early),'',
        'Checkpoint yang belum tercapai memakai padding terminasi resmi. CPU anak dipisahkan dari wall; evaluator, komunikasi, dan observer juga memakai wall time.','',
        '## Sensitivitas dan kasus rugi','']
    manifest=json.loads((C/'experiments/data-manifest.json').read_text())
    meta={x['path']:x for x in manifest['validation']}
    family_rows=[]
    for family in sorted({x['factors']['error'] for x in meta.values()}):
        subset=[x for x in data['validation'] if meta[x['path']]['factors']['error']==family]
        cmp=a.compare(subset,'r4_l','r4_a')
        family_rows.append([family,cmp['workloads'],effect(cmp),f"{cmp['wins']}/{cmp['ties']}/{cmp['losses']}"])
    lines += [table(['Keluarga error','Basis','L/A pengurangan','M/S/K'],family_rows),'',
        'Tiga basis per keluarga; stratifikasi deskriptif karena VM, distribusi dan constraint ikut bervariasi.','']
    worst=sorted(comparisons['r4_a']['per_workload'],key=lambda x:x['improvement_pct'])[:3]
    lines += [table(['Basis validasi','L/A pengurangan','Pasangan seed'],[[x['base_id'],fmt(x['improvement_pct'])+'%',x['paired_runs']] for x in worst]),'',
        '## Bukti dan reproduksi','',
        f"Konfirmasi menyelesaikan **{audit['timed_runs']} run**, sehingga total Round 4 menjadi **{audit['total_R4_timed_runs']} run**. Audit sumber/data, limit asli, RAM, first paid rounded archive, power dan Oracle fast/detail lulus. Sembilan sampel CloudSim tambahan lulus; total lintas tahap 24. Dua belas tes kontrak dan enam CLI asli dari tahap sebelumnya tetap berlaku karena seluruh source peserta identik.",'',
        'Data memakai master 2026120424: size×error seimbang, kedua tier, n=300/600/1.000, m hingga64; dua Weibull dan dua blok SDSC dengan indeks custom berbeda dari riwayat yang dapat direkonstruksi. Raw pool SDSC telah dikonsumsi sebelumnya. Source/data/gate/case fisik dibekukan sebelum outcome konfirmasi.','',
        'Sumber dan hash: `experiments/source-freeze.json`; rencana: `validation-plan.json`, `public-plan.json`; raw: `results/*.jsonl`; keputusan: `experiments/release-decision.json`; audit: `results/completion-audit.json`. L menerima langkah current lebih buruk/seri, sementara archive menyimpan first strict rounded best. Parameter tidak diubah dari pilot.','',
        'Dari root proyek, setelah membuka arsip:', '', '```bash',
        'python3 -m zipfile -e evidence/study-records.zip .study-archive',
        'python3 -m zipfile -e evidence/round4-study.zip .',
        'python3 -m zipfile -e evidence/round4-confirmation.zip .','```','',
        'Deklarasi AI: Codex membantu implementasi, eksperimen, analisis, verifikasi dan dokumentasi.']
    (C/'README.md').write_text('\n'.join(lines)+'\n')
    summary={'created_epoch':time.time(),'released':decision['released'],'default_method':winner,'control_method':control,
        'default_sha256':decision['default_sha256'],'control_sha256':decision['control_sha256'],'validation':comparisons,
        'public_comparison':public_cmp,'scores':scores,'exact_BKS_hits':hits,'rounded_BKS_hits':rounded,'timed_runs':audit['timed_runs'],
        'total_R4_timed_runs':audit['total_R4_timed_runs'],'public_selected':selected,'audit_checks':len(audit['checks'])}
    (C/'reports/decision-summary.json').write_text(json.dumps(summary,indent=2)+'\n')
    print(json.dumps({'released':decision['released'],'default':winner,'validation_L_A':effect(comparisons['r4_a']),
                      'public_L_A':effect(public_cmp),'score':scores[winner]['nilai'],'BKS_hits':hits}))


if __name__=='__main__':
    main()
