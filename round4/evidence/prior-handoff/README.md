# SOKA — Handoff Round 1–3

Laporan ini menjelaskan solver yang digunakan, hasil tiga putaran, dan cara melanjutkan pekerjaan dari berkas yang tersedia.

## Berkas utama

| Keperluan | Berkas / isian |
|---|---|
| Source untuk pengiriman | **[solver.py](solver.py)** — 9.176 byte, memakai `soka_sdk` |
| Nama algoritma | **Queue Search dengan Penyaringan Nominal** |
| Kategori | **Heuristic** |
| Cadangan | [fallback_solver.py](fallback_solver.py) — queue dengan kalibrasi skalar |
| Lingkungan | Python 3.12+, [requirements.txt](requirements.txt), [soka-kit](soka-kit/) |
| Hasil dan sumber lengkap | [evidence/results.json](evidence/results.json), [arsip studi](evidence/study-records.zip) |
| Referensi PDF | [Journals](Journals/) |

SHA-256 solver utama:

```text
8bc70821c3e4c2cae5c7aaade772e64e855c4c1b3d9148edb5fca46564087133
```

Solver utama mempertahankan **queue search historis**. Setting aktifnya: pool 16, tiga kandidat nominal terbaik + satu kandidat acak, penerimaan hanya pada perbaikan fitness aktual rounded, kalibrasi nonaktif. SA, ILS, RIOT, dan ALNS tidak aktif dalam berkas ini.

Pada seleksi Round 3, metode ini lebih baik **2,939% [0,214%;6,227%]** daripada queue terkalibrasi, dengan 9 menang / 3 kalah pada 12 workload. Challenger baru tidak melewati kriteria penggantian. Cadangan mempunyai SHA-256 `9e2b8c9c9c625281b588661336924e9a7aa74248e1e3073667e5487e3e96f854`.

## Menjalankan solver

```bash
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
python3 tools/verify_handoff.py

PYTHONDONTWRITEBYTECODE=1 .venv/bin/python soka-kit/judge.py run solver.py \
  --sdk soka-kit/soka_sdk.py --instance soka-kit/instances/P-G-T.json --seed 99001
```

Ganti path instance untuk kasus lain; ganti nama solver untuk menguji cadangan. Judge mengambil batas asli dari instance. Solver menulis log JSON ke stderr; stdout dipakai protokol SDK.

| Pilihan Test | Keluarga | Task / VM | Tier | FE | CPU / wall / memori |
|---|---|---:|---|---:|---|
| P-G-N | GoCJ | 600/40 | normal | 12.000 | 25s/50s/512MB |
| P-G-T | GoCJ | 300/20 | ketat | 1.500 | 15s/30s/512MB |
| P-R-N | SYN | 800/52 | normal | 16.000 | 40s/80s/1.024MB |
| P-R-T | SYN | 500/32 | ketat | 2.500 | 25s/50s/512MB |
| P-S-N | SDSC | 600/40 | normal | 12.000 | 25s/50s/512MB |
| P-S-T | SDSC | 300/20 | ketat | 1.500 | 15s/30s/512MB |

Formulir pengiriman memakai satu source `.py` maksimal 1 MB. **Test** menjalankan satu public dengan satu seed dan menampilkan stderr. **Graded** memakai seluruh hidden instance, tiga seed per instance. Periksa nama/kode terhadap aturan top10 saat pengiriman: nama sama atau kemiripan≥60% dapat ditolak, dengan pengecualian graded kelompok yang lebih awal.

## Hasil utama

Persentase positif berarti fitness lebih rendah daripada pembanding. Interval95% adalah bootstrap workload deskriptif; M/S/K berarti menang/seri/kalah per workload.

| Panel | Metode / pembanding | Basis | Pengurangan [interval] | M/S/K |
|---|---|---|---|---|
| R1 evaluasi | memetic_ga / control_local_search | 96 | 8,043% [5,620; 10,663] | 71/0/25 |
| R1 evaluasi | memetic_ga / ga_control | 96 | 0,682% [-0,190; 1,533] | 50/0/46 |
| R1 evaluasi | memetic_ga / queue_search | 96 | -1,783% [-3,082; -0,469] | 33/0/63 |
| R1 public | memetic_ga / control_local_search | 6 | -2,074% [-3,895; -0,669] | 1/0/5 |
| R2 assessment tambahan | calibrated_queue / control_local_search | 24 | 15,449% [9,462; 22,156] | 23/0/1 |
| R2 assessment tambahan | calibrated_queue / queue_search | 24 | 0,610% [-1,753; 2,647] | 14/0/10 |
| R2 public tambahan | calibrated_queue / queue_search | 6 | -0,501% [-2,521; 1,156] | 3/0/3 |
| R3 seleksi | historical_queue / historical_calibrated | 12 | 2,939% [0,214; 6,227] | 9/0/3 |
| R3 assessment | historical_queue / historical_calibrated | 12 | 3,382% [-2,363; 10,304] | 8/0/4 |
| R3 seleksi | sa_base / matched_greedy | 12 | -2,815% [-16,755; 5,362] | 8/0/4 |
| R3 seleksi | ils_two / matched_greedy | 12 | -5,149% [-19,171; 2,966] | 2/2/8 |
| R3 seleksi | riot_sa / riot_greedy | 12 | -3,931% [-18,213; 3,628] | 8/0/4 |
| R3 seleksi | riot_sa / sa_base | 12 | 0,004% [-0,734; 0,740] | 5/2/5 |

