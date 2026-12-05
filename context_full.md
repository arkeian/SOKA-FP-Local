# Konteks lengkap proyek SOKA — Round 1–5

Diperbarui 5 Desember 2026. Dokumen ini menjelaskan tujuan proyek, perubahan strategi, bukti yang sudah tersedia, dan titik kelanjutan penelitian. [README](README.md) menjadi ringkasan handoff; [CONTEXT.MD](CONTEXT.MD) menjadi checkpoint singkat.

**Kondisi saat ini:** `solver.py` tetap QSNS hasil keputusan Round 3 yang dipertahankan pada Round 4. Round 5 sedang meneliti metode quantum-inspired, tetapi seleksinya belum selesai dan belum menghasilkan pengganti. Permintaan dokumentasi ini tidak melanjutkan eksperimen.

## 1. Tujuan dan ruang lingkup

Proyek membangun algoritma penjadwalan task untuk private cloud dalam skenario DPTSI ITS. Banyak task dikirim bersama ke inventori VM heterogen. Algoritma menentukan VM dan urutan eksekusi setiap task dengan tujuan menurunkan fitness, menggunakan evaluasi aktual yang terbatas, dan tetap baik pada workload serta seed yang berbeda.

Target risetnya melampaui sekadar membuat submission valid: membandingkan metode dengan kontrol yang kuat, memisahkan manfaat setiap komponen hybrid, memeriksa model simulator, dan mengejar BKS. BKS adalah referensi fitness, bukan schedule yang dapat langsung disalin. Target mengalahkan BKS belum tercapai pada hasil public solver yang saat ini dipakai.

Ruang lingkup mencakup pembacaan jurnal, implementasi Python, generator workload, pemisahan data, benchmark berpasangan, audit resource dan schedule, pemeriksaan timing CloudSim, serta handoff yang dapat direproduksi. Data hidden penyelenggara tidak tersedia dalam workspace; hasil custom dan public adalah bukti lokal dengan cakupan masing-masing.

## 2. Model masalah dan kontrak solver

### Keputusan dan informasi

- Keluaran berupa `assign[i]`, indeks VM task i, dan `prio[i]`, prioritas dalam antrean VM tersebut. Nilai prioritas lebih kecil dijalankan lebih dahulu.
- Task independen dan non-preemptive. Inventori VM tetap; tidak ada keputusan provisioning atau DAG yang perlu diimpor dari paper workflow.
- VM memiliki satu atau dua core. Task berikutnya dalam antrean ditempatkan pada core yang paling awal kosong; MIPS berlaku per core.
- Task hanya boleh ditempatkan pada VM yang RAM-nya cukup, mengikuti `problem.eligible_vms(i)`.
- Estimasi panjang task tersedia untuk model nominal. Durasi aktual dan parameter aktual tersembunyi tidak boleh dibaca oleh controller dari metadata generator atau internal evaluator.
- Evaluator memberi feedback aktual sesuai antarmuka SDK, termasuk fitness yang dibulatkan empat angka penting. Surrogate nominal tidak memakan FE, tetapi tetap memakan waktu CPU dan memori.

### Objective

Untuk enam instance public yang dipakai dalam studi:

```text
fitness = 0,35 × M/M_LB + 0,25 × C/C_LB + 0,10 × DI + 0,30 × SLA + 3 × penalty
SLA     = rata-rata tardiness positif / M_LB + fraksi task terlambat > 0,05 detik
penalty = excess biaya / cost cap + excess makespan / deadline global
          (hanya komponen batas yang tersedia pada instance)
```

M adalah makespan. C menjumlahkan waktu eksekusi task dikali tarif VM. Beban tiap VM adalah total waktu eksekusi dibagi jumlah core; DI adalah selisih beban maksimum dan minimum dibagi rata-ratanya, termasuk VM kosong. `M_LB`, `C_LB`, bobot, dan constraint mengikuti instance. Jangan mengaktifkan komponen objective yang tidak aktif dalam konfigurasi.

Implementasi resmi berada di [Oracle](soka-kit/soka/oracle.py) dan [scoring](soka-kit/soka/scoring.py). Skor memakai Quality 60%, Consistency 10%, Efficiency 15%, dan Compliance 15%. Efficiency memperhatikan kualitas pada FE 10%, 25%, dan 50%; fitness akhir saja tidak menjelaskan seluruh skor.

### Batas dan format

| Aspek | Kontrak yang dipakai dalam studi |
|---|---|
| Submission | Satu berkas Python, maksimal 1 MB, memakai `soka_sdk` |
| Library | Standard library, NumPy, SciPy |
| FE | Tight 5n; normal 20n |
| CPU | 15 detik untuk n≤300; 25 untuk n≤700; 40 untuk n>700 |
| Wall | Dua kali batas CPU |
| Memori | 512/512/1.024 MB menurut kelas ukuran tersebut |
| Batch evaluator | Maksimal 256 |
| Komunikasi | stdout untuk protokol SDK; log ke stderr |
| Archive | Schedule yang sudah dievaluasi; simpan hasil pertama pada tie rounded fitness |

