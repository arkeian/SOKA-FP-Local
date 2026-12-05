# SOKA — Penjadwalan Task Cloud

**Source utama: [solver.py](solver.py).** Algoritma **Queue Search dengan Penyaringan Nominal (QSNS)** dipertahankan setelah empat putaran eksperimen. Tambahan mekanisme belum memberikan perbaikan yang konsisten pada validasi baru.

| Kebutuhan | Berkas / isian |
|---|---|
| Source pengiriman | [solver.py](solver.py) · 9.176 byte · memakai `soka_sdk` |
| Nama algoritma | Queue Search dengan Penyaringan Nominal |
| Kategori | **Heuristic** |
| Kontrol pembanding | [fallback_solver.py](fallback_solver.py) · QSNS dengan engine cepat (F) |
| Lingkungan | Python 3.12+, [requirements.txt](requirements.txt), [soka-kit](soka-kit/) |
| Referensi | 13 PDF di [Journals](Journals/) |

## Menjalankan

```bash
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
python3 tools/verify_handoff.py

PYTHONDONTWRITEBYTECODE=1 .venv/bin/python soka-kit/judge.py run solver.py \
  --sdk soka-kit/soka_sdk.py --instance soka-kit/instances/P-G-T.json --seed 109001 --json
```

Ganti instance dan seed sesuai kebutuhan. Untuk membandingkan engine F, ganti source menjadi `fallback_solver.py`. Log solver ditulis ke stderr; stdout digunakan protokol SDK.

Pengiriman memakai satu berkas `.py` maksimal 1 MB. **Test** menjalankan satu public dan satu seed, menampilkan stderr, dan tidak dinilai. **Graded** menjalankan seluruh hidden instance dengan tiga seed per instance. Aturan top 10 berlaku pada nama algoritma dan kemiripan source ≥60%, dengan pengecualian pemakaian graded yang lebih awal.

## Status Round 5

Screen quantum-inspired dan perbaikan SQA selesai. Seleksi lanjutan menyimpan **140/150 run fisik**; hybrid dan assessment akhir belum dijalankan. Source utama tetap hasil Round 4. Lihat [konteks kelanjutan](CONTEXT.MD) dan [laporan screen](round5/screen/README.md). Seluruh aset Round 4 tetap disimpan.

## Hasil dan keputusan akhir

**QSNS asli memperoleh 72/100 pada enam public × tiga seed; BKS belum tercapai (0/18 hit exact maupun rounded).** Tabel berikut memakai run konfirmasi terakhir. G = GoCJ, R = SYN, S = SDSC; N = normal, T = ketat. Fitness lebih kecil lebih baik; gap dihitung terhadap BKS.

| Public (task/VM) | BKS | Median QSNS | Best QSNS | Gap median |
|---|---:|---:|---:|---:|
| P-G-N (600/40) | 1,095188 | 1,228470 | 1,186499 | 12,17% |
| P-G-T (300/20) | 1,069306 | 1,166362 | 1,151472 | 9,08% |
| P-R-N (800/52) | 0,880841 | 0,951493 | 0,945148 | 8,02% |
| P-R-T (500/32) | 1,402830 | 1,537446 | 1,537295 | 9,60% |
| P-S-N (600/40) | 1,431143 | 1,516423 | 1,511359 | 5,96% |
| P-S-T (300/20) | 1,429490 | 1,525025 | 1,496150 | 6,68% |

Engine F menurunkan rata-rata CPU proses solver **8,80%** dan menaikkan FE per CPU **10,55%** pada assessment. Microbenchmark state/cache/hash memperlihatkan percepatan 1,46–1,61× dengan hasil nominal identik. F tersedia sebagai kontrol; source utama tetap QSNS asli.

QSNS + Late Acceptance (L) sempat memperbaiki fitness **3,061%** pada pilot. Pada 12 workload baru × dua seed, hasilnya **0,978% lebih buruk** daripada QSNS asli maupun engine F, dengan interval pengurangan fitness **[−4,243%; 1,461%]** dan 6 menang / 6 kalah. Public L memperoleh **76**, dibanding QSNS asli **72**. Keputusan mengikuti gerbang validasi yang ditetapkan sebelum public, sehingga L disimpan sebagai kandidat penelitian dalam arsip.

