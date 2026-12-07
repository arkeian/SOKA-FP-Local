# GBO-SA v2 (Unified) — Dokumentasi Algoritma

Dokumen ini menjelaskan algoritma baru yang diimplementasikan pada [gbo_sa_solver.py](gbo_sa_solver.py) untuk penjadwalan task cloud SOKA (`soka_sdk`).

**GBO-SA v2 (Unified)** (*Gray-Box Online Identification + Hybrid SA-VND + Adaptive True-Oracle Batch Polish*) dirancang untuk mencapai performa tinggi secara konsisten pada instance **public** maupun **hidden**—termasuk kondisi VM MIPS yang *noisy*, distribusi durasi *heavy-tailed* ($0.12\times\text{--}8.5\times$), kendala keras `cost_max` dan `deadline_s`, serta skala hingga $n = 1000$ task.

---

## Ringkasan Alur Kerja

```text
Wave 0 (Baseline Cepat, ≤ 0,30 dtk, 2 FE)
  └─ EDD-MCT + Robust SA (σ = 0,35) sebagai jaring pengaman sejak FE awal

Wave 1..K (Identifikasi Gray-Box + Optimasi Surrogate, selaras checkpoint 10/25/50%)
  ├─ 1. Adaptive Cost-Contrast + All-VM Reverse-EDD Probes → evaluasi ke oracle asli
  ├─ 2. Vectorized Log-Space Marquardt Identifier → estimasi (L_hat, mips_hat) & σ
  └─ 3. Deep Hybrid SA + Deterministic VND (Pure-Fitness + Two-Phase Compliance)

Wave Akhir (Sisa FE & CPU hingga 88% batas CPU)
  ├─ 4. Direct True-Oracle Batch Polish dengan Late-Task Guidance & Disjoint Move Merging
  └─ 5. Pareto Compliance-Aware Selection dari arsip solusi dalam rentang +0,7% best_f
```

---

## Komponen Utama

### 1. Adaptive Cost-Contrast & All-VM Reverse-EDD Probes (`gen_adaptive_probes`)
Untuk mengidentifikasi panjang task aktual ($L_i$) dan kecepatan VM aktual ($\text{MIPS}_j$) dari nilai skalar fitness evaluator, solver menghasilkan probe yang informatif:
- **Cost-Contrast Pool**: untuk setiap task, VM yang eligible diurutkan berdasarkan rasio biaya per komputasi (`rate / mips`) lalu dibagi menjadi `cheap_pool` dan `exp_pool`. Ukuran pool diskalakan secara adaptif:
  - $35\%$ dari VM eligible jika instance memiliki batas `deadline_s` atau `cost_max`,
  - $\lfloor |\text{eligible}| / 10 \rfloor$ untuk cluster besar ($m \ge 56$),
  - $1$ untuk cluster kecil/menengah tanpa batas keras.
  Hal ini menjaga agar nilai fitness tidak meledak sehingga informasi gradien tetap tajam meskipun evaluator membulatkan hasil ke 4 angka penting.
- **Reverse-EDD Priority**: urutan prioritas memakai `-deadline` agar keterlambatan task terekspose pada sinyal SLA.
- **All-VM Uniform Probes (20%)**: setiap probe ke-5 memilih VM secara seragam dari seluruh VM eligible agar setiap VM (terutama pada instance *noisy-MIPS*) ikut tereksitasi.

### 2. Vectorized Log-Space Marquardt Joint Identifier (`JointGrayBoxIdentifier`)
Mengidentifikasi parameter laten secara simultan dalam ruang logaritmik:
- **Parameterisasi**:
  - Panjang task: $\hat{L}_i = L_{\text{est}, i} \cdot e^{u_i}$ dengan batas $e^{u_i} \in [0.05, 15.0]$.
  - Faktor deviasi MIPS VM: $\widehat{\text{MIPS}}_j = \text{MIPS}_{\text{nom}, j} / e^{v_j}$ dengan batas $e^{v_j} \in [0.68, 1.48]$ dan normalisasi $\text{mean}(v) = 0$.
  - Skala global awal $s_0 \in [0.12, 4.0]$ dihitung otomatis dari median rasio $y / F_0$.