Evaluasi duplikat dan tidak valid juga menghabiskan FE. Perhitungan nominal, fitting, kernel, decoder, startup, dan warm-up masuk biaya komputasi total.

Mode Test memakai satu public dan satu seed dengan log stderr, sedangkan Graded memakai hidden instance dengan tiga seed per instance. Ketentuan nama/metode top 10 dan kemiripan kode perlu ditinjau pada saat submission dilakukan; penelitian lokal tidak menetapkan kelayakan submission di masa mendatang.

## 3. Cara membaca hasil antarputaran

Setiap round memiliki protokol, source, fixture, seed, dan keputusan sendiri. Perubahan dataset, host, guard waktu, serta komponen metode membuat skor antarround bukan eksperimen berpasangan langsung. Public yang sudah dilihat merupakan dashboard yang telah dikonsumsi, bukan holdout baru untuk memilih ulang metode.

Perbandingan utama merata-ratakan log rasio fitness antar-seed di dalam workload, kemudian antar-workload. Pengurangan geometrik dihitung sebagai `100 × (1 − exp(rata-rata log rasio))`; angka positif berarti kandidat lebih baik daripada kontrol yang disebutkan. Interval bootstrap di laporan bersifat deskriptif. Seed, tier dari basis yang sama, atau tiga varian estimasi kausal tidak dihitung sebagai workload independen.

| Round | Pertanyaan utama | Cakupan tersimpan | Keputusan |
|---|---|---|---|
| 1 | Apakah hybrid mengalahkan heuristik, GA, dan local search? | 2.788 run utama selesai | Memetic GA dipilih lewat development; keunggulan umum tidak terkonfirmasi |
| 2 | Apakah kalibrasi dan perbaikan encoding membantu generalisasi? | 414 run utama + 153 pengulangan lingkungan | Calibrated queue dipertahankan; manfaat kalibrasi belum pasti |
| 3 | Apakah SA, ILS, dan RIOT+SA memperbaiki queue search? | 277/300 run selesai | QSNS tanpa kalibrasi dipilih |
| 4 | Apakah engine, neighborhood, robust screening, dan Late Acceptance membantu? | 516 run selesai | QSNS asli tetap utama; engine cepat menjadi fallback |
| 5 | Apakah kernel quantum-inspired dan hybrid terdiagnosis memberi nilai tambah? | Screen selesai; seleksi 140/150 run fisik | Belum ada keputusan final |

## 4. Round 1 — studi awal hybrid dan kontrol

### Rancangan

Round pertama menyusun lingkungan SOKA, model nominal, generator workload, dan pembanding: EDD-MCT, local search SDK, queue search, calibrated queue, GA konvensional, memetic GA, serta varian MALNS dengan/tanpa RVND dan screening. MALNS merupakan riwayat eksperimen; pengguna kemudian melarang ALNS untuk pengembangan berikutnya.

Parameter dikembangkan pada 12 workload; pemilihan metode memakai 24 workload development dengan dua seed. Validasi memakai 48 workload baru, lalu evaluasi memakai 96 workload baru, termasuk 24 skenario turunan GoCJ/SDSC. Stress dan diagnosis uncertainty melengkapi studi. Total 2.788 run mencakup enam panel perbandingan dan 190 input berbeda.

Memetic GA dipilih berdasarkan development dan source dibekukan sebelum evaluasi akhir. Satu seed bersama untuk evaluasi custom akhir ditetapkan sebelum outcome karena biaya waktu; ini bukan pengurangan yang dipilih dari hasil.

### Hasil dan batas kesimpulan

Memetic GA menurunkan fitness 4,251% terhadap local search SDK pada validasi dan 8,043% pada evaluasi akhir. Namun queue search lebih kuat pada evaluasi; memetic kalah 1,783% terhadap queue. Keuntungan memetic terhadap parent GA hanya 0,682%, dengan interval [−0,190%; 1,533%].

Pada enam public, skor memetic 58, SDK local search 64, GA 60, queue 72, dan calibrated queue 73. Pemilihan development dipertahankan agar public tidak menjadi dasar pemilihan ulang. Tidak ada median metode yang melampaui BKS public.

Stress memberi gain memetic 10,313% terhadap SDK pada empat basis workload. Diagnosis uncertainty memberi 10,540% terhadap SDK dan 2,190% terhadap GA, tetapi dirancang setelah inspeksi metadata, memakai model Pareto tertentu, dan stream RNG fixture/error belum independen. Hasil ini membantu diagnosis, bukan menghapus regresi public.