Round 4 menyelesaikan **516 run**, tanpa kegagalan algoritma. Dua belas tes kontrak, enam pemeriksaan CLI, paritas Oracle pada seluruh schedule final, dan 24 sampel CloudSim lulus. Angka serta tabel lengkap tersedia pada [ringkasan konfirmasi](evidence/round4-confirmation-summary.json).

## Cara kerja QSNS

Setiap task ditempatkan pada VM yang RAM-nya cukup, lalu diurutkan dalam antrean. Task bersifat non-preemptive; VM dua core menjalankan task berikutnya pada core yang paling awal kosong. Durasi aktual hanya tersedia melalui evaluator berbayar; model nominal memakai estimasi durasi.

```text
bangun EDD-MCT dan bayar evaluasi awal
coba konstruktor berbasis objective dengan urutan EDD/LPT/SPT
selama budget FE dan waktu tersedia:
    buat hingga 16 kandidat relokasi, swap, atau pengurutan antrean
    buang kandidat duplikat
    pilih 3 kandidat nominal terbaik + 1 kandidat acak
    evaluasi kandidat terpilih dengan evaluator aktual
    simpan schedule pertama yang mencapai fitness rounded terbaik
kembalikan schedule terbaik yang sudah dievaluasi
```

Kalibrasi durasi dinonaktifkan pada source utama. Pencarian berhenti pada guard 85% batas resource atau setelah 50 pool kosong berturut-turut. Model menghitung ulang antrean yang berubah, lalu memindai ringkasan VM; screening nominal menghemat FE tetapi tetap memakai CPU.

Objective enam public mengikuti [Oracle](soka-kit/soka/oracle.py):

```text
fitness = 0,35·M/M_LB + 0,25·C/C_LB + 0,10·DI + 0,30·SLA + 3·penalty
SLA     = mean(tardiness positif)/M_LB + porsi task terlambat >0,05 detik
penalty = excess biaya/cost cap + excess makespan/deadline global
          (hanya untuk batas yang tersedia pada instance)
```

M adalah makespan; C adalah jumlah waktu eksekusi task × tarif VM. Beban VM dihitung sebagai total waktu eksekusi dibagi jumlah core; DI = (beban terbesar − terkecil)/rata-rata, termasuk VM kosong. Konstanta normalisasi berasal dari instance. [Penilaian](soka-kit/soka/scoring.py) memakai 60% Quality, 10% Consistency, 15% Efficiency pada checkpoint FE 10/25/50%, dan 15% Compliance.

<details>
<summary><strong>Round 4: rancangan, ablation, dan temuan</strong></summary>

### Varian yang diuji

A adalah source QSNS asli. F mengganti engine dengan dispatch khusus satu/dua core, cache digest antrean, dan indeks pemilik task. B–E, G, X, serta L memakai engine F agar biaya engine dapat dipisahkan dari perubahan pencarian.

| ID | Perubahan terhadap F | Pengurangan fitness [interval 95%] |
|---|---|---:|
| A | QSNS asli, baseline | — |
| F | Engine cepat, proposal tetap | 0,000% [0,000; 0,000] |
| B | Empat slot proposal: reversal antrean atau Or-Opt blok 2–3 task dalam VM | 0,241% [−2,643; 3,408] |
| C | Empat slot rantai 2–3 relokasi setelah 24 batch stagnan | 1,237% [−0,550; 3,581] |
| D | Screening tiga skenario estimasi; skor ½ rata-rata + ½ maksimum relatif terhadap incumbent | −1,333% [−3,209; 0,740] |
| E | Ejection chain + robust screening | −0,702% [−1,920; 0,646] |
| G | Proposal diarahkan pada 12 task kritis nominal | Tidak maju: training −7,900% [−25,988; 0,671] terhadap F |
| X | Pertukaran 2-lawan-1 atau rotasi tiga VM | 0,546% [−1,313; 2,631] |
| L | Late Acceptance dengan history 50 batch, setelah seleksi core gagal | Validasi independen −0,978% [−4,243; 1,461] |

B–F dan X dibandingkan dengan A pada seleksi; G memakai training terhadap F, sedangkan L memakai validasi independen terhadap A/F.

