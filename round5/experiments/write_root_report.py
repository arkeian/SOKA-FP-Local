"""Readable Indonesian report assembled from completed, frozen study evidence."""
from pathlib import Path
import json
ROOT=Path(__file__).resolve().parents[2];R=ROOT/'round5'
def num(v,d=3):return f'{float(v):.{d}f}'.replace('.',',')
def effect(x):return f"{num(x['improvement_pct'])}% [{num(x['low_pct'])}; {num(x['high_pct'])}]"
def main():
    s=json.loads((R/'reports/final-summary.json').read_text());b=s['standalone'];c=s['hybrid'];d=s['delivery'];audit=s['audit'];default=d['default_method'];classic=b['classical'];qi=b['selected']
    names={'A':'QSNS','F':'QSNS engine F','tesb':'TESB','simcim':'SimCIM','dsb':'dSB','random':'sampling acak','sqa_fixed':'SQA diperbaiki',**c.get('names',{})};name=lambda m:names.get(m,m)
    costs={(x['role'],x['method']):x for x in s['costs']}
    def cost(m,role='selection'):
        x=costs[(role,m)];return f"{num(100*float(x['mean_FE_fraction']),1)}% | {num(x['mean_child_CPU_s'])} | {num(x['mean_wall_s'])} | {num(float(x['peak_RSS_kib'])/1024,1)}"
    score=s['public_scores'][default];pub=[x for x in s['public'] if x['method']==default];hits=sum(int(x['exact_BKS_hits']) for x in pub);rounded=sum(int(x['rounded_feedback_BKS_hits']) for x in pub);npublic=sum(int(x['seeds']) for x in pub)
    text=f'''# SOKA — Penjadwalan Task Cloud

**Source utama: [solver.py](solver.py) — {d['name']}.** {c.get('short_conclusion',c.get('conclusion','Keputusan mengikuti seleksi sebelum assessment.'))}

| Kebutuhan | Berkas / isian |
|---|---|
| Source pengiriman | [solver.py](solver.py) · {format(d['primary_bytes'], ',').replace(',', '.')} byte · memakai `soka_sdk` |
| Nama algoritma | {d['name']} |
| Kategori | **{d['category']}** |
| Fallback | [fallback_solver.py](fallback_solver.py) · {d['fallback_name']} |
| Lingkungan | Python 3.12, [requirements.txt](requirements.txt), [soka-kit](soka-kit/) |
| Referensi | 13 PDF pengguna di [Journals](Journals/) |

## Menjalankan dan menyerahkan

```bash
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
python3 tools/verify_handoff.py

PYTHONDONTWRITEBYTECODE=1 .venv/bin/python soka-kit/judge.py run solver.py \\
  --sdk soka-kit/soka_sdk.py --instance soka-kit/instances/P-G-T.json --seed 560001 --json
```

Ganti source menjadi `fallback_solver.py` untuk fallback. Log algoritma masuk stderr; stdout dipakai protokol SDK. Berkas ekspor sendiri sudah lulus judge asli pada kasus ketat dan terbesar (1.000 task / 64 VM).

Pada [form pengiriman](https://soka.it-its.id/c/hybrid-2026/submit), gunakan nama dan kategori di atas serta satu file `.py` maksimal 1 MB. **Test** memakai satu public dan satu seed, menampilkan stderr, dan tidak dinilai. **Graded** memakai seluruh hidden instance dengan tiga seed per instance. Sebelum unggah, periksa [top 10 terbaru](https://soka.it-its.id/c/hybrid-2026/leaderboard): aturan mencakup nama dan kemiripan source ≥60%, dengan pengecualian graded yang lebih awal. Pengujian yang selesai pada studi ini adalah CLI lokal; langkah Test server dilakukan manual.

## Round 5 — hasil dan keputusan

Studi baru memeriksa ulang kontrol akhir Round 4, SDK, objective, limit, sumber paper, dan host. A adalah QSNS asli; F mengubah engine perhitungan dengan proposal yang sama. Seluruh perbandingan utama di bawah berasal dari run berpasangan dalam sesi Round 5.

### 1. Screen empat metode

| Metode | Mekanisme CPU | Sumber dan adaptasi | Rasio fitness screen / QSNS |
|---|---|---|---:|
| dSB | Dinamika posisi/momentum spin, gaya tanda posisi, dinding inelastik | [Goto dkk., 2021](https://doi.org/10.1126/sciadv.abe7953), persamaan 17–18; linear field dipertahankan | 1,0896 |
| TESB | dSB dengan penalti dari riwayat konfigurasi warm-up | [TESB, 2026](https://www.nature.com/articles/s42005-026-02538-2), persamaan 9–10; 64 iterasi, delapan sampel, checking ≈90% | 1,0420 |
| SimCIM | Amplitudo kontinu, momentum, noise, clipping | [Tiunov dkk., 2019](https://doi.org/10.1364/OE.27.010288), persamaan 5–6; port NumPy CPU dengan pump lokal tetap | 1,0507 |
| SQA diperbaiki | Monte Carlo path-integral dengan delapan replika Trotter | [Santoro dkk., 2002](https://doi.org/10.1126/science.1068774); PT=1, Γ=2,5→10⁻⁶, 64 sweep | 1,1530 |

Rasio lebih kecil lebih baik. **TESB, SimCIM, dan dSB maju.** Seluruh metode valid memperbaiki inisialisasi pada enam workload, tetapi masih tertinggal dari QSNS pada agregat screen. Pilot memakai enam workload 50–150 task × dua seed, FE 256, CPU 1,5 detik, dan wall 6 detik. Probe berikutnya memakai limit asli 300 task ketat dan 1.000/64 normal. Sampling acak menjadi kontrol klasik terbaik dengan pemetaan yang sama; SA dan Metropolis dengan tenure tiga juga diuji.

**SQA diperbaiki dan tetap disimpan.** Port awal salah karena memperbarui replika bertetangga serentak. Audit transisi menunjukkan residual stasioneritas 0,032681. Pembaruan even/odd, serta sekuensial untuk jumlah replika ganjil, memperbaiki kernel; tes stasioneritas dengan field, actual sweep, dan kontrak SDK lulus. Tidak ada parameter yang dituning. Screen ulang 36 run memakai A/random/SQA diperbaiki pada data development dan limit yang sama. SQA berada di peringkat keempat, sehingga tidak dipaksakan maju. Pada satu probe besar, fitness-nya 0,585731 versus A 0,596949; hasil ini tidak mengganti gerbang screen. Hasil port lama dipertahankan sebagai diagnostik, terpisah dari bukti performa SQA valid.

[CQGA (2024)](https://doi.org/10.1016/j.jpdc.2024.104920) dan [FOG-QIEA (1 Februari 2026)](https://www.nature.com/articles/s41598-025-33627-x) ditunda setelah metode lengkap dibaca. CQGA memiliki kondisi pengukuran bit yang berlawanan antara teks/Algorithm 2 serta decoder multivalue yang belum jelas. FOG-QIEA menyisakan ambiguitas `corr`, θ, dan normalisasi encoding. Keduanya tidak diberi skor performa. Tahun dalam DOI FOG tidak menyatakan tahun publikasinya; dSB bertahun 2021 dan SimCIM 2019.

Kode CPU TESB penulis dipin pada commit `e41481fae81c2e3c49841af0b1e27b8c14872fd8` (MIT). Uji lintasan dSB 12 langkah dengan field cocok terhadap kode tersebut. Adaptasi ukuran, jadwal SimCIM, dan warm-start SQA lokal dinyatakan pada `round5/SOURCES.md` di arsip. Angka benchmark perangkat keras paper tidak dipindahkan menjadi klaim kecepatan laptop.

### 2. Pemetaan jadwal ke Ising

Setiap bit mengubah VM eligible dan insertion key satu task, maksimal sepuluh task per blok. Task lain mempertahankan assignment dan urutan relatif. Seluruh kombinasi bit lengkap dan RAM-valid, tanpa repair. Ini neighborhood lokal yang mencakup perubahan urutan antrean.

Model memakai fitness nominal lengkap pada titik jangkar Hamming weight 0/1/2:

```text
E(x) = c + Σ l_i x_i + Σ_(i<j) q_ij x_i x_j
c = f(0)
l_i = f(e_i) − f(0)
q_ij = f(e_i+e_j) − f(0) − l_i − l_j
```

Energi tepat pada jangkar, sementara interaksi orde lebih tinggi dari dispatch, maxima, indikator SLA, DI, dan caps diabaikan. Kandidat hasil kernel dinilai ulang secara nominal sebelum dibayar. Dengan Q simetris berdiagonal nol, `x=(s+1)/2`, dan konvensi `E_I=−½sᵀJs−hᵀs+offset`, source memakai `J=−Q/4`, `h=−l/2−Q1/4`, serta offset yang diuji secara exhaustive. Linear field tidak dibuang.

Sepuluh bit merepresentasikan 1.024 kombinasi, memakai 56 jangkar, 45 coupling, nol auxiliary, dan matriks float64 800 byte; decoder/cache memiliki biaya tambahan. Model tidak menyimpan seluruh jadwal dalam diagonal one-hot. Pada enam blok B=8 yang dienumerasi penuh, median korelasi peringkat energi/nominal fitness 0,991082 dan minimum energi tidak memperburuk nominal pada 5/6 blok. Ini gerbang pemetaan, belum membuktikan manfaat scheduling.

Wrapper independen mulai dari EDD-MCT, membangun blok pada archive berbayar, mendecode hingga 16 state berenergi rendah, lalu membayar tiga kandidat nominal terbaik dan satu acak. Konstruktor dan proposal QSNS baru dipertimbangkan pada tahap hybrid. Semua kernel berbagi pemetaan dan decoder; SA, Metropolis-tenure, sampling acak, serta enumeration kecil menguji kontribusi pencariannya.

### 3. Seleksi standalone

Dua belas workload baru × dua seed membandingkan tiga kandidat dengan A, F, dan sampling acak pada limit asli. Port SQA lama dihentikan pada batas antarjob; 28 hasil lain dipakai kembali, enam SQA lama disimpan sebagai diagnostik, dan 18 job port lama yang belum dimulai diganti 24 dSB. Akhirnya terdapat 144 run valid yang berpasangan, ditambah enam diagnostik tersebut.

| Kandidat | Pengurangan fitness terhadap {name(classic)} [95% interval] | Menang/kalah | Mean FE | CPU solver (s) | Wall (s) | Peak RSS (MiB) |
|---|---:|---:|---:|---:|---:|---:|
'''
    for m in b['ranked_quantum']:
        comp=next(x for x in b['comparisons'] if x['method']==m and x['control']==classic)
        text+=f"| {name(m)} | {effect(comp)} | {comp['wins']}/{comp['losses']} | {cost(m)} |\n"
    text+=f'''
**{name(qi)} dipilih sebagai kandidat quantum-inspired; runner-up {name(b['runner_up'])}.** Pemilihan mengutamakan fitness akhir; selisih ≤0,5% dipecahkan dengan kualitas checkpoint FE 10/25/50%, lalu CPU. Kontrol klasik dipilih dari A/F/sampling acak, dengan preferensi sederhana dalam selisih 1%. Pemilihan ini selesai sebelum hybrid, assessment, atau public dibuka.

### 4. Diagnosis dan hybrid

{c.get('rationale','Diagnosis dan alokasi tercatat sebelum pengujian hybrid.')}

{c.get('design_description','Tidak ada integrasi tambahan yang dipromosikan tanpa pengujian parent dan pengganti klasik.')}

'''
    comps=c.get('report_comparisons',c.get('comparisons',[]))
    if comps:
        text+='| Metode / kontrol | Pengurangan fitness [95% interval] | Menang/kalah |\n|---|---:|---:|\n'
        for x in comps:text+=f"| {name(x['method'])} / {name(x['control'])} | {effect(x)} | {x['wins']}/{x['losses']} |\n"
    text+=f'''
{c.get('conclusion','Gerbang memilih artefak yang layak sebelum assessment.')}

Gerbang promosi mensyaratkan pengurangan ≥1%, batas bawah interval >0, mayoritas workload menang, dan nol kegagalan terhadap kontrol terkuat serta parent lengkap. Pengganti klasik berbagi decoder dan total budget untuk menguji apakah komponen quantum-inspired memberi tambahan manfaat. Alokasi hybrid ditetapkan dari biaya terukur sebelum outcome; seluruh FE, warm-up, fitting, dan perpindahan komponen memakai satu total budget. ALNS tidak digunakan.

### 5. Assessment baru dan public

Source utama dan fallback dibekukan sebelum panel assessment 12 workload × dua seed, sensitivitas estimasi, dan public. Data ini tidak dipakai untuk tuning atau memilih ulang source.

| Metode / kontrol pada assessment | Pengurangan fitness [95% interval] | Menang/kalah |
|---|---:|---:|
'''
    for x in s['assessment_comparisons']:text+=f"| {name(x['method'])} / {name(x['control'])} | {effect(x)} | {x['wins']}/{x['losses']} |\n"
    text+=f'''
Source utama memperoleh **{score['nilai']}/100** pada enam public × tiga seed: Q {num(score['Q'],2)}, S {num(score['S'],2)}, E {num(score['E'],2)}, K {num(score['K'],2)}. Hit BKS exact **{hits}/{npublic}**, berdasarkan rounded feedback **{rounded}/{npublic}**. Angka berikut merupakan dashboard lokal dari anchor kit yang tetap.

| Public | BKS | Median | Best | Gap median | Pengurangan yang diperlukan |
|---|---:|---:|---:|---:|---:|
'''
    for x in sorted(pub,key=lambda x:x['instance']):text+=f"| {x['instance']} | {num(x['BKS'],6)} | {num(x['median'],6)} | {num(x['best'],6)} | {num(x['median_gap_pct'],2)}% | {num(x['median_required_reduction_pct'],2)}% |\n"
    text+='''
`gap=(fitness−BKS)/BKS`; pengurangan yang diperlukan memakai penyebut fitness. Best, worst, simpangan antar-seed, exact/rounded hits, serta Q/S/E/K per instance tersedia dalam ringkasan mesin. BKS adalah referensi scalar; sisa gap tidak diatribusikan secara kausal kepada satu komponen.

### Data, biaya, dan batas kesimpulan

Setiap panel utama memiliki empat workload pada masing-masing n=300/600/1.000, enam ketat/enam normal, empat keluarga error estimasi, dan delapan kasus RAM terbatas. Master seed 2026120505 memakai stream per role/faktor. Assessment memasukkan Weibull serta dua blok SDSC dengan indeks custom yang berbeda dari putaran lama yang dapat direkonstruksi. Tidak ada hash fixture identik dengan fixture custom lama. Pool SDSC sudah pernah dipakai dan overlap public yang tidak dapat direkonstruksi tetap tidak diketahui. Faktor tidak sepenuhnya crossed dan beberapa berkorelasi; panel ini tidak mewakili distribusi hidden yang diketahui.

Pengurangan fitness dihitung dari log rasio berpasangan per seed, dirata-ratakan dalam workload, lalu antar-workload. Interval memakai 10.000 bootstrap workload dan bersifat deskriptif tanpa koreksi multipel. Enam fixture kausal berasal dari dua basis aktual tetap, sehingga bukan enam workload independen. Tabel ukuran/tier/error/distribusi/RAM serta loss per workload disimpan dalam arsip.

'''
    effects=[x for x in s['causal']['effects'] if x['method']==default and x['beta']!=0]
    text+='Pada dua basis aktual tetap, perubahan slope estimasi β memberi pengurangan fitness terhadap β=0 sebesar '+', '.join(f"{num(x['improvement_vs_beta0_pct'])}% (β={num(x['beta'],2)})" for x in effects)+'. Ini diagnosis dua kasus dengan seed/noise tetap, bukan estimasi efek populasi hidden.\n\n'
    text+=f'''Studi menyelesaikan **{audit['timed_runs']} run fisik**, termasuk {audit['invalid_old_SQA_diagnostic_runs']} diagnostik port SQA lama; {audit['valid_mechanism_runs']} run memakai implementasi valid. Run valid tersebut terpisah dari biaya tes, enumeration, dan intake sumber. CPU tabel adalah proses solver; wall juga mencakup evaluator Python, komunikasi, dan overhead observasi. Fitting/kernel/decode dicatat terpisah, bukan dianggap seluruh biaya. Archive tidak pernah diganti kandidat yang belum dibayar.

Host yang diperiksa: Ryzen 5 7535HS, RAM sekitar 24,49 GiB, CPython 3.12.16, NumPy 2.2.6, SciPy 1.15.3. Optimizer serial, thread native satu, mains dan mode performance dipantau setiap 0,5 detik. Limit resmi tetap FE 5n/20n, CPU 15/25/40 detik, wall dua kali CPU, RAM 512/512/1.024 MB; guard source 85% CPU/wall. Hasil pertama yang valid lingkungan dipertahankan tanpa memilih dari fitness.

Seluruh audit source/data/freeze, limit, paid archive, deduplikasi, resource, dan paritas Oracle saved/fast/detail lulus. Empat pemeriksaan CLI exact-file serta {s['cloudsim']['passed']} sampel CloudSim lulus. Checker offline memakai CloudSim Plus 8.5.7 yang dipin, skala MI/MIPS bersama ×10⁶, epsilon event 10⁻⁷ detik, dan toleransi timing 10⁻⁴ detik; objective tetap Python resmi. Ini hasil implementasi klasik pada CPU dan tidak menunjukkan quantum computational advantage.

<details>
<summary>Identitas source yang dibekukan</summary>

```text
solver.py          {d['primary_sha256']}
fallback_solver.py {d['fallback_sha256']}
```

</details>

'''
    old=(R/'control/README.md').read_text();model=old.split('## Cara kerja QSNS',1)[1].split('<details>',1)[0]
    text+='## Model dan kontrol QSNS'+model
    r4result=old.split('## Hasil dan keputusan akhir',1)[1].split('## Cara kerja QSNS',1)[0]
    start=old.index('<details>\n<summary><strong>Round 4:');end=old.index('</details>',start)+len('</details>')
    r4detail=old[start:end];r4detail=r4detail.split('</summary>',1)[1].rsplit('</details>',1)[0]
    text+='''<details>
<summary><strong>Riwayat Round 4</strong></summary>

Angka berikut berasal dari studi Round 4; perbandingan Round 5 menggunakan run baru yang dilaporkan di atas.

'''+r4result+r4detail+'\n</details>\n\n'
    start=old.index('<details>\n<summary><strong>Round 1–3:');end=old.index('## Isi handoff dan reproduksi',start)
    text+=old[start:end]
    text+='''## Isi handoff dan reproduksi

Root berisi README, dua source, requirements, kit, Journals, evidence, dan tools. Semua 358 aset Round 4 dipertahankan, termasuk direktori kerja, hasil mentah, freeze, log, serta arsip; direktori `round4/`, `round5/`, konteks handoff, dan prompt riset diizinkan dalam Git. Arsip Round 5 juga menyertakan 23 aset kerja Round 4 yang belum tercakup dalam bundle lamanya.

[Ringkasan Round 5](evidence/round5-summary.json) memuat keputusan, perbandingan, biaya, public, dan audit. [Arsip studi Round 5](evidence/round5-study.zip) memuat source seluruh kandidat termasuk SQA diperbaiki, raw rows, fixture, source map, protocol, freeze, tes, serta paket akhir. Untuk memeriksa ulang bukti lengkap:

```bash
python3 -m zipfile -e evidence/study-records.zip .study-archive
python3 -m zipfile -e evidence/round4-study.zip .
python3 -m zipfile -e evidence/round4-confirmation.zip .
python3 -m zipfile -e evidence/round5-study.zip .
python3 tools/verify_handoff.py
```

| Isi setelah ekstraksi | Lokasi |
|---|---|
| Metode, sumber, dan pemetaan | `round5/METHODS.md`, `SOURCES.md`, `MAPPING.md` |
| Rencana, seed, data/source freeze | `round5/PROTOCOL.json`, `experiments/`, `freezes/` |
| Hasil, biaya, loss per faktor | `round5/reports/`, `results/` |
| Source utama/fallback, strategy card, petunjuk Test | `round5/FINAL_DELIVERY/` |
| Perbaikan SQA dan tesnya | `round5/solvers/sqa_fixed.py`, `tests/test_sqa_fixed.py` |
| Seluruh putaran lama | `round4/`, `round4/confirmation/`, `.study-archive/` |

Verifier memeriksa integritas dan kelengkapan hasil tanpa mengulang optimizer. Reproduksi run mengikuti plan per tahap, memakai environment mains/performance, sumber beku, dan batas asli; jumlah FE dapat berubah karena guard waktu. Jurnal dan kode penulis disimpan dengan status lisensi serta sumbernya.

Codex membantu riset, implementasi, eksperimen, analisis, dan dokumentasi.
'''
    (ROOT/'README.md').write_text(text)
    print(json.dumps(dict(README_lines=len(text.splitlines()),default=default,public_score=score['nilai'],exact_BKS_hits=hits)))
if __name__=='__main__':main()