**Keputusan:** R1 memilih memetic GA pada development; hasil akhir kemudian lebih mendukung queue. R2 memilih calibrated queue pada seleksi baru; gain kalibrasi terhadap queue pada assessment masih tidak pasti. R3 memilih queue tanpa kalibrasi pada seleksi baru, lalu mempertahankannya setelah assessment. Hasil sesudah seleksi tidak mengubah pilihan historis.

**BKS belum tercapai.** R1 dan R2 memiliki panel public lengkap. R3 dihentikan saat pengalihan ke handoff:277 dari 300 run pembanding tersimpan, terdiri dari120 training, 84 seleksi, 48 assessment, 25 public. Sebelas run public dan 12 kausal belum selesai; validasi akhir CloudSim/paritas seluruh panel R3 belum dijalankan. Status rinci dan identitas sisa ada pada `round3/results/handoff-stop.json` dalam arsip.

### Public: metode terpilih setiap putaran

Semua baris terukur memakai tiga seed. Gap=`(median−BKS)/BKS`; reduksi perlu=`(median−BKS)/median`. Hit ditulis exact/rounded. P-S-N/P-S-T solver utama R3 belum tersedia; satu run cadangan P-S-N tersimpan terpisah.

| Metode | Public | BKS | Median | Best | Worst | Gap | Reduksi perlu | Hit |
|---|---|---|---|---|---|---|---|---|
| R1 memetic | P-G-N | 1,095188 | 1,234462 | 1,223241 | 1,243033 | 12,72% | 11,28% | 0/0 |
| R1 memetic | P-G-T | 1,069306 | 1,192450 | 1,184845 | 1,198156 | 11,52% | 10,33% | 0/0 |
| R1 memetic | P-R-N | 0,880841 | 1,030375 | 1,014653 | 1,032282 | 16,98% | 14,51% | 0/0 |
| R1 memetic | P-R-T | 1,402830 | 1,682842 | 1,660461 | 1,690648 | 19,96% | 16,64% | 0/0 |
| R1 memetic | P-S-N | 1,431143 | 1,632897 | 1,624799 | 1,684486 | 14,10% | 12,36% | 0/0 |
| R1 memetic | P-S-T | 1,429490 | 1,607619 | 1,581389 | 1,609521 | 12,46% | 11,08% | 0/0 |
| R2 calibrated | P-G-N | 1,095188 | 1,183486 | 1,170048 | 1,192499 | 8,06% | 7,46% | 0/0 |
| R2 calibrated | P-G-T | 1,069306 | 1,176431 | 1,165378 | 1,180999 | 10,02% | 9,11% | 0/0 |
| R2 calibrated | P-R-N | 0,880841 | 0,950221 | 0,938547 | 0,953007 | 7,88% | 7,30% | 0/0 |
| R2 calibrated | P-R-T | 1,402830 | 1,553420 | 1,552369 | 1,555463 | 10,73% | 9,69% | 0/0 |
| R2 calibrated | P-S-N | 1,431143 | 1,608310 | 1,603338 | 1,618239 | 12,38% | 11,02% | 0/0 |
| R2 calibrated | P-S-T | 1,429490 | 1,527842 | 1,526433 | 1,553390 | 6,88% | 6,44% | 0/0 |
| R3 queue | P-G-N | 1,095188 | 1,204468 | 1,194496 | 1,210427 | 9,98% | 9,07% | 0/0 |
| R3 queue | P-G-T | 1,069306 | 1,166403 | 1,161103 | 1,169483 | 9,08% | 8,32% | 0/0 |
| R3 queue | P-R-N | 0,880841 | 0,942673 | 0,936133 | 0,977141 | 7,02% | 6,56% | 0/0 |
| R3 queue | P-R-T | 1,402830 | 1,553407 | 1,529458 | 1,584077 | 10,73% | 9,69% | 0/0 |
| R3 queue | P-S-N | 1,431143 | belum diuji | — | — | — | — | — |
| R3 queue | P-S-T | 1,429490 | belum diuji | — | — | — | — | — |

Rubrik lokal enam public: R1 memetic58, SDK64, GA60, queue72, calibrated73. R2 view tambahan: calibrated71, queue72, SDK62. R3 baru mempunyai empat public lengkap untuk solver utama; agregatnya tidak dibandingkan sebagai nilai enam public.

### Sumber daya dan kualitas awal

| Panel | Metode | Run | FE% mean | CPU anak s | Wall s | Peak RSS KiB |
|---|---|---|---|---|---|---|
| R1-evaluation | memetic_ga | 96 | 72,7 | 1,36 | 6,46 | — |
| R1-evaluation | queue_search | 96 | 73,3 | 1,18 | 6,47 | — |
| R2-supplemented-assessment | calibrated_queue | 48 | 88,4 | 4,69 | 29,64 | 41300 |
| R2-supplemented-assessment | queue_search | 48 | 88,5 | 4,68 | 29,61 | 41292 |
| R3-selection | matched_greedy | 12 | 84,8 | 5,32 | 32,55 | 38500 |
| R3-selection | sa_base | 12 | 84,5 | 5,40 | 32,58 | 38512 |
| R3-selection | riot_sa | 12 | 84,6 | 5,43 | 32,56 | 38352 |
| R3-assessment | historical_queue | 24 | 83,8 | 5,42 | 32,84 | 39196 |
| R3-assessment | historical_calibrated | 24 | 83,7 | 5,44 | 32,84 | 38604 |