C membolehkan langkah antara memburuk secara nominal, tetap menjaga kelengkapan task dan eligibility, lalu membayar hasil rantai lengkap. D memakai skenario stres tetap dengan pengali durasi dijepit [0,35; 2,5]. L memisahkan current yang dapat menerima langkah memburuk dari archive terbaik yang sudah dibayar. Seluruh varian mempertahankan archive first strict rounded best.

### Pemisahan data dan pemilihan

| Tahap | Rancangan | Run |
|---|---|---:|
| Training | 12 workload × satu seed × delapan metode | 96 |
| Seleksi | 12 workload baru × satu seed × tujuh metode | 84 |
| Assessment | 12 workload baru × dua seed × enam metode | 144 |
| Public core | Enam instance × tiga seed × A/F | 36 |
| Sensitivitas estimasi | Dua basis × tiga varian estimasi × A/F | 12 |
| Pilot L | 12 workload baru × satu seed × A/F/L | 36 |
| Konfirmasi L | 12 workload baru × dua seed × A/F/L | 72 |
| Public konfirmasi | Enam instance × tiga seed × A/L | 36 |
| **Total** | | **516** |

Training hanya menentukan apakah G/X maju. Seleksi core mensyaratkan pengurangan fitness geometrik ≥1%, batas bawah interval >0, mayoritas workload menang, dan nol kegagalan. Tidak ada varian yang memenuhi gerbang tersebut. Pilot L kemudian diuji ulang dengan kode dan history tetap; konfirmasi independen memakai gerbang yang sama terhadap A dan F sebelum public dijalankan.

Data custom menyeimbangkan n = 300/600/1.000 × empat keluarga error estimasi, kedua tier, VM hingga 64, serta variasi RAM, MIPS, cost cap, dan deadline global. Assessment menyertakan Weibull dan blok SDSC berbeda dari indeks custom terdahulu yang dapat direkonstruksi. Public digunakan sebagai dashboard berulang. Enam fixture sensitivitas berasal dari dua basis yang actual jobs, VM, deadline, cap, dan normalizer-nya tetap; hanya estimasi diubah.

Perbandingan memasangkan workload dan seed, merata-ratakan log rasio fitness per workload, lalu menghitung pengurangan geometrik. Angka positif berarti fitness lebih rendah. Interval 95% memakai 10.000 bootstrap workload dan bersifat deskriptif; seed dan varian estimasi tidak dihitung sebagai workload independen.

### Temuan yang menentukan

C dan X menjanjikan pada training: pengurangan terhadap F masing-masing 4,873% dan 6,271%. Gain mengecil pada seleksi. Pada assessment, C/F = 0,619% [−0,026; 1,327], D/F = 0,504% [−1,104; 2,437], E/F = 1,016% [−1,015; 3,535], sedangkan B/F = −1,885% [−3,529; −0,519].

F/C/D/E membentuk ablation 2×2. Interaksi chain dan robust pada assessment adalah −0,105% [−1,049; 1,065]; kombinasi belum memperlihatkan sinergi yang konsisten. Efek robust juga berbeda antar keluarga error. Pada konfirmasi L, kelompok error positif merugi 6,318%; workload terburuk merugi 16,696%. Ini mendukung mempertahankan A daripada memilih kandidat dari hasil public saja.

### Lingkungan dan pemeriksaan

Optimizer berjalan serial pada CPython 3.12.16, numpy 2.2.6, scipy 1.15.3, Ryzen 5 7535HS. Mains dan mode performance diperiksa sebelum run dan setiap 0,5 detik selama run. Semua 516 identitas terencana selesai; nol attempt tidak valid lingkungan.

Limit mengikuti instance: FE 5n/20n untuk tight/normal; CPU 15/25/40 detik menurut n≤300/≤700/>700; wall dua kali CPU; memori 512/512/1.024 MB; batch maksimal 256. Run memakai hasil pertama yang valid lingkungan. Source, data, seed, dan protokol dibekukan sebelum masing-masing tahap.

Oracle fast/detail cocok pada seluruh schedule final. CloudSim Plus 8.5.7 memeriksa timing 24 schedule yang dipilih sebelum outcome; objective dihitung dengan komposisi Python resmi. Adapter memakai skala MI/MIPS bersama ×10⁶, menghapus floor 0,01 detik, epsilon 10⁻⁷ detik, dan toleransi timing 10⁻⁴ detik. Kasus tepi lama pada threshold SLA 0,05 detik disimpan dalam laporan historis; tidak muncul sebagai mismatch pada 516 final Round 4.