- **Gradien Analitik Ter-vektorisasi**: menghitung nilai surrogate dan Jacobian $(J_u, J_v)$ menggunakan NumPy untuk seluruh komponen objective (makespan, cost, imbalance `DI`, response time, SLA, serta penalti `cost_max` dan `deadline_s`), mendukung VM single-core maupun dual-core (`pes > 1`). Indikator keterlambatan ($> 0.05\text{s}$) diaproksimasi dengan fungsi sigmoid yang di-*anneal* ($\tau: 16.0 \to 2.2$).
- **Optimasi Levenberg-Marquardt**: menggunakan *diagonal damping* adaptif dan regularisasi $u$ terhadap median serta $v$ terhadap $0$.
- **Seleksi Otomatis Clean-vs-Noisy MIPS**:
  - Menggunakan *holdout validation* sebesar 5% (10–28 observasi) untuk menguji apakah MIPS perlu diestimasi.
  - Model 1 (*Clean-MIPS*, hanya $u$) dijalankan lebih dulu. Model 2 (*Joint* $u, v$) hanya dijalankan jika error validasi Model 1 masih tinggi (`val1 > 0.010 * y_med`) dan jumlah data mencukupi; Model 2 dipilih jika menurunkan error validasi minimal 10% (`val2 < 0.90 * val1`).
  - Setelah sistem *overdetermined* dan tipe model terkonfirmasi, model dikunci (`model_locked = True`) dan di-*refit* pada 100% data observasi.
- **Kalibrasi Ketidakpastian ($\sigma$)**:
  - `rel_val_rmse > 0.12`: fallback ke $L_{\text{est}} \cdot s_0$ dan $\sigma = 0.25$.
  - `rel_val_rmse < 0.015`: $\sigma = 0.0$ (surrogate deterministik).
  - Di antaranya: $\sigma = \min(0.18, 1.4 \cdot \text{rel\_val\_rmse})$.

### 3. Surrogate Cepat & Hybrid SA-VND (`UltraFastModel`, `FastState`, `sa_optimize`, `deterministic_vnd_polish`)
- **Evaluasi Inkremental (`FastState`)**: perubahan pada 1 atau 2 VM dievaluasi cepat melalui `try_one` / `try_two` dan diterapkan via `apply_one` / `apply_two`. Saat $\sigma > 0$, ekspektasi keterlambatan dan tardiness SLA dihitung dengan model Gaussian (`math.erf`).
- **Moore-Hodgson Ordering (`moore_hodgson_order`)**: mengurutkan ulang antrean VM (algoritma Moore-Hodgson untuk 1-core, *greedy on-time* untuk 2-core) untuk meminimalkan jumlah task terlambat dibanding urutan EDD standar.
- **Simulated Annealing (`sa_optimize`)**:
  - Jadwal temperatur 3 fase: *exponential cooling* ($0\text{--}78\%$), *re-annealing* ($78\text{--}90\%$), dan *greedy descent* ($90\text{--}100\%$).
  - 4 operator lingkungan: *late-task rescue* (relokasi/swap task terlambat ke VM cepat), *guided relocate* (dari VM bottleneck/mahal ke VM murah/ringan), *guided inter-VM swap*, dan *intra-VM reorder*.
- **Deterministic VND Polish (`deterministic_vnd_polish`)**: melakukan *Moore-Hodgson sweep* di seluruh VM, *exhaustive late-task rescue* (relokasi ke semua VM eligible atau swap dengan top-10 VM tercepat), serta *bottleneck relocate* pada VM dengan makespan $\ge 97\%$ makespan maksimum.
- **Two-Phase Compliance SA-VND (`run_sa_wave`)**: pada fase *warm-start*, waktu dibagi antara:
  - **Run 1 (42%)**: `sla_mult = 1.0` untuk mendorong skor **Quality** (fitness murni).
  - **Run 2 (58%)**: dua tahap `sla_mult = 12.0` lalu `3.8` untuk menekan pelanggaran SLA dan mendorong skor **Compliance**.