Seluruh 2.788 schedule final cocok pada audit Oracle fast/detail; 32 kasus generated, 18 public terpilih, dan 16 stress lolos pemeriksaan CloudSim. Counterexample analitik pada batas SLA tetap dicatat sebagai masalah presisi yang perlu dipahami.

**Pelajaran:** label hybrid dan kemenangan development tidak cukup. Queue search menjadi kontrol penting, biaya surrogate harus diukur, dan diagnosis uncertainty memerlukan RNG independen serta basis actual yang tetap.

Bukti: [arsip Round 1–3](evidence/study-records.zip), anggota `reports/final-report.txt`, `reports/decision-notes.txt`, dan `results/study-completion.json`.

## 5. Round 2 — kalibrasi, encoding, dan kontrol lingkungan

Round 2 memeriksa kembali queue/calibrated queue serta memperbaiki encoding prioritas GA/memetic menjadi rank relatif yang konsisten. Pengaruh encoding dipisahkan dari nominal refinement agar peningkatan tidak keliru diatribusikan pada hybridisasi. Refinement nominal yang mahal dapat mengurangi jumlah evaluasi aktual yang sempat dipakai.

Studi 414 run meliputi training, seleksi baru, assessment 24 workload dengan dua seed, public, dan sensitivitas estimasi. Tidak ada challenger baru yang melewati gerbang seleksi; calibrated queue dibekukan sebagai pilihan round ini.

Pada assessment tambahan, calibrated queue memberi pengurangan 15,449% terhadap SDK, tetapi hanya 0,610% [−1,753%; 2,647%] terhadap queue, dengan 14/24 workload menang. Public memberi skor calibrated queue 71, queue 72, dan SDK 62; pengurangan fitness calibrated terhadap queue adalah −0,501%. Manfaat kalibrasi belum stabil.

Deteksi mains lama bermasalah sehingga 153 identitas pasangan diulang dengan pemantauan daya yang diperbaiki. Pengulangan membutuhkan 154 attempt, termasuk satu gangguan daya yang dikeluarkan. Source, input, seed, dan limit tetap; hasil pertama yang valid lingkungan dipakai tanpa memilih berdasarkan kualitas. Sebanyak 45 baris di luar interval terdampak tetap memiliki bukti pemantauan daya lama yang lebih jarang. Pengulangan ini memperbaiki kontrol lingkungan, bukan menciptakan holdout baru.

Pemeriksaan mencakup 46 gerbang completion, 13 tes awal dan empat negative control, 24 pemeriksaan CloudSim, serta CLI asli pada tiga kelas ukuran. Bukti utama berada dalam anggota `round2/reports/final-report.md`, `decision-notes.txt`, dan `round2/results/` pada [arsip](evidence/study-records.zip).

## 6. Round 3 — SA, ILS, serta RIOT + SA

Pengguna meminta kombinasi seperti RIOT dan SA, melarang ALNS, serta menghindari metode yang sudah diambil tim lain. Pembanding memakai initializer, physics, kalibrasi, dan proposal pool yang setara agar acceptance atau hybridisasi dapat dinilai terpisah.

- **SA:** penerimaan Metropolis dengan archive terbaik terpisah dari current; training memilih multiplier suhu 1.
- **ILS:** perturbation dan local improvement; training memilih kick dua langkah.
- **RIOT:** grouping subqueue, anchor mapping ke VM tetap, dan screening prediksi; dibandingkan sebagai RIOT-greedy dan RIOT-SA. DAG dan provisioning dari masalah asal paper tidak dimasukkan ke SOKA.
- **Kontrol historis:** queue tanpa kalibrasi dan calibrated queue tetap diuji pada data baru.

Pada seleksi, SA/greedy menghasilkan −2,815% [−16,755%; 5,362%], ILS/greedy −5,149% [−19,171%; 2,966%], RIOT-SA/RIOT-greedy −3,931% [−18,213%; 3,628%], dan RIOT-SA/SA 0,004% [−0,734%; 0,740%]. Kasus terburuk SA melewati deadline global; penalty menjelaskan 83,36% selisih fitness terhadap greedy. Archive yang benar tetap dapat kalah terhadap kontrol karena jalur pencariannya berbeda.

Queue tanpa kalibrasi memberi pengurangan 2,939% [0,214%; 6,227%] terhadap calibrated queue pada seleksi dan dipilih sebagai QSNS. Assessment berikutnya memberi 3,382% [−2,363%; 10,304%]; itu mendukung pengukuran ulang, bukan klaim gain universal.

Round dihentikan untuk handoff: 120 training, 84 seleksi, 48 assessment, dan 25 public selesai, total 277/300. Sebelas public dan 12 kausal belum berjalan; audit paritas/CloudSim akhir seluruh panel belum selesai. Hanya empat public yang lengkap, sehingga tidak dibuat skor enam-public Round 3.