Pada assessment R3, queue mengurangi fitness terhadap cadangan sebesar8,882% pada10%FE,6,700% pada25%FE,4,180% pada50%FE, dan3,382% pada final. Kedua metode benar-benar mencapai checkpoint pada24/24,24/24,20/24 pasangan; sisanya memakai padding terminasi judge. Statistik semua metode/panel tersedia pada hasil reanalisis.

## Cara kerja dan objective

Setiap task independen, tiba pada waktu nol, non-preemptive, dan memakai satu core. Output adalah assignment VM dan prioritas; prioritas kecil didahulukan, tie memakai ID task. VM dua-core menempatkan task berikut pada core paling awal kosong, tie indeks core. RAM adalah eligibility task terhadap VM, bukan penjumlahan RAM task simultan.

```text
F = 0,35 M/M_LB + 0,25 C/C_LB + 0,10 DI + 0,30 SLA + 3 penalty
SLA = mean(tardiness positif)/M_LB + porsi keterlambatan >0,05s
penalty = excess makespan/deadline global + excess biaya/cost cap
          [hanya untuk batas yang tersedia]
```

M dalam detik; C adalah jumlah waktu eksekusi task×tarif VM, bukan uptime VM. Beban VM adalah total eksekusi/core; DI=(beban terbesar−terkecil)/rata-rata, termasuk VM kosong. Tardiness tetap menghitung setiap selisih positif. Normalizer berasal dari estimasi. Enam public memakai bobot di atas, response0, cost/global cap null; fixture custom menguji cap dan deadline global. SDK umum juga mendukung bobot response time.

| VM | Core | MIPS/core | RAM MB | Tarif/task-detik |
|---|---:|---:|---:|---:|
| SMALL | 1 | 500 | 1.024 | 0,02 |
| MEDIUM | 1 | 1.000 | 2.048 | 0,05 |
| LARGE | 2 | 1.000 | 4.096 | 0,12 |
| XLARGE | 2 | 2.000 | 8.192 | 0,30 |

Proporsi standar40/30/20/10%, pembulatan largest remainder. Limits umum: FE5n/20n; CPU15/25/40s menurut n≤300/≤700/>700; wall2×CPU; memori512/512/1.024MB; batch maksimum256. Sumber: [instance](soka-kit/soka/instance.py), [VM](soka-kit/soka/vmconfig.py), [oracle](soka-kit/soka/oracle.py).

### Loop solver utama

```text
bayar EDD-MCT eligible → arsip best
coba konstruktor objective-aware order EDD/LPT/SPT dalam kuota awal
selama FE dan resource tersisa:
    buat16 perturbasi antrean dari best; buang duplikat canonical
    pilih3 fitness nominal terbaik +1 nonwinner acak
    bayar hingga4 kandidat; terima strict rounded actual improvement
return arsip best yang sudah dibayar
```

Perturbasi mencakup relokasi, swap antar-VM, insertion/swap dalam antrean; eligibility dijaga. Setengah sumber task dipilih seragam, setengah berbobot completion VM. Model menghitung ulang satu/dua antrean berubah dan memindai summary VM; cache per VM dibersihkan pada512 entri. Canonical hash menyertakan batas antrean. Guard memakai maksimum CPU proses dan wall yang dikonversi ke satuan CPU, lalu berhenti pada85% limit; konstruktor dibatasi20% dari guard tersebut. Lima puluh pool kosong berturut-turut menghentikan pencarian.

Cadangan memfit satu pengali durasi pada[0,1;5] dengan28 bisection dari scalar FE awal yang sudah dibayar. Fit tidak memerlukan FE tambahan. Fungsi kalibrasi tetap ada di source utama tetapi dinonaktifkan. `nominal_calls` mencatat model aktif, tidak seluruh model sementara kalibrasi.

Q menginterpolasikan median fitness terhadap anchor random10/heuristic50/GA80/BKS100; S memakai CV antar-seed (≤0,5%→100,≥5%→0); E merata-ratakan Q pada10/25/50%FE; K memakai violation=SLA+3penalty terhadap anchor kepatuhan. Nilai akhir=round(0,60Q+0,10S+0,15E+0,15K), dibatasi1–100. BKS adalah referensi best-known, bukan sertifikat optimum. [Rumus penilaian](soka-kit/soka/scoring.py).

## Rincian metode dan eksperimen

<details>
<summary><strong>Inventaris seluruh implementasi dan setting</strong></summary>

Jalur pada tabel berada di dalam arsip. Hash lengkap dan ukuran sumber tercatat pada `algorithms` di [results.json](evidence/results.json).