</details>

<details>
<summary><strong>Round 1–3: perkembangan metode dan pelajaran</strong></summary>

| Putaran | Desain / cakupan | Hasil yang memengaruhi pilihan |
|---|---|---|
| R1 | 2.788 run utama; development, validasi, evaluasi, public, stress, uncertainty | Memetic GA unggul 8,043% terhadap local search pada evaluasi, tetapi kalah 1,783% terhadap queue. Public memetic 58, queue 72. |
| R2 | 414 run utama; training, seleksi, 24 assessment × dua seed, public, kausal | Calibrated queue dipilih pada seleksi. Assessment tambahan: +0,610% [−1,753; 2,647] terhadap queue; public −0,501%. |
| R3 | 277/300 run selesai: 120 training, 84 seleksi, 48 assessment, 25 public | QSNS tanpa kalibrasi dipilih: +2,939% [0,214; 6,227] terhadap calibrated queue pada seleksi; assessment +3,382% [−2,363; 10,304]. |

R3 dihentikan untuk handoff. Sebelas run public dan 12 kausal belum dijalankan; audit paritas/CloudSim akhir seluruh panel R3 belum selesai. Empat public lengkap R3 tidak diagregasikan sebagai nilai enam public.

**GA dan memetic.** R2 membetulkan encoding prioritas menjadi rank relatif yang konsisten dan memisahkan efek encoding dari nominal refinement. Kedua perubahan belum menghasilkan gain konsisten. Pencarian nominal yang lebih panjang juga mengurangi FE berbayar yang sempat digunakan.

**SA dan ILS.** R3 menyamakan initializer, physics, kalibrasi, dan pool dengan parent greedy. Training memilih multiplier suhu 1 dan kick ILS dua langkah. Pada seleksi baru, SA/greedy = −2,815% [−16,755; 5,362] dan ILS/greedy = −5,149% [−19,171; 2,966]. Kasus terburuk SA melewati deadline global; penalty menjelaskan 83,36% selisih fitness kasus tersebut.

**RIOT + SA.** Adaptasi RIOT memakai grouping subqueue, anchor mapping ke VM tetap, dan penyaringan prediksi sebelum melanjutkan greedy/SA. Pada seleksi, RIOT-SA/RIOT-greedy = −3,931% [−18,213; 3,628]; RIOT-SA/SA = 0,004% [−0,734; 0,740]. Kombinasi belum memberi alasan mengganti QSNS.

R1 mencakup MALNS sebagai eksperimen historis. R3–4 dan source utama mengikuti pilihan pengguna untuk tidak memakai ALNS. R2 juga mengulang 153 identitas pasangan setelah masalah deteksi mains diperbaiki; source, input, seed, serta limit tetap, dan pemilihan hasil mengikuti first-valid. Rerun lingkungan tersebut tidak dihitung sebagai holdout baru.

Pelajaran lintas putaran: pisahkan biaya engine dari efek mekanisme, uji kombinasi dengan parent yang setara, periksa penalty dan kualitas awal, lalu konfirmasikan gain pada workload baru. Seluruh hasil per metode, schedule, trace, dan status tahap tersimpan dalam [arsip Round 1–3](evidence/study-records.zip) dan [hasil reanalisis](evidence/results.json).

</details>

<details>
<summary><strong>Rujukan penelitian dan adaptasi</strong></summary>