Bukti: anggota `round3/` pada [arsip](evidence/study-records.zip) dan [reanalisis lintas Round 1–3](evidence/results.json). Checkpoint historis memuat rencana/proses pada saat itu; status completion di atas lebih baru daripada catatan proses aktif di arsip.

## 7. Round 4 — penyempurnaan QSNS dan konfirmasi independen

### Metode dan hasil seleksi

A adalah QSNS asli; F mengganti engine/cache/dispatch dengan policy pencarian tetap. Varian pencarian lain memakai engine F untuk memisahkan efek implementasi dan mekanisme.

| ID | Perubahan | Pengurangan fitness dan panel |
|---|---|---|
| F | Dispatch satu/dua core, cache digest antrean, indeks pemilik task | 0,000% [0,000; 0,000] terhadap A pada seleksi |
| B | Reversal atau Or-Opt blok 2–3 task dalam VM | 0,241% [−2,643; 3,408] terhadap A pada seleksi |
| C | Rantai 2–3 relokasi setelah 24 batch stagnan | 1,237% [−0,550; 3,581] terhadap A pada seleksi |
| D | Robust screening tiga skenario | −1,333% [−3,209; 0,740] terhadap A pada seleksi |
| E | Chain + robust screening | −0,702% [−1,920; 0,646] terhadap A pada seleksi |
| G | Proposal diarahkan ke 12 task kritis nominal | −7,900% [−25,988; 0,671] terhadap F pada training; tidak maju |
| X | Pertukaran 2-lawan-1 atau rotasi tiga VM | 0,546% [−1,313; 2,631] terhadap A pada seleksi |
| L | Late Acceptance, history 50 batch | −0,978% [−4,243; 1,461] pada konfirmasi baru terhadap A/F |

Gerbang promosi mensyaratkan pengurangan geometrik ≥1%, batas bawah interval >0, mayoritas workload menang, dan nol kegagalan. Tidak ada challenger core yang lolos. C/X yang tampak baik pada training tidak mempertahankan besar gain pada seleksi.

F mengurangi CPU sekitar 8,80% dan meningkatkan FE/CPU 10,55%; microbenchmark engine 1,46–1,61× lebih cepat. Kecepatan engine tidak otomatis mengubah kualitas end-to-end. Interaksi chain×robust pada assessment −0,105% [−1,049%; 1,065%] belum menunjukkan sinergi konsisten.

L semula memberi gain pilot 3,061%, tetapi gagal pada konfirmasi independen: enam workload menang dan enam kalah, keluarga error positif merugi 6,318%, kasus terburuk merugi 16,696%. Skor public L sebesar 76 dibanding A 72 tidak dipakai untuk membatalkan gerbang seleksi yang sudah ditetapkan.

### Cakupan dan verifikasi

| Panel | Run |
|---|---:|
| Training: 12 workload × satu seed × delapan metode | 96 |
| Seleksi: 12 baru × satu seed × tujuh metode | 84 |
| Assessment: 12 baru × dua seed × enam metode | 144 |
| Public core: enam × tiga seed × A/F | 36 |
| Sensitivitas: dua basis × tiga varian estimasi × A/F | 12 |
| Pilot L: 12 baru × satu seed × A/F/L | 36 |
| Konfirmasi L: 12 baru × dua seed × A/F/L | 72 |
| Public konfirmasi: enam × tiga seed × A/L | 36 |
| **Total selesai** | **516** |

Data custom menyeimbangkan n=300/600/1.000, empat keluarga error, kedua tier, hingga 64 VM, RAM, MIPS, cost cap, serta deadline global. Assessment menyertakan Weibull dan blok custom SDSC berbeda dari indeks terdahulu yang dapat direkonstruksi.

Semua 516 run selesai tanpa kegagalan algoritma/lingkungan. Dua belas contract test, enam pemeriksaan CLI, Oracle fast/detail seluruh final schedule, dan 24 sampel CloudSim lulus. CloudSim Plus 8.5.7 dipin; adapter memakai skala MI/MIPS bersama ×10⁶, menghapus floor 0,01 detik, epsilon 10⁻⁷, dan toleransi timing 10⁻⁴ detik. Objective tetap dikomposisikan melalui Python resmi.

Keputusan akhir mempertahankan A sebagai utama dan F sebagai fallback. Bukti: [metode Round 4](round4/METHODS.md), [rekap core/pilot](evidence/round4-summary.json), [rekap konfirmasi](evidence/round4-confirmation-summary.json), serta dua arsip Round 4 dalam `evidence/`.

## 8. Solver yang diserahkan sekarang