| Implementasi/configuration | Sumber historis | Loop, model, FE, dan status nyata |
|---|---|---|
| SDK EDD-MCT | `solvers/control_edd_mct.py`; byte sama dengan contoh kit | EDD + minimum estimated completion pada VM eligible; nol FE; kontrol heuristic R1, bukan kontrol utama yang adil untuk biaya FE |
| SDK local search | `solvers/control_local_search.py`, disalin di R2 | EDD-MCT; pool nominal 60, empat kandidat teratas dibayar; perbaikan aktual; unchanged control R1/R2. Tidak dijalankan sebagai pembanding R3 |
| MALNS tanpa RVND, direct | `solvers/malns_no_rvnd_direct.py` | EDD berbayar; destroy/repair adaptif Li; SA aktual; satu kandidat langsung dibayar. Diuji R1; tidak terpilih |
| MALNS dengan RVND, direct | `solvers/malns_rvnd_direct.py` | Sama, ditambah descent nominal empat neighborhood sebelum pembayaran; diuji R1 termasuk stress |
| MALNS tanpa RVND, screen | `solvers/malns_no_rvnd_screen.py` | Pool 4, pemilihan nominal satu kandidat untuk FE; tanpa RVND; diuji R1 |
| MALNS dengan RVND, screen | `solvers/malns_rvnd_screen.py` | RVND pada setiap kandidat pool sebelum screening; diuji R1; tidak terpilih. ALNS hanya riwayat R1, dilarang pada R3 dan tidak dikirim |
| Conventional GA | `solvers/ga_control.py`; salinan R2 | Populasi ≤48, tournament 3, uniform crossover assignment/prio, mutasi eligible, seleksi elitist; dibayar batch ≤16. Diuji R1/R2; **bukan GA dosen dan bukan BRKGA** |
| Memetic GA | `solvers/memetic_ga.py`, alias `solvers/selected.py`; salinan R2 | GA tadi + peluang 25% menjalankan 12 percobaan perbaikan nominal; re-encoding rank absolut pada hasil refinement. Terpilih R1, diuji ulang R2, tidak menjadi final terbaru |
| Corrected GA / corrected memetic | `round2/solvers/corrected_ga.py`, `corrected_memetic.py` | Semua jalur encode memakai `(rank+0,5)/panjang_antrean`; operator GA tetap tournament/uniform. Dua sel lain uji encoding×refinement R2; tidak maju seleksi |
| Queue search | `solvers/queue_search.py`; `round2/solvers/queue_search.py`; `round3/solvers/historical_queue.py` | Model nominal antrean inkremental, EDD dan konstruktor EDD/LPT/SPT berbayar, pool 16, top3+acak1, penerimaan strict actual improvement, cache canonical. Diuji R1–3; metode historis terpilih R3 |
| Calibrated queue | `solvers/calibrated_queue.py`; R2 dengan nama sama; R3 `historical_calibrated.py` | Queue yang sama + fit satu skala dari FE awal, interval [0,1;5], 28 bisection, tanpa FE tambahan. Diuji R1–3, terpilih R2, cadangan R3 |
| Fast greedy | `round2/solvers/fast_greedy.py` | Queue nominal dengan incremental aggregate/owner cache, uncalibrated; penerimaan greedy, top3+acak1; diuji training/seleksi R2, tidak dipilih |
| Queue SA / Queue ILS R2 | `round2/solvers/queue_sa.py`, `queue_ils.py` | Engine fast bersama tanpa kalibrasi. SA satu current + archive, best dari batch berbayar; ILS kick4/polish12 sesudah 24 batch stagnan. Keduanya diuji training; SA maju seleksi, ILS berhenti |
| Matched calibrated greedy R3 | `round3/solvers/matched_greedy.py` | Physics/State/moves/constructors historis, kalibrasi aktif, pool 16/top3+acak1, acceptance greedy, archive eksplisit dan telemetry. Parent yang disamakan untuk isolasi controller |
| SA half/base/double R3 | `round3/solvers/sa_half.py`, `sa_base.py`, `sa_double.py` | Parent matched; pengali T0 0,5/1/2; RNG controller terpisah. Semua diuji pada 6 basis awal, base maju ke 12 training dan 12 seleksi |
| ILS two/base/eight R3 | `round3/solvers/ils_two.py`, `ils_base.py`, `ils_eight.py` | Parent matched; kick2/4/8; trigger24, polish12, outer acceptance berbayar. Semua diuji 6 awal, kick2 maju; tidak terpilih |
| RIOT-inspired greedy / RIOT-inspired SA R3 | `round3/solvers/riot_greedy.py`, `riot_sa.py` | Pengelompokan subqueue dan interpolasi anchor berbayar untuk seeding, lalu greedy atau SA base yang sama. Keduanya diuji 12 training/seleksi; tidak terpilih |
| Greedy pool8 / SA pool8 R3 | `round3/solvers/greedy_pool8.py`, `sa_pool8.py` | Satu perubahan pool 16→8; top3+acak1 tetap. Cabang kontingensi benar-benar diaktifkan pada 6 training yang sama; tidak lolos margin kemajuan 0,5% |
| Ekspor final dan cadangan | `round3/FINAL_DELIVERY/{solver,fallback_solver}.py`, disalin ke root saat handoff | Hanya dictionary CONFIG historis yang tidak dipakai dihapus. Paritas FE/feedback dan source identity diperiksa. Hash ekspor berbeda dari sumber lama, bukan bukti algoritma berbeda |