| Sumber | Pemakaian dalam proyek |
|---|---|
| Beiranvand–Hare–Lucet (2017), [Best Practices for Comparing Optimization Algorithms](https://doi.org/10.1007/s11081-017-9366-1) | Pairing, budget setara, split, dan pelaporan perbandingan |
| Jin–Olhofer–Sendhoff (2002), [Approximate Fitness Functions](https://doi.org/10.1109/TEVC.2002.800884) | Pengelolaan screening surrogate dan evaluasi aktual |
| Glover (1996), [Ejection Chains](https://leeds-faculty.colorado.edu/glover/fred%20pubs/266%20-%20TSP%20-%20Ejection%20Chains%20DAM%201996.pdf) | Rantai relokasi R4; diadaptasi untuk antrean dan eligibility VM |
| Croes (1958), [A Method for Solving Traveling-Salesman Problems](https://doi.org/10.1287/opre.6.6.791) | Inspirasi pembalikan segmen; perhitungan objective mengikuti SOKA |
| Burke–Bykov (2017), [The Late Acceptance Hill-Climbing Heuristic](https://doi.org/10.1016/j.ejor.2016.07.012) | Controller L dengan history 50 batch dan archive terpisah |
| Chen–Menzies (2018), [RIOT](https://doi.org/10.1109/CLOUD.2018.00047) | Grouping/anchor screening R3; inventori VM tetap tanpa DAG/provisioning |
| Kirkpatrick–Gelatt–Vecchi (1983), [Simulated Annealing](https://doi.org/10.1126/science.220.4598.671) | Penerimaan Metropolis R3 dengan adaptasi batch dan resource guard |
| Lourenço–Martin–Stützle, [Iterated Local Search](https://arxiv.org/abs/math/0102188) | Perturbation, local improvement, dan acceptance pada R3 |
| Li dkk. (2026), [Modified ALNS](https://doi.org/10.1016/j.cor.2026.107492); Ropke–Pisinger (2006), [ALNS](https://doi.org/10.1287/trsc.1050.0135); Mecler dkk. (2022), [Iterated Greedy](https://doi.org/10.1016/j.ejor.2021.08.005) | Landasan eksperimen historis R1 |
| Xie dkk. (2025), [Parallel Machine ALNS](https://doi.org/10.1016/j.cor.2025.106976); Zhu dkk. (2025), [Fuzzy Workflow Scheduling](https://doi.org/10.1016/j.asoc.2025.113970) | Ditelaah untuk membandingkan objective dan model masalah |
| Londe dkk. (2025), [Random-Key Genetic Algorithms](https://arxiv.org/html/2506.02120v2) | Konsistensi encoding R2; operator GA proyek memakai tournament/uniform crossover |

Data berasal dari generator sintetik, [GoCJ v1](https://data.mendeley.com/datasets/b7bp6xhrcd/1), dan [SDSC SP2](https://www.cs.huji.ac.il/labs/parallel/workload/l_sdsc_sp2/index.html). Transformasi, indeks record, konfigurasi, dan sumber tambahan tersimpan dalam arsip tiap putaran. PDF tetap tersedia di [Journals](Journals/).

</details>

## Isi handoff dan reproduksi

Konteks lengkap tujuan, metode, hasil, dan kelanjutan Round 1–5 tersedia di [context_full.md](context_full.md).

Root berisi dokumentasi, dua source solver, requirements, kit, Journals, evidence, tools, dan aset Round 4/5. Direktori Round 4/5 serta prompt diizinkan masuk Git; environment dan cache tetap diabaikan. Untuk menjalankan solver, cukup gunakan langkah di atas; untuk meninjau eksperimen, buka arsip berikut secara berurutan:

```bash
python3 -m zipfile -e evidence/study-records.zip .study-archive
python3 -m zipfile -e evidence/round4-study.zip .
python3 -m zipfile -e evidence/round4-confirmation.zip .
```

| Bukti | Lokasi setelah ekstraksi |
|---|---|
| Metode, protokol, source/data freeze, rencana seed | `round4/METHODS.md`, `round4/experiments/`, `round4/confirmation/experiments/` |
| Raw schedule, trace, audit, power, Oracle/CloudSim | `round4/results/`, `round4/confirmation/results/` |
| Tabel perbandingan, komponen objective, sensitivitas | `round4/reports/`, `round4/confirmation/reports/` |
| Kandidat Late Acceptance | `round4/confirmation/FINAL_DELIVERY/candidate.py` |
| Studi Round 1–3 | `.study-archive/` |

[Verifier handoff](tools/verify_handoff.py) memeriksa source, arsip, manifest, dan kelengkapan 516 run tanpa menjalankan ulang optimizer. Rekap terbaru: [konfirmasi](evidence/round4-confirmation-summary.json); rekap tahap core/pilot: [Round 4](evidence/round4-summary.json). Jumlah FE yang tercapai pada rerun dapat berbeda karena guard waktu bergantung pada host.

Codex membantu riset, implementasi, eksperimen, analisis, dan dokumentasi.