[solver.py](solver.py) bernama **QSNS — Queue Search dengan Penyaringan Nominal**, kategori **Heuristic**, ukuran 9.176 byte. [fallback_solver.py](fallback_solver.py) memakai engine F. Keduanya tersedia sebagai kontrol tetap di `round5/control/`.

Alur QSNS:

```text
1. Bangun EDD-MCT dan bayar evaluasi awal.
2. Coba konstruktor objective-aware dengan urutan EDD/LPT/SPT.
3. Buat hingga 16 proposal relokasi, swap, atau perubahan urutan antrean.
4. Dedup schedule; pilih tiga nominal terbaik dan satu kandidat acak.
5. Bayar evaluasi aktual; simpan first strict rounded best.
6. Ulangi sampai guard resource atau 50 pool kosong; kembalikan archive berbayar.
```

Kalibrasi dinonaktifkan. Guard memakai maksimum waktu CPU dan waktu wall yang diskalakan terhadap rasio limit, lalu berhenti pada 85% batas resource. Penghitungan ulang nominal berfokus pada antrean yang berubah. Tidak ada SA atau ALNS dalam source utama.

Pada public konfirmasi Round 4, A memperoleh skor lokal 72/100 dan nol hit BKS exact maupun rounded dalam 18 run.

| Public | n/m, tier | BKS | Median fitness A | Gap median terhadap BKS |
|---|---|---:|---:|---:|
| P-G-N / GoCJ | 600/40, normal | 1,095188 | 1,228470 | 12,17% |
| P-G-T / GoCJ | 300/20, tight | 1,069306 | 1,166362 | 9,08% |
| P-R-N / SYN | 800/52, normal | 0,880841 | 0,951493 | 8,02% |
| P-R-T / SYN | 500/32, tight | 1,402830 | 1,537446 | 9,60% |
| P-S-N / SDSC | 600/40, normal | 1,431143 | 1,516423 | 5,96% |
| P-S-T / SDSC | 300/20, tight | 1,429490 | 1,525025 | 6,68% |

Gap adalah `(fitness−BKS)/BKS`. Persentase penurunan yang dibutuhkan untuk mencapai BKS memakai penyebut fitness, sehingga nilainya berbeda. Pisahkan fitness exact untuk analisis dan feedback rounded yang dilihat algoritma.

## 9. Round 5 — strategi quantum-inspired yang berbeda

### Mandat dan pembacaan sumber

[Prompt Round 5](SOKA_ROUND5_QUANTUM_INSPIRED_CODEX_PROMPT.md) mengubah strategi: uji kernel secara mandiri terlebih dahulu, pilih paling banyak tiga kandidat, diagnosis kandidat terbaik, baru bentuk paling banyak dua hybrid yang mempunyai alasan mekanistik. Pengetahuan dan hasil round lama diperiksa ulang; A/F dijalankan sebagai kontrol baru dalam sesi yang sama.

Semua metode memakai CPU klasik. Tidak ada simulasi ruang Hilbert penuh atau kebutuhan hardware kuantum. Keunggulan harus diuji terhadap pengganti klasik dengan budget yang sama; nama quantum-inspired tidak menjadi alasan promosi.

Tiga belas PDF pengguna tetap disimpan. [SOURCES.md](round5/SOURCES.md) menjelaskan sumber primer, tanggal, lisensi, persamaan, perubahan implementasi, dan alasan penundaan:

| Metode | Mekanisme / status |
|---|---|
| dSB | Persamaan dinamika spin Goto 2021, symplectic Euler, dinding inelastik; port CPU diuji |
| TESB | Mekanisme penalti riwayat dari paper 2026; kode CPU penulis MIT dipin; dSB sebagai ablation |
| SimCIM | Dinamika amplitudo, momentum, clipping dari Tiunov 2019; port NumPy dengan jadwal lokal dinyatakan |
| SQA | PIMC/Trotter Santoro 2002; port diperbaiki dan diuji ulang |
| FOG-QIEA | Paper bertanggal Februari 2026 meski DOI memuat 2025; detail corr/θ/representasi ambigu, reproduksi bernama ditunda |
| CQGA | Metode author upload dibaca; aturan pengukuran bit bertentangan dan decoder kurang tegas, reproduksi bernama ditunda |

Penundaan CQGA/FOG-QIEA adalah batas reproduksi, bukan kekalahan performa. Paper dipakai sesuai model SOKA; objektif energi, DAG, atau provisioning dari domain lain tidak disalin.

### Mapping dan wrapper

[Mapping](round5/MAPPING.md) memakai maksimal sepuluh bit, masing-masing memilih perubahan untuk satu task berbeda ke VM eligible dan insertion key tertentu. Task di luar blok mempertahankan assignment dan urutan relatif. Semua state lengkap dan RAM-valid tanpa repair atau auxiliary bit. Ini neighborhood lokal terbatas, bukan encoding seluruh schedule.