Tuning R1 menguji empat konfigurasi MALNS (removal0,1/0,03; pool4/1; move48/96; posisi8/12), serta queue(pool 16/32/60 dengan eksplorasi, pool32 tanpa eksplorasi) pada12 development×seed101. Terpilih `tune_malns_1` dan `tune_queue_0`. `profile_full.py` membandingkan enumerasi dengan bounded pada enam development; `malns_core.py` adalah template. `selected.py` adalah alias memetic, bukan metode tambahan.

</details>

<details>
<summary><strong>Desain, data, lingkungan, dan cara menghitung perbandingan</strong></summary>

| Putaran | Pembagian dan run utama | Pemilihan/budget |
|---|---|---|
| R1 |24 development×2seed;48 validasi×2;96 evaluasi×1;6 public×3;48 stress dan160 uncertainty; total2.788 | Memetic dipilih development. Jendela aktif6,28jam setelah izin tambahan; jeda25,83menit dikecualikan |
| R2 |12 training×1;12 seleksi×1;24 assessment×2;6 public×3;4 basis kausal×3varian×1; total414 | Calibrated dipilih seleksi. Awal300menit, izin tambahan100; audit385,69menit |
| R3 |120 training setting bertingkat;84 seleksi;48 assessment;25/36 public;0/12 kausal; total277 tersimpan | Queue dipilih seleksi. Mulai4Des12:47:07WIB, freeze15:29:07WIB; dihentikan untuk handoff |

Seed optimizer R1:101/102, evaluasi301, public201/202/203. R2:4101 training,5101 seleksi,6101/6102 assessment,7101/2/3 public,8101 kausal. R3:94001 training,95001 seleksi,96001/2 assessment,97001/2/3 public;98001 kausal hanya direncanakan. Pemilihan R2/R3 mensyaratkan challenger≥1% lebih baik terhadap kontrol historis terkuat, mayoritas basis menang, nol kegagalan; R3 memperjelas dukungan interval sebelum seleksi. Final/public tidak dipakai memilih ulang.

Pasangkan path/seed/tier, rata-ratakan log(fitness metode/kontrol) dalam basis lalu antar-basis; improvement=100×(1−exp(mean log ratio)). Bootstrap10.000 basis, seed20261203(R1)/2026120303(R2/R3). Interval eksploratif tanpa koreksi banyak perbandingan. Seed, tier, alias, pengulangan daya, dan tiga varian kausal bukan workload dasar baru. Principal comparisons dihitung ulang dari JSONL. Detail author-repository/persiapan mengikuti catatan studi terdahulu; hidden data dan kode GA dosen tidak tersedia.