### 4. Penjadwalan Budget Adaptif (Normal Tier vs Tight Tier)
Strategi gelombang menyesuaikan rasio budget FE terhadap ukuran masalah $(n + m)$:
- **Normal Tier** (`cp10 >= 1.45 * (n + m)`, mis. budget $20n$): identifikasi *Joint* penuh selesai sebelum checkpoint 10%, diperhalus sebelum checkpoint 25%, lalu sisa CPU dibagi secara adaptif:
  - Jika akurasi identifikasi sangat tinggi (`rel_val_rmse < 0.02`): **68%** sisa CPU dialokasikan ke Deep SA-VND.
  - Jika model masih *noisy* (`rel_val_rmse >= 0.02`): **40%** ke SA-VND, selebihnya dialihkan ke True-Oracle Polish.
- **Tight Tier** (mis. budget $5n$): identifikasi 3 gelombang yang diselaraskan dengan checkpoint 10% (skala global $s_0$ + task besar), 25% (*Joint* $L, \text{MIPS}$), dan 50% (identifikasi *ultra-sharp* + Deep SA-VND).

### 5. Direct True-Oracle Batch Polish & Pareto Selection (`true_oracle_polish`)
- **Batch Polish Langsung ke Oracle**: memanfaatkan sisa FE dan CPU untuk mengevaluasi batch 24–48 kandidat move (*late-task rescue*, *relocate*, *swap*, *intra-VM reorder*) langsung pada evaluator asli.
- **Bobot VM Adaptif**: bobot pemilihan VM asal (`vm_out`) dan tujuan (`vm_in`) diperbarui secara dinamis berdasarkan apakah move memperbaiki atau memperburuk fitness aktual.
- **Disjoint Move Merging**: jika dalam satu batch terdapat $\ge 2$ move yang memperbaiki fitness dan bekerja pada himpunan VM yang saling lepas (*disjoint*), solver menggabungkan seluruh move tersebut dan mengevaluasinya sekaligus untuk mempercepat konvergensi.
- **Pareto Compliance-Aware Selection**: di akhir eksekusi, solver memeriksa semua solusi ter-evaluasi di `archive` yang memiliki fitness dalam rentang $+0.7\%$ dari `best_f`, lalu memilih solusi dengan nilai proxy terbaik:
  $$\text{proxy} = f_{\text{actual}} + 0.32 \cdot \text{raw\_sla\_metric}$$

---

## Cara Menjalankan

Pastikan virtual environment dan dependensi sudah terpasang:

```bash
PYTHONDONTWRITEBYTECODE=1 .venv/bin/python soka-kit/judge.py run gbo_sa_solver.py \
  --sdk soka-kit/soka_sdk.py --instance soka-kit/instances/P-G-T.json --seed 109001 --json
```

### Log Diagnostik (`stderr`)
Di akhir eksekusi, solver mencetak satu baris JSON ke `stderr` (sementara `stdout` digunakan oleh protokol `soka_sdk`):

```json
{
  "method": "gbo_sa_v2",
  "FE": 1500,
  "obs": 520,
  "val_rmse": 0.00412,
  "rel_val": 0.0034,
  "used_beta": false,
  "best_f": 1.071234,
  "cpu_s": 14.82
}
```

| Field | Keterangan |
|---|---|
| `method` | Identitas solver (`gbo_sa_v2`) |
| `FE` | Total evaluasi fungsi (*Function Evaluations*) yang digunakan |
| `obs` | Jumlah observasi probe yang dipakai oleh identifier |
| `val_rmse` | RMSE validasi *holdout* (atau *refit*) dari model surrogate |
| `rel_val` | Rasio `val_rmse / median(y)` sebagai indikator akurasi identifikasi |
| `used_beta` | `true` jika estimasi deviasi MIPS VM ($\beta$) diaktifkan, `false` jika *Clean-MIPS* |
| `best_f` | Fitness aktual terbaik yang ditemukan selama pencarian |
| `cpu_s` | Total waktu CPU proses solver (detik) |