QUBO adalah ekspansi derajat dua dari fitness nominal lengkap: nilai dasar, efek satu bit, dan interaksi dua bit dihitung dari Hamming weight 0/1/2. Pada sepuluh bit diperlukan 56 anchor nominal, hingga 45 coupling, sepuluh linear field, dan matriks 800 byte. Terms nonlinier berorde lebih tinggi dari dispatch, makespan, SLA, DI, serta cap menjadi residual aproksimasi.

Konversi QUBO–Ising mempertahankan field, tanda, faktor, dan offset yang diuji. Kernel memakai 64 langkah dan delapan sampel; state dicatat berkala, 16 terbaik didekode, didedup, kemudian tiga nominal terbaik dan satu acak dievaluasi aktual. Wrapper minimal tidak memuat seluruh konstruktor/policy QSNS, sehingga hasilnya menguji pipeline ini sebagai satu kesatuan.

Kontrol mekanisme mencakup SA, Metropolis dengan tabu tenure tiga, random search, dan enumerasi pada blok kecil. Gate mapping pada enam blok baru memberi median Spearman 0,991082 dan lima dari enam predicted minimum tidak lebih buruk; gate lolos sebagai validasi development, bukan bukti kualitas akhir.

### Perbaikan SQA

Port awal memperbarui replika bertetangga serentak. Walaupun tes energy/flip lolos, transisi itu tidak mempertahankan distribusi Boltzmann yang dimaksud. Audit ring empat replika menunjukkan residual stasioneritas sekitar 0,03268.

Atas permintaan pengguna, SQA diperbaiki dengan pembaruan even/odd untuk jumlah replika genap dan pembaruan sekuensial untuk jumlah ganjil. Source valid berada di [sqa_fixed.py](round5/solvers/sqa_fixed.py) dan `src/kernels_v2.py`. Parameter tetap: PT=1, delapan replika, Γ dari 2,5 ke 10⁻⁶, delapan sweep warm-up klasik, dan 64 sweep annealing.

Tiga tes tambahan memeriksa stasioneritas P=3/4, actual sweep terhadap referensi scalar P=3/4/8, dan paid archive pada FE 1/2/17. Semuanya lulus; referensi checkerboard memberi residual sekitar 10⁻¹⁶. Tujuh contract test awal tetap disimpan. Hasil `solvers/sqa.py` lama hanya diagnostik implementasi dan tidak boleh dipakai sebagai bukti efektivitas SQA.

### Screen selesai

Screen awal berisi 108 run: enam fixture × dua seed × sembilan metode, limit pilot FE=256, CPU=1,5 detik, wall=6 detik. Setelah koreksi, 36 run A/random/SQA-fixed memakai kembali fixture development yang sama; delapan probe tambahan memeriksa A/F/SQA-fixed/dSB pada ukuran resmi 300 tight dan 1.000/64 normal.

| Kandidat valid | Rasio fitness geometrik terhadap A | Keputusan screen |
|---|---:|---|
| TESB | 1,04200 | Maju |
| SimCIM | 1,05073 | Maju |
| dSB | 1,08961 | Maju |
| SQA-fixed | 1,15301 | Valid, peringkat empat; tidak maju |

Rasio >1 berarti lebih buruk daripada A. Gate screen menguji kelayakan dan memberi ruang kandidat sampai rasio 1,5; lolos screen tidak berarti mengalahkan A. Ketiganya maju sesuai batas tiga kandidat. Random menjadi kontrol klasik mekanisme yang maju bersama A/F. SQA tetap disimpan setelah perbaikan; satu probe besar yang baik tidak membatalkan ranking screen.

Keputusan berlaku: [screen-corrected-decision.json](round5/experiments/screen-corrected-decision.json). Uraian biaya dan go/no-go: [screen/README.md](round5/screen/README.md).

### Seleksi belum selesai

Rencana berlaku adalah [selection-corrected-plan.json](round5/experiments/selection-corrected-plan.json): 12 workload baru × dua seed × enam metode valid (A, F, random, TESB, SimCIM, dSB), ditambah enam diagnostik SQA lama. Total target 144 valid + enam diagnostik = 150 run fisik.

Checkpoint yang diperiksa pada penyusunan dokumen ini:

| Metode | Run tersimpan |
|---|---:|
| A / F / random / TESB / SimCIM | Masing-masing 24 |
| dSB | 14 dari 24 |
| SQA lama, diagnostik | 6 |
| **Total** | **140 dari 150** |

Sepuluh run dSB belum selesai. Belum ada `standalone-decision.json`; jangan memilih pemenang dari panel parsial. Rencana awal dan source beku dipertahankan. Rencana koreksi mempertahankan baris valid terdahulu, membatalkan 18 job SQA lama yang belum jalan, lalu menambah 24 dSB pada pasangan input/seed yang sama.