**Data.** R1 memakai lognormal/uniform/Pareto/mixed serta24 GoCJ/SDSC raw-derived. Pool GoCJ1.000; SDSC54.034 record runtime>0, MI=runtime×1.000; filter kursus43.087 berbeda. Arrival/prosesor SWF tidak diimpor. [GoCJ v1](https://data.mendeley.com/datasets/b7bp6xhrcd/1) adalah generated Google-like; [SDSC SP2](https://www.cs.huji.ac.il/labs/parallel/workload/l_sdsc_sp2/index.html) adalah sumber trace. Hash, record selection, fixture dan transformasi tersedia dalam arsip.

R1 mempunyai190 input unik; stress memakai ulang empat basis evaluasi pada dua tier limit resmi. Custom utama memakai CPU1,5/3/5s, wall3×CPU+3. Sebelum evaluasi, seed dikurangi seragam menjadi satu untuk menjaga cakupan. Faktor n/tier/bias/cap/jitter terkait index. Uncertainty16fixture Pareto memakai β±0,2/±0,4, bias0,8/1,8, sigma0,5; generator/error menggunakan seed sama dan jobs diregenerasi, sehingga bukan intervensi estimates pada basis tetap.

R2/R3 memakai stream RNG terpisah (master2026120302/2026120403), limits resmi, variasi RAM/VM/cap/deadline/MIPS/error. R2 kausal mempertahankan jobs/VM/deadline/cap/bounds saat estimates berubah. R3 assessment menyisihkan Weibull dan dua blok SDSC belum dipakai custom R1/R2; overlap record public tidak diketahui. R3 causal direncanakan pada dua basis×β−0,35/0/+0,35, belum dijalankan. Metadata geometry diperbaiki sebelum quality run lalu dibekukan.

Marginal seimbang bukan fully factorial: seluruh training error positif R3 berada pada n600, dan beberapa error assessment terkonsentrasi tier. Public telah dikonsumsi lintas putaran. Slope/korelasi dihitung dari log(length) vs log(estimate/actual); β input bukan slope tercapai. Contoh R1β−0,4 mencapai slope−0,31496/korelasi−0,41827. Normalizer estimates bukan sertifikat lower bound fitness aktual.

**Lingkungan.** CPython 3.12.16, numpy 2.2.6, scipy 1.15.3; Fedora 44 / kernel 7.3.4, Ryzen 5 7535HS / 12 logical CPU, MemTotal25.679.492KiB(24,49GiB), Temurin 25.0.3. Pengguna menyebut ThinkBook14G7ARP/28GB; angka RAM terukur dipakai laporan. Python sistem3.14.10/matplotlib untuk laporan terpisah. Solver serial, thread numerik1, cache dalam proses; Java hanya checker schedule tetap. Core/VM cloud memengaruhi fitness langsung; kecepatan/power host memengaruhi jumlah FE sebelum guard. CPU anak tidak mencakup seluruh evaluator di parent. RSS R1 tidak dicatat.

**Koreksi daya R2.** Pola `AC*` melewatkan ADP1 Mains. Sesudah periode battery/balanced ditemukan,153 identitas pasangan diulang dengan source/input/seed/limits tetap;154 attempt, satu tidak valid lingkungan. First-valid dipilih tanpa melihat fitness. Sampling0,5s menghasilkan10.626 pembacaan, gap maksimum0,519s. View controlled:126assessment(21basis)+27public(3instance). View supplemented mengganti pairing terdampak dan mempertahankan45 baris asli(18assessment+27public) dengan sampling sekitar satu menit. Pengulangan bukan holdout baru. R3 memakai tiga pembacaan/1s sebelum start dan0,5s selama run, batas gap2s. Subinterval tak teramati dan bias lingkungan tidak dikoreksi oleh bootstrap.

**Rekonsiliasi.** Enam baris development R1 memakai source lama dan digantikan, sehingga486raw→480selection; bukan eksklusi berdasar fitness. Pilot42 mencatat duaTLE; startup satuINVALID; tuning108 dan profil12 di luar2.788 utama. R3 import postprocessing pernah mengarah ke modul R1;12 run cabang sudah valid, diperbaiki tanpa rerun optimizer. Semua277 run utama R3 tersimpan berstatusOK; satu pekerjaan in-flight dihentikan dan tidak mempunyai rekaman selesai. Pengukuran overhead dan validasi lengkap yang dijadwalkan setelah campaign R3 belum dilaksanakan.

</details>

<details>
<summary><strong>Ablation, SA/ILS/RIOT, dan diagnosis kekalahan</strong></summary>

**GA/memetic.** Populasi≤48, tournament3, uniform crossover, batch≤16; memetic menambah peluang25%×12 nominal perturbation. Encoding lama mencampur deadline, random[0,n], dan rank absolut. Corrected memakai(rank+0,5)/panjang queue pada semua jalur. Ini GA biasa, bukan BRKGA. Desain2×2 R2 menghasilkan gain encoding+0,079%[−2,571;3,451] tanpa refinement,−0,275%[−3,079;2,889] dengan refinement; gain refinement−0,175% pada encoding lama dan−0,529% pada corrected, keduanya interval melintasi nol. Koreksi representasi tidak membuktikan hybrid synergy.

**SA.** R3 memakai physics/kalibrasi/initializer/pool matched. Archive mengamati setiap kandidat berbayar; current hanya mempertimbangkan actual terbaik dari batch. Aktivasi≥64FE; T0 sekali dari upper median selisih positif yang tersedia(sampai64)/log2, floor abs(current)×10⁻⁴, multiplier0,5/1/2. T=T0×0,02^max(fraksiFE,fraksiresource), dijepit sampai1; δ≤0 diterima, selain itu exp(−δ/T). RNG controller terpisah. Proposal tersaring/asimetris ini adalah adaptasi batched SA. Daftar selisih telemetry dapat terus terisi setelah T0 ditetapkan; jumlah saat aktivasi tidak dicatat, sehingga median daftar akhir tidak selalu merekonstruksi T0.

**ILS.** Setelah24 batch tanpa kemajuan archive, mulai dari archive, kick2/4/8 perturbasi, hingga12 nominal improvement attempts. State luar dibayar sebelum diterima sebagai current meskipun lebih buruk; archive tetap strict best. Nominal polish terpotong bukan local optimum. R2 SA/ILS memakai fast engine tanpa kalibrasi; R3 parent matched mengontrol perbedaan itu.

**RIOT-inspired.** Pecah subqueue(peluang0,2/maksimal12task), pilih≤8 kelompok movable, mapping ke VM tetap eligible. Anchor awal sudah dibayar; hingga7 anchor baru(murah/cepat/5acak),64 mapping prediksi, lalu top3+acak1 dibayar; maksimal11FE baru, guard tambahan15%. Prediksi memakai anchor dekat/jauh dan kuadrat rasio jarakL1 pada rankVM tarif/MIPS/indeks. Sesudahnya greedy atau SA yang sama. FE tahap RIOT ikut aktivasi/cooling SA. Ini adaptasi fixed-inventory tanpa DAG/provisioning paper.

Training R3 memilih suhu1 dan kick2. SA terhadap matched greedy+1,007%[−3,350;4,462], ILS+1,016%[−0,366;2,803]; hasil seleksi baru pada tabel utama tidak mendukung penggantian. Cabang pool 16→8 diuji enam training: greedy−0,459%,SA+0,176%, keduanya tidak mencapai margin0,5%; sekitar656s aktif termasuk allowance implementasi, batas900s. Singleton/calibration fallback/phased policy tidak diaktifkan.

**Trace nyata.** `sa_base/r3-selection-000/95001`: nominal awal23,74944, paid2,563; fitα0,19138194. Batch pertama nominal1,01794/1,01794/1,01794/1,02620 menghasilkan actual1,155/1,155/1,154/1,155. FE8 archive1,154. FE160 current0,5431→0,5441 diterima padaT0,00893468 sementara archive0,5431. Akhir1.500FE,wall5,474s,archive0,365. Total66run SA/RIOT-SA unik mencatat2.550 uphill; satuRIOT-SA nol uphill karena empat proposal memburuk setelah aktivasi semuanya ditolak.

**Regresi penting.** Pada r3-selection-008(n300/m32,normal), SA1,220489 vs matched greedy0,634625(92,32% lebih buruk). Makespan312,318 vs233,147 melewati deadline global268,594; penalty0,162788 vs0. Suku3×penalty0,488364 menjelaskan83,36% gap secara aritmetika, meskipun biaya/DI/SLA SA lebih baik. Archive valid pada jalurnya sendiri; tidak menjamin menemukan solusi jalur greedy. File diagnosis lengkap ada di arsip. Kekalahan konfigurasi ini tidak menyimpulkan seluruh keluarga SA/ILS buruk.

**Biaya komputasi.** Matriks nominal O(nm); satu move dapat memindai task/antrean, recompute satu/dua queue, scan m summary dan hash O(n), bukan O(1). Oracle/decoder mengurutkan O(nlogn) lalu dispatch; serialisasi batchO(batch×n). Konstruktor mencoba banyak VM dengan recomputation, sehingga dapat melampaui O(nm). MALNS/RVND menghabiskan CPU untuk nominal search: evaluasi R1 RVNDscreen9,33%FE vs queue73,33%; tambahan mekanisme belum membayar kompleksitasnya dengan gain yang konsisten.

</details>

<details>
<summary><strong>Sumber penelitian dan adaptasinya</strong></summary>

| Sumber | Dipakai untuk / perbedaan SOKA |
|---|---|
| Li,Wang,Xie,Xu,Chen(2026), *A modified adaptive large neighborhood search algorithm for solving network-shared manufacturing resource scheduling*, COR192,107492; [DOI](https://doi.org/10.1016/j.cor.2026.107492) | MALNS R1:destroy/repair,learning automata,RVND,SA. EDD mengganti initial source; objective penuh SOKA mengganti makespan/hard-cost. Setup/outage/periode dan final overwrite dihapus; beberapa operator degenerat. RVND sudah ada dalam paper |
| Xie,Li,Chen,Xiao,Zhou(2025), *An adaptive large neighborhood search for unrelated parallel machine scheduling with setup times and delivery times*, COR177,106976; [DOI](https://doi.org/10.1016/j.cor.2025.106976) | Ditelaah; tidak dibuat port. Neighborhood reset/objective berbeda dari Li; data penulis tidak menjadi reproduksi optimizer |
| Zhu,Liu,Sun,Huang(2025), *Deadline-constrained and bi-objective workflow scheduling with fuzziness in cloud computing systems*, ASOC185,113970; [DOI](https://doi.org/10.1016/j.asoc.2025.113970) | SAVNS fuzzy/Pareto/DAG/provisioning, ditelaah; tidak direproduksi pada scalar SOKA |
| Chen–Menzies(2018), *RIOT: a Stochastic-based Method for Workflow Scheduling in the Cloud*, konferensi IEEE CLOUD; [DOI](https://doi.org/10.1109/CLOUD.2018.00047), [preprintv2](https://arxiv.org/pdf/1708.08127v2) | R3 mengadaptasi grouping/anchor screening ke subqueue dan VM tetap; bukan exact workflow reproduction |
| Kirkpatrick–Gelatt–Vecchi(1983), *Optimization by Simulated Annealing*, Science; [DOI](https://doi.org/10.1126/science.220.4598.671) | Metropolis acceptance; batch, suhu/resource dan neighborhood ditentukan studi |
| Lourenço–Martin–Stützle, *Iterated Local Search*, preprint2001/bab2003; [full text](https://arxiv.org/abs/math/0102188), [DOI bab](https://doi.org/10.1007/0-306-48056-5_11) | Pemisahan perturbation/local improvement/acceptance; bounded SOKA adaptation |
| Londe,Pessoa,Andrade,Gonçalves,Resende(2025), *Random-key genetic algorithms: Principles and applications*, bab/preprint; [v2](https://arxiv.org/html/2506.02120v2), [DOI](https://doi.org/10.1007/978-3-319-07153-4_30-2) | Encoding konsisten R2; tournament/uniform GA tetap berbeda dari BRKGA |
| Jin–Olhofer–Sendhoff(2002), *A Framework for Evolutionary Optimization With Approximate Fitness Functions*, IEEE TEC; [DOI](https://doi.org/10.1109/TEVC.2002.800884), [manuscript](https://www.honda-ri.de/pubs/pdf/1116.pdf) | Model management, risiko false surrogate optimum; tidak mereproduksi neural model |
| Beiranvand–Hare–Lucet(2017), *Best Practices for Comparing Optimization Algorithms*, Optimization and Engineering; [DOI](https://doi.org/10.1007/s11081-017-9366-1), [preprint](https://arxiv.org/abs/1709.08242) | Pairing,budget,split,reporting; bukan jaminan superiority |
| Ropke–Pisinger(2006), *An Adaptive Large Neighborhood Search Heuristic for the Pickup and Delivery Problem with Time Windows*, Transportation Science; [DOI](https://doi.org/10.1287/trsc.1050.0135) | Antecedent ALNS R1 |
| Mecler–Abu-Marrul–Martinelli–Hoff(2022), *Iterated Greedy Algorithms for a Complex Parallel Machine Scheduling Problem*, EJOR; [DOI](https://doi.org/10.1016/j.ejor.2021.08.005), [preprint2021](https://arxiv.org/abs/2102.06007) | Antecedent IG/RVND; berbeda objective/physics |

Ben-Ameur2004([DOI](https://doi.org/10.1023/B:COAP.0000044187.23143.bd)) hanya konteks suhu awal; full text belum diperoleh, prosedur tidak direproduksi. irace2016([DOI](https://doi.org/10.1016/j.orp.2016.09.002)) dan *Overtuning in Hyperparameter Optimization*, AutoML2025([paper](https://proceedings.mlr.press/v293/schneider25a.html)) menjadi konteks konfigurasi; racing studi adalah implementasi custom. GoCJ: Hussain–Aleem2018,*Data*3(4),38,[DOI](https://doi.org/10.3390/data3040038).

PDF Li/Xie/Zhu dan bahan lain tersedia di Journals. Versi/URL/hash unduhan tambahan berada pada `round2/research/downloads.json` dan `round3/research/sources.json` dalam arsip. Original-domain exact reproduction dan deployment industri bukan hasil studi ini.

</details>

## Verifikasi dan organisasi berkas

| Pemeriksaan | Status saat handoff |
|---|---|
| Solver utama/cadangan exact-file | Empat CLI asli lulus:masing-masing tight dan n1.000/m64 normal |
| Tes R3 |14 lulus; physics,moves,archive,rounding,termination,export/import,power controls |
| R1 |2.788 schedule fast/detail;66 CloudSim timing checks |
| R2 |Audit46 gate lulus;12+12 CloudSim checks;paritas view tambahan198 schedule |
| R3 panel akhir |Assessment48/48;public25/36;kausal0/12;full parity/CloudSim/global audit belum dijalankan |
| Handoff |Checksum solver,arsip,raw sources/input dan preservasi42/541/358 berkas diperiksa oleh verifier |

CloudSim Plus 8.5.7 adalah checker schedule tetap. Adapter menghapus floor0,01s, menskalakan MI/MIPS bersama×10⁶, epsilon10⁻⁷s,toleransi10⁻⁴s. Timing independen,objective memakai komposisi Python resmi. Kit asli dipertahankan. Edge analitik tepat0,05s menunjukkan fast/detail dapat berbeda(fitness0,949800133 vs0,799800133), walaupun2.788 final R1 tanpa mismatch late count. Keterbatasan ini tersimpan pada `results/threshold-audit.json`.

Root menampilkan README,dua solver,requirements,kit,Journals,evidence,tools. Riwayat kerja dipindahkan ke `.study-archive/` lokal dan diabaikan Git. Arsip bukti mempertahankan struktur jalur historis; README lama tersimpan sebagai `README.txt` di sana. File temporary/cache tidak masuk handoff.

Reanalisis tanpa menjalankan optimizer:

```bash
python3 -m zipfile -e evidence/study-records.zip /tmp/soka-review
PYTHONDONTWRITEBYTECODE=1 OPENBLAS_NUM_THREADS=1 .venv/bin/python tools/reanalyze.py \
  --study /tmp/soka-review --output /tmp/soka-results.json
```

Wall-limited runs dapat membayar jumlah FE berbeda pada host lain walaupun seed/source/limits sama. Public telah dikonsumsi dan sumber raw dapat tumpang tindih; hasil lokal ini tidak mengukur hidden. Batas tersebut perlu dipertimbangkan saat membaca interval dan gap BKS.

### Strategy card dan bahan penjelasan

**Strategi:** EDD-MCT dan konstruktor eligible → perturbasi queue → screening nominal top3+acak1 → strict actual improvement → return best paid. Deadline,cost cap,global deadline mengikuti objective instance; RAM melalui eligibility. Satu scalar evaluator berbiaya1FE; prediksi nominal gratis dalam FE tetapi memakai CPU.

**Deklarasi AI:** Codex membantu riset,adaptasi/penulisan kode,debugging,tes,orchestration eksperimen,analisis,dan dokumentasi. Tim perlu menjelaskan source,trace,dan pemakaian budget yang dikirim.

**Pertanyaan inti untuk ujian:** bagaimana satu FE berbeda dari surrogate; bagaimana antrean dua-core dieksekusi; mengapa rounded tie mempertahankan schedule pertama; apa yang dipelajari satu skala kalibrasi; mengapa current SA boleh memburuk sementara archive aman; mengapa RIOT+SA tidak terpilih; dan bagaimana guard mengembalikan best paid saat batas tercapai.