Runner berlaku: `round5/experiments/stage_b_corrected.py` dengan `runner_v3.py`. `selection-execution-plan.json` dan `stage_b_amended.py` adalah proposal lama yang tidak dieksekusi; jangan dipakai untuk resume.

Sesi proses lama sudah tidak tersedia, dan batas dispatch sesi lima jam di `session.json` telah lewat. Kelanjutan optimizer memerlukan alokasi waktu baru. Jangan menggeser timestamp atau menganggap perpanjangan round terdahulu berlaku otomatis.

### Tahap berikutnya masih berupa rencana

1. Selesaikan seleksi dan diagnosis trace, checkpoint awal, stagnasi, biaya fitting/kernel, serta kerugian per keluarga workload.
2. Pilih satu kandidat quantum-inspired dan kontrol klasik terkuat dari panel lengkap. Tie dalam 0,5% memakai kualitas awal lalu CPU; kontrol sederhana diprioritaskan dalam margin yang ditetapkan protokol.
3. Rancang maksimal dua hybrid berdasarkan diagnosis. Sertakan parent lengkap dan pengganti komponen klasik dalam satu total budget. Jika TESB dipilih, dSB membantu memisahkan efek mekanisme tabu.
4. Uji hybrid pada data baru dengan gate ≥1% gain, batas bawah interval >0, mayoritas menang, dan nol kegagalan terhadap kontrol/parent yang disyaratkan. Metode klasik tetap boleh menjadi pilihan akhir.
5. Bekukan source sebelum assessment 12 workload × dua seed, dua basis kausal × tiga varian, serta enam public × tiga seed. Jangan memilih ulang dari public.
6. Periksa ekspor utama/fallback melalui CLI asli dan sampel CloudSim yang ditetapkan sebelum outcome; audit dan paketkan hasil lengkap.

Desain/code hybrid dan tahap akhir belum dijalankan. Helper seperti `standalone_diagnosis.py`, `stage_d.py`, `audit_v2.py`, `final_summary.py`, dan `package_handoff.py` sudah disiapkan, tetapi bukan bukti completion. Jangan menjalankan generator laporan final yang membutuhkan tahap belum selesai. Belum ada bundle final Round 5.

Rincian rancangan: [METHODS.md](round5/METHODS.md) dan [PROTOCOL.json](round5/PROTOCOL.json). Sumber dalam `round5/freezes/` tidak boleh ditimpa; perbaikan tambahan dibuat sebagai versi baru.

## 10. Data, fairness, dan lingkungan

Data mencakup sintetik, GoCJ, dan raw-derived SDSC. Setiap round memakai pembagian development/training, selection, assessment, public, dan diagnosis sesuai protokolnya. Indeks custom SDSC lama yang dapat direkonstruksi dikecualikan dari blok baru; ini tidak menetapkan bahwa seluruh distribusi atau raw pool belum pernah dipakai. Overlap dengan record public yang tidak diketahui tetap tidak terukur.

Round 5 memakai stream SeedSequence independen untuk mapping, screen, probe, selection, hybrid, assessment, dan causal. Main panel menyeimbangkan ukuran 300/600/1.000 dan empat keluarga error. Audit data memeriksa hash, limit, pemisahan fixture, serta varian kausal yang hanya mengubah estimasi. Actual task, VM, MIPS, RAM, deadline, cap, bobot, dan normalizer tetap untuk setiap basis kausal; enam varian hanya berasal dari dua basis independen.

Host yang diverifikasi pada intake Round 5: Ryzen 5 7535HS, RAM terbaca sekitar 24,49 GiB, CPython 3.12.16, NumPy 2.2.6, SciPy 1.15.3. Optimizer serial dan native thread satu. Mains dan performance mode diperiksa sebelum run dan setiap 0,5 detik; hasil pertama yang valid lingkungan dipertahankan tanpa mempertimbangkan kualitas. Attempt tidak valid disimpan terpisah.

A/F harus dibenchmark lagi pada sesi yang sama ketika strategi/engine berubah. Gunakan budget end-to-end yang sama, catat FE terpakai dan biaya nominal, serta pisahkan kesalahan implementasi, efek lingkungan, dan kekalahan metode. Pemeriksaan handoff tidak menggantikan audit ilmiah final Round 5.

## 11. Batas pengembangan dan preferensi pengguna

- Pertahankan seluruh aset Round 4. Inventaris `round5/control/round4-assets.json` memuat 358 file; source, raw result, log, freeze, dan arsip tidak dibersihkan.
- Pertahankan jurnal pengguna, termasuk sumber baru. Unduhan browser yang belum selesai tidak menjadi bahan penelitian atau berkas Git.
- Jangan memakai ALNS untuk algoritma aktif. Riwayat eksperimen R1 tetap disimpan agar hasil dapat ditelusuri.
- Jangan mengasumsikan pengetahuan round sebelumnya benar. Periksa paper, kontrak, source kontrol, dan evidence sebelum menggunakannya pada strategi baru.
- Pengguna meminta SQA diperbaiki sebelum dinilai; koreksi validitas sudah dilakukan, sedangkan hasil lama tetap diberi status diagnostik.
- Metode hybrid harus mempunyai mekanisme yang jelas dan pembanding parent yang setara; tidak perlu memaksakan hybrid atau quantum-inspired menjadi pemenang.
- Daftar metode yang sebelumnya dinyatakan telah diambil mencakup DeconvID-WF, NN-corrected+SA, LB-MILP-V2, learned-surrogate local search, multi-start+plateau walk, OP-CalHybrid-C6, salp swarm+VNS, portfolio SA+Bayesian/surrogate, multi-chain SA+surrogate Bayes, Pareto seeding+ALNS, dan ASG-MNS. Ini catatan pembatas historis pengguna; hindari menyalin nama/kode mereka dan periksa aturan terkini sebelum submission.
- Fokus handoff: bahasa Indonesia, struktur yang mudah dibaca, hasil utama jelas, raw evidence terpisah. Hindari memenuhi README dengan log proses, daftar hash panjang, atau pernyataan administratif berulang.

## 12. Peta handoff dan cara menjalankan

| Lokasi | Fungsi |
|---|---|
| [README.md](README.md) | Ringkasan penggunaan dan hasil utama |
| [context_full.md](context_full.md) | Konteks lintas Round 1–5 |
| [CONTEXT.MD](CONTEXT.MD) | Checkpoint dan urutan kelanjutan singkat |
| [solver.py](solver.py), [fallback_solver.py](fallback_solver.py) | Berkas handoff aktif A/F |
| [soka-kit/](soka-kit/) | SDK, judge, Oracle, scoring, instance public |
| [requirements.txt](requirements.txt) | Dependensi lingkungan Python |
| [Journals/](Journals/) | Tiga belas PDF rujukan pengguna |
| [evidence/study-records.zip](evidence/study-records.zip) | Source, prompt lama, protokol, raw hasil dan laporan Round 1–3 |
| [evidence/results.json](evidence/results.json) | Reanalisis hasil Round 1–3 |
| [evidence/round4-study.zip](evidence/round4-study.zip) | Arsip core/pilot Round 4 |
| [evidence/round4-confirmation.zip](evidence/round4-confirmation.zip) | Arsip konfirmasi Round 4 |
| [round4/](round4/) | Aset kerja Round 4 yang seluruhnya dipertahankan |
| [round5/](round5/) | Sumber, mapping, protocol, freeze, fixture, hasil parsial, dan helper Round 5 |
| [evidence/handoff-manifest.json](evidence/handoff-manifest.json) | Identitas berkas handoff dan checkpoint repository |
| [tools/verify_handoff.py](tools/verify_handoff.py) | Verifikasi handoff Round 4 tanpa optimizer |

Menyiapkan lingkungan dan memverifikasi handoff:

```bash
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
python3 tools/verify_handoff.py
```

Menjalankan satu percobaan lokal melalui CLI kit:

```bash
PYTHONDONTWRITEBYTECODE=1 .venv/bin/python soka-kit/judge.py run solver.py \
  --sdk soka-kit/soka_sdk.py \
  --instance soka-kit/instances/P-G-T.json --seed 109001 --json
```

Untuk membaca konteks historis Round 1–3, ekstrak ke folder lokal yang diabaikan Git:

```bash
python3 -m zipfile -e evidence/study-records.zip .study-archive
```

Folder Round 4 sudah tersedia. Jika memulihkan dari arsip, ekstrak ke direktori terpisah terlebih dahulu dan cocokkan inventaris sebelum menyatukan dengan aset kerja yang harus dipertahankan.

`.gitignore` mengizinkan dokumentasi handoff, semua `SOKA_*.md` termasuk prompt Round 5, Round 4/5, source, kit, jurnal, evidence, dan tools. Environment/cache tetap diabaikan. Tiga snapshot mempunyai aturan ignore historis sendiri; saat menyiapkan staging lengkap, perintah tambahan yang diperlukan adalah:

```bash
git add -f round5/control round4/evidence/prior-handoff round4/confirmation/evidence/prior-core
```

Verifier terpasang memeriksa handoff dengan 516 run Round 4; kelulusannya tidak menyatakan seleksi atau assessment Round 5 sudah selesai. Untuk melanjutkan riset, mulai dari checkpoint pada bagian Round 5 dan rencana koreksi yang ditautkan di atas.
