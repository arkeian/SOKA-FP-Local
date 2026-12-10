# Evolusi Algoritma SOKA: Perjalanan dari Skor 87 hingga 95

Dokumen ini merekam secara kronologis proses riset, diagnosis, eksperimen, kegagalan, dan terobosan rekayasa algoritma penjadwalan *cloud batch* **SOKA (DPTSI ITS)**—mulai dari pencapaian awal **87/100** di server *graded* (`GBO-SA v1`) hingga menembus **95/100** (`GBO-DLNS v3`, submission `#496`), serta penyempurnaan mutakhir **`GBO-DLNS v4`** di workspace saat ini.

Seluruh progres ini merujuk pada evaluasi resmi SOKA dengan rubrik:

$$\text{Nilai} = \operatorname{clamp}\bigl(\operatorname{round}(0.60 \cdot Q + 0.10 \cdot S + 0.15 \cdot E + 0.15 \cdot K),\; 1,\; 100\bigr)$$

dengan **Q** (*Quality*, median fitness antar-seed), **S** (*Consistency*, koefisien variasi antar-seed), **E** (*Efficiency*, kualitas pada checkpoint 10%, 25%, dan 50% budget FE), dan **K** (*Compliance*, kepatuhan SLA deadline serta penalti *cost cap* / *global deadline*).

---

## Ringkasan Progres Skor

| Fase | Algoritma & Berkas | Skor Server (*Graded*) | Q | S | E | K | Benchmark Lokal (6×3 / 6×5) | Perubahan / Temuan Utama |
|---|---|---:|---:|---:|---:|---:|---|---|
| Baseline | QSNS ([solver.py](solver.py)) | **75** | — | — | — | — | **71** (`Q=69.1, E=62.3`) | Pencarian antrean nominal tanpa identifikasi durasi aktual |
| **Awal (87)** | **GBO-SA v1** ([gbo_sa_solver.py](gbo_sa_solver.py)) | **87** (A) | 88.0 | 97.5 | 83.2 | 77.5 | **95** (`Q=97.5, S=100, E=93.1, K=83.4`) | Identifikasi *Gray-Box* panjang task ($L$) + SA-VND; turun di *hidden* karena *noisy MIPS*, *heavy-tail*, dan *cost cap* |
| **Fase 1 (92)** | **GBO-SA v2** ([gbo_sa_solver.py](gbo_sa_solver.py)) | **92** (A) | 93.9 | 97.6 | 89.3 | 82.6 | **94** (`Q=96.1, S=100, E=91.3, K=81.4`) | *Joint Log-Space Marquardt* $(L, \text{MIPS})$, seleksi *clean vs noisy MIPS*, probe seimbang untuk *cost cap* |
| **Fase 2 (93)** | **GBO-SA v3 → GBO-DLNS v1** ([gbo_dlns_solver.py](gbo_dlns_solver.py)) | **93** (A) | 94.8 | 98.9 | 90.3 | 81.4 | **95** (`Q=96.8, S=100, E=92.1, K=84.0`) | Ketidakpastian *Bayesian Fisher* ($\sigma_i$) + penyederhanaan >2× (771 baris) dengan *Great Deluge + Atomic LNS* |
| **Fase 3 (92)** | **GBO-DLNS v2 (awal)** ([gbo_dlns_solver.py](gbo_dlns_solver.py)) | **92** (A) | 93.9 | 99.8 | 89.4 | 80.9 | **93** (2-seed) | **Regresi**: *false-positive* `used_beta`, bug *timeout* Wave-3 (`rel_val=inf`), dan probe *pair-VM* memperparah galat pembulatan 4 angka penting |
| **Fase 4 (94)** | **GBO-DLNS v2 (rewrite `#457`)** ([gbo_dlns_solver.py](gbo_dlns_solver.py)) | **94** (A) | 96.7 | 96.6 | 92.7 | 82.5 | **95** (`Q=97.6, S=100, E=93.7, K=82.6`) | `hybrid_search` (SA + Atomic LNS + VND), probe `SUBTIER-REV`, inisialisasi `LPT-MCT`, *tiered regularization* |
| **Fase 5 (94)** | **GBO-DLNS v2 (stabilitas `#495`)** ([gbo_dlns_solver.py](gbo_dlns_solver.py)) | **94** (A) | 96.8 | **99.5** | 93.3 | — | **96** (`Q=98.0, S=100, E=94.4, K=84.1`) | Isolasi `rng` (`--cpus 1`), **Woodbury Matrix Identity**, prior `FLAT48`; `S` naik ke 99.5, tersisa outlier `H-G3` (`Q=87.8`) |
| **Fase 6 (95)** | **GBO-DLNS v3 (`#496`)** ([gbo_dlns_solver.py](gbo_dlns_solver.py)) | **95** (A) | **98.1** | 93.4 | **94.0** | 82.4 | **96** (`Q=98.5, S=100, E=94.1, K=82.7`) | *Adaptive Rotating-Subtier + Mid-Contrast Probes* mengeksitasi seluruh 64 VM; `H-G3` melonjak `87.8 → 93.1` |
| **Pasca-95** | **GBO-DLNS v4** ([gbo_dlns_solver.py](gbo_dlns_solver.py)) | *(siap uji)* | — | — | — | — | **96** (`Q=98.6, S=100, E=94.5, K=82.2`) | Menutup *Phantom VM Trap* (`CV` noisy-MIPS turun `5.05% → 1.13%` & `2.40% → 0.16%`) + *L2 Makespan Plateau Breaker* |

---

## Peta Alur Evolusi

```mermaid
flowchart TD
    A["Baseline QSNS (solver.py)<br/>Server: 75 | Lokal: 71"] --> B["GBO-SA v1<br/>Server: 87 | Lokal: 95"]
    B -->|"Fix noisy-MIPS, heavy-tail,<br/>cost_max, n=1000"| C["GBO-SA v2<br/>Server: 92 | Lokal: 94"]
    C -->|"Bayesian Fisher sigma_i +<br/>Compact Great Deluge & LNS"| D["GBO-DLNS v1 (771 baris)<br/>Server: 93 | Lokal: 95"]
    D -->|"Power-law prior & pair-VM probe<br/>(false-pos beta + timeout bug)"| E["GBO-DLNS v2 awal<br/>Server: 92 (Regresi)"]
    E -->|"Hybrid SA-LNS-VND + SUBTIER-REV<br/>+ LPT-MCT + tiered reg"| F["GBO-DLNS v2 #457<br/>Server: 94 (S=96.6)"]
    F -->|"Isolasi RNG + Woodbury + FLAT48"| G["GBO-DLNS v2 #495<br/>Server: 94 (S=99.5, H-G3=87.8)"]
    G -->|"Rotating Mid+Ext Probes (64 VM)<br/>+ ValueError guard"| H["GBO-DLNS v3 #496<br/>Server: 95 (Q=98.1, E=94.0)"]
    H -->|"Step clamp v + Thresholded Fisher<br/>+ L2 Plateau Breaker"| I["GBO-DLNS v4 (Workspace)<br/>Lokal: 96 (S=100.0, CV noisy turun drastis)"]
```

---

## Kronologi Penemuan & Rekayasa Algoritma

### Latar Belakang: Dari Baseline 75 ke Terobosan Gray-Box (Skor Server 87)

Pada titik awal, solver existing (`solver.py`, QSNS hasil Round 4) memperoleh skor **75** di server (**71** pada benchmark lokal 6×3). Eksperimen diagnostik menunjukkan bahwa optimasi murni berbasis estimasi nominal (`est_length`) mentok di sekitar **Q ≈ 47–53**, karena durasi aktual task pada instance publik menyimpang ±35% (`true_length / est_length ∈ [0.25, 1.61]`).

Terobosan pertama muncul dari pengamatan sifat matematis fungsi objektif evaluator:
- Meskipun evaluator hanya mengembalikan satu angka skalar *fitness* yang dibulatkan ke **4 angka penting** (`round_sig`), komponen biaya (*cost*), *makespan*, dan *tardiness* merupakan fungsi *piecewise-linear* terhadap panjang task aktual $L_i$.
- Dengan menghaluskan indikator keterlambatan (*late*) menggunakan fungsi sigmoid dan mengirimkan probe **Reverse-EDD 2-VM Cost-Contrast** (memanfaatkan selisih rasio `rate/mips` hingga 3.75× antar-VM), sistem menjadi *overdetermined* saat jumlah observasi $T > n$. Solver Gauss-Newton / Levenberg-Marquardt mampu merekonstruksi $L_i$ dengan korelasi hingga **0.995** dalam waktu kurang dari 2 detik.
- Dikombinasikan dengan **Fast Incremental Simulated Annealing**, pengurutan **Moore-Hodgson**, dan **Two-Phase Compliance SA**, lahirlah **`GBO-SA v1`** (`gbo_sa_solver.py`).

Pada benchmark lokal 6 instance publik, `GBO-SA v1` langsung melesat ke **95/100** (`Q=97.51, S=100.00, E=93.14, K=83.35`). Namun, ketika diunggah sebagai *Graded Run* di server, skornya turun menjadi **87/100** (`Q=88.0, S=97.5, E=83.2, K=77.5`). Selisih 8 poin inilah yang memicu seluruh rangkaian investigasi dari 87 menuju 95.

---

### Fase 1: 87 → 92 (`GBO-SA v2`) — Membongkar Karakteristik *Hidden Instances*

Audit terhadap 12 fixture asesmen tak terlihat (`round5/fixtures/assessment/r5-assessment-000..011`) mengungkap 4 perbedaan besar antara instance publik dan *hidden*:

1. **Distribusi *heavy-tailed* & bias median**: rasio `L_true / L_est` mencapai `0.12× – 8.47×`, sedangkan `v1` memotong faktor skala di `[0.20, 1.90]`.
2. **Kecepatan VM yang *noisy***: sekitar 25–33% instance memiliki `true_mips / mips_nominal ∈ [0.80, 1.19]`, sementara `v1` mengasumsikan MIPS nominal selalu benar.
3. **Kendala keras `cost_max` dan `deadline_s` aktif**: probe ekstrem 2-VM membuat nilai fitness meledak ke `20–80`, sehingga pembulatan 4 angka penting (`round_sig`) kehilangan presisi hingga 20–60× (`rmse` probe membengkak hingga `17.32`).
4. **Skala cluster besar (`n = 1000, m = 64`)**: loop non-vektorisasi kehabisan waktu CPU sebelum identifikasi selesai.

**Solusi di `GBO-SA v2`:**
- **Vectorized Log-Space Levenberg-Marquardt Joint Identifier**: mengestimasi panjang task $\hat{L}_i = L_{\text{est}, i} e^{u_i}$ (`[0.05, 15.0]`) sekaligus deviasi kecepatan VM $\widehat{\text{MIPS}}_j = \text{MIPS}_{\text{nom}, j} / e^{v_j}$ (`[0.68, 1.48]`) dengan *Marquardt diagonal damping* untuk menahan rentang dinamis panjang task hingga $10^5\times$.
- **Seleksi Otomatis Clean-vs-Noisy MIPS**: menggunakan validasi *holdout* 5%—model *joint* $(u, v)$ hanya diaktifkan jika secara signifikan menurunkan error validasi dibanding model *clean-MIPS* ($u$ saja).
- **Adaptive Balanced Probes**: memperlebar *cost-contrast pool* menjadi 35% VM saat ada `cost_max`/`deadline_s` dan menambahkan 20% *all-VM uniform probes* agar seluruh VM tereksitasi.
- **Hybrid SA + Deterministic VND** serta pembagian waktu CPU adaptif berdasarkan `rel_val`.

**Hasil:** `GBO-SA v2` mengalahkan `v1` di 11 dari 12 fixture asesmen (penurunan fitness 10%–38.6% pada kasus tersulit) dan menaikkan skor server dari **87 → 92/100** (`Q=93.9, S=97.6, E=89.3, K=82.6`).

---

### Fase 2: 92 → 93 (`GBO-SA v3` → `GBO-DLNS v1`) — Ketidakpastian *Bayesian Fisher* & Arsitektur Ringkas

#### 1. Penemuan *CLT Uncertainty Masking* (`GBO-SA v3`)
Meski error validasi agregat sangat kecil (`rel_val = 0.0005`), audit per-task menunjukkan error estimasi individu $\hat{L}_i$ masih berada di median `2–3%` (dan persentil-90 hingga `94%` pada task kecil di `P-R-T`). Menyetel $\sigma = 0$ membuat penjadwalan terlalu mepet tanpa margin sehingga memicu pelanggaran SLA pada durasi aktual.

Solusinya adalah memanfaatkan **aproksimasi Laplace / Fisher Information** langsung dari diagonal $J^T J$ yang sudah dihitung oleh Levenberg-Marquardt, menghasilkan ketidakpastian per-task $\sigma_i \in [0.015, 0.38]$ secara gratis. Ditambah *36-obs backtracking line search* dan *True-$O(1)$ incremental state*, `gbo_sa_solver.py` v3 mencapai lokal **95/100** dengan `K = 85.07`.

#### 2. Kelahiran `GBO-DLNS v1` (Ringkas, ~771 Baris)
Karena `gbo_sa_solver.py` telah membengkak menjadi 1.649 baris (~70 KB), dirancang algoritma baru di berkas terpisah ([gbo_dlns_solver.py](gbo_dlns_solver.py)) yang lebih dari 2× lebih pendek (~771 baris) namun tetap mempertahankan kekuatan identifikasi *Gray-Box Bayesian*:
- Mengganti SA + VND yang kompleks dengan **Great Deluge / Record-to-Record Travel** (*scale-invariant*, tanpa tuning `T0/T1/exp`).
- Menambahkan **Atomic Ruin-and-Recreate LNS**: setiap ~260 langkah mencabut 3–6 task bermasalah (terlambat/bottleneck/mahal) secara serentak lalu menyisipkannya kembali secara *greedy*.
- Mempertahankan **Dual-Track True-Oracle Polish** dengan penggabungan *disjoint move*.

**Hasil:** `GBO-DLNS v1` menyamai lokal **95/100**, mengalahkan `GBO-SA v3` di 6 fixture asesmen tersulit, dan mendorong skor server naik ke **93/100** (`Q=94.8, S=98.9, E=90.3, K=81.4`).

---

### Fase 3: Regresi 93 → 92 (`GBO-DLNS v2` Awal) — Pelajaran Penting dari Eksperimen

Untuk mengejar sisa 7 poin, diuji beberapa ide baru pada `GBO-DLNS v2` awal: *Empirical Bayes Power-Law Prior* (karena ditemukan korelasi antara $\log L_{\text{est}}$ dan bias rasio), *Focused Pair-VM Contrast Probes*, dan konstruktor *Best-Fit-Slack*. Namun saat diunggah ke server, skor justru **turun dari 93 → 92/100** (`Q=93.9, S=99.8, E=89.4, K=80.9`).

Investigasi multi-seed mengungkap empat pelajaran krusial:
1. ***False-positive* `used_beta=True`** pada instance *clean-MIPS* (`010`), yang menambah *overfitting* dan varians antar-seed.
2. **Bug *CPU timeout* Wave-3 (`rel_val = Infinity`)**: saat batas waktu `stop * 0.74` tercapai tepat sebelum `fit` selesai, model hasil identifikasi justru dibuang dan jatuh kembali ke prior `s0` ($\sigma = 0.25$).
3. **Ledakan nilai probe pada `use_pair`**: memaksa banyak task ke pasangan 2 VM menaikkan median fitness probe ke `20–30`, menghancurkan resolusi pembulatan 4 angka penting.
4. **Batas Fisik Pareto (`Q` vs `K`)**: pada instance `P-R-T`, `P-S-N`, dan `P-S-T`, mayoritas task memiliki deadline lebih ketat dari *lower bound* makespan (`lb_M`). Memaksa `K → 100` dengan bobot SLA ekstrem meruntuhkan `Q` ke `47–74`. Karena rasio bobot rubrik adalah `Q : K = 0.60 : 0.15` (4:1), strategi optimal harus menjaga `Q` setinggi mungkin dan hanya mengambil tambahan `K` pada selisih fitness sangat kecil.

---

### Fase 4: 92 → 94 (`GBO-DLNS v2` Rewrite, `#457`) — `hybrid_search`, `SUBTIER-REV`, dan `LPT-MCT`

Berbekal diagnosis tersebut, `gbo_dlns_solver.py` dirombak dengan empat peningkatan utama:
1. **`hybrid_search` (O(1) 3-Phase SA + Atomic LNS + Deterministic VND)**: menggabungkan eksplorasi cepat SA, lompatan multi-task LNS, dan pembersihan deterministik VND (*Moore-Hodgson sweep*, *late relocate/swap*, *bottleneck & cost polish*).
2. **Probe `SUBTIER-REV`**: eksperimen membandingkan `TIER-EDD` (menurunkan `y_med` 8–10× tetapi memicu *step-kink* deadline di `P-R-N`) melawan `SUBTIER-REV` (memilih sub-tier murah/mahal dengan *Reverse-EDD*). `SUBTIER-REV` menjaga `y_med` tetap rendah tanpa *kink*, menekan error estimasi $L$ persentil-50 menjadi `0.81%`.
3. **Inisialisasi `LPT-MCT` + *2-PE LPT-Aware Ordering***: ditemukan bahwa `EDD-MCT` menempatkan task raksasa (*elephant tasks*) di bagian akhir antrean `P-S-N` sehingga membuat *makespan* membengkak. Beralih ke `LPT-MCT` langsung melompatkan kualitas awal `P-S-N` sebesar +45 poin Q.
4. ***Tiered Regularization* (`T >= 1.30n`) & *O(1) Incremental Compliance Polish***: mencegah *overfitting* pada Wave-2 *tight tier* (`T/n ≈ 1.22`) sekaligus mempercepat *oracle polish*.

**Hasil:** Benchmark lokal 3-seed mencapai **95/100** (`Q=97.63, S=100.00, E=93.70, K=82.61`), dan submission server **`#457`** melonjak ke **94/100** (`Q=96.7, S=96.6, E=92.7, K=82.5`).

---

### Fase 5: Memantapkan 94 (`#495`) — Memperbaiki Konsistensi `S` (96.6 → 99.5)

Pada `#457`, terlihat anomali: di lokal `S = 100.0`, tetapi di server `S = 96.6`. Simulasi lingkungan *single-core* (`--cpus 1`) membongkar penyebabnya:
- **Pergeseran RNG akibat *CPU deadline***: Wave-0 berhenti berdasarkan waktu CPU; fluktuasi kecil durasi CPU di server membuat jumlah panggilan `rng` berbeda antar-run, sehingga menggeser urutan acak `run_probes` di seluruh gelombang berikutnya.
  - **Solusi**: mengisolasi generator acak pencarian (`r_search = random.Random(rng.randrange(1 << 30))`) agar `run_probes` 100% deterministik terhadap seed.
- **Woodbury Matrix Identity**: saat sistem *underdetermined* ($T < \text{dim}$), pemecahan sistem linear $J^T J$ diubah dari $O(n^3)$ menjadi $O(T^3)$ (~10× lebih cepat), sehingga jauh lebih aman terhadap batas CPU *single-core*.
- **Prior `FLAT48`**: mengganti prior *power-law* 24 observasi yang sesekali *misfire* di `P-R-T` (menjatuhkan `cp10_Q` ke `49.9`) menjadi prior datar 48 observasi (`min cp10_Q` naik ke `65.1`).
- **Surrogate-Screened True-Oracle Polish** & perbaikan Track-2 `sla_focus`.

**Hasil:** Benchmark lokal 5-seed (30 run) menembus **96/100** (`Q=98.01, S=100.00, E=94.44, K=84.09`). Di server (**`#495`**), skor bertahan di **94/100** dengan **`S` melesat dari 96.6 → 99.5** dan `E` naik ke `93.3`. Namun rincian *hidden instance* memperlihatkan satu biang keladi yang menahan skor total:

> **Outlier `#495`**: 8 dari 9 *hidden instance* sudah berada di `Q = 97.2 – 99.4`, tetapi **`H-G3` jatuh di `Q = 87.8` (`fitness = 1.1372`)**.

---

### Fase 6: 94 → 95 (`GBO-DLNS v3`, `#496`) — Membongkar Outlier `H-G3` & Eksitasi 64 VM

Untuk mereproduksi `H-G3`, disusun suite uji *hidden* 14 skenario (`diag_hidden.py`, mencakup `n = 300..1000`, `m = 12..64`, *noisy MIPS* ±18–20%, *heavy-tail* `0.12×–7.88×`, dan *cost/deadline cap*). Hasil uji langsung menelanjangi akar masalahnya:

1. **Konsentrasi probe pada 4 dari 64 VM**: `SUBTIER-REV` mengirim 80% probe hanya ke 4 VM tetap (`[0, 1, 2, 58]`), sehingga **60 VM kelas `MEDIUM`/`LARGE` hampir tidak pernah tereksitasi**. Pada instance GoCJ berskala besar dengan *noisy MIPS*, error estimasi MIPS persentil-90 mencapai `21.9%` dan error panjang task median `35.8%`, menghasilkan gap fitness hingga `+12.68%`!
2. **Bug *modulo aliasing***: saat rotasi probe pertama kali dicoba (`t // 2` digabung `t % 3 == 1`), pada jumlah VM genap (`m = 40` atau `64`) rotasi hanya mengenai VM bernomor ganjil.
3. **Bug crash `ValueError` di `oracle_polish`**: pada `r4-assessment-002`, seluruh bobot pemilihan VM sempat menjadi nol sehingga solver crash di FE `348/1500`.

**Terobosan di `GBO-DLNS v3`:**
- **Adaptive Rotating-Subtier + Mid-Contrast Probes**: memisahkan penghitung rotasi `ext_idx` (2/3 *rotating extreme-contrast*) dan `mid_idx` (1/3 *mid-contrast*) sehingga **seluruh 64 VM tereksitasi merata**; setelah *clean-MIPS* terkonfirmasi, porsi *extreme-contrast* otomatis naik ke 85%.
- **Vectorized Segment-Cumsum `_eval_grad`**, batas deviasi MIPS lebih lebar `[log(0.55), log(1.85)]`, skrining *noisy-MIPS* lebih tajam, `ValueError` guard, *size-matched swap*, *pre-cp10 mini polish* untuk *Normal tier*, serta **3-Stage Compliance Ladder** (`5.5 → 2.6 → 1.6`).

**Hasil:**
- Pada 14 skenario *hidden*: gap `H-G-600-T-NS35` anjlok dari `+12.68% → +0.39%`, `H-G-1000-T-NS25` dari `+7.87% → +0.73%`, `r4-assessment-011` dari `+13.37% → +1.27%`, dan `r4-assessment-002` tidak lagi crash (`+0.29%`).
- Benchmark lokal 5-seed: **96/100** (`Q=98.51, S=100.00, E=94.10, K=82.71`).
- **Hasil Server Graded (`#496`)**: berhasil menembus **95/100 · A**!
  - `Quality (Q) = 98.1` | `Consistency (S) = 93.4` | `Efficiency (E) = 94.0` | `Compliance (K) = 82.4`
  - Rincian *hidden*: `H-G3` melonjak dari `87.8 → 93.1` (`1.1372 → 1.1164`), `H-R3 = 100.0`, `H-S2 = 99.2`, `H-R1 = 99.1`, `H-R2 = 98.8`, `H-G1 = 98.6`, `H-S3 = 98.3`, `H-G2 = 98.2`, `H-S1 = 98.0`.

---

### Fase 7 (Pasca-95): `GBO-DLNS v4` di Workspace — Menutup *Phantom VM Trap*

Meskipun `#496` sukses meraih skor **95/100** dengan `Q = 98.1` dan `E = 94.0`, skor `S` sempat turun ke `93.4`. Diagnosis 3-seed pada *noisy-MIPS* berskala besar menemukan dua penyebab:
1. ***Zero-Gradient Phantom VM Trap*** (`r4-assessment-011`): satu VM menerima langkah Newton `±1.2` hingga menyentuh batas bawah `vlo = log(0.55)` (seolah 111% lebih cepat dari aslinya). Karena dianggap sangat cepat, VM itu tidak pernah menjadi *bottleneck* di probe sehingga gradien LM-nya menjadi **nol** dan terjebak permanen; `hybrid_search` lalu menumpuk banyak task ke VM "hantu" tersebut dan merusak fitness 1 seed hingga `+19.7%` (`CV = 5.05%`).
2. **Pemotongan Wave-2 pada `n = 1000` Normal *noisy-MIPS***: jumlah observasi Wave-2 (`2.30*(n+m)`) terlalu padat sehingga CPU habis sebelum estimasi $\beta$ benar-benar konvergen (`CV = 2.40%`).

**Penyempurnaan yang sudah diterapkan pada [gbo_dlns_solver.py](gbo_dlns_solver.py) (`gbo_dlns_v4`, 1.292 baris):**
- **Clamping langkah Newton `v`** ke `[-0.35, 0.35]` per iterasi LM dengan batas aman `[log(0.65), log(1.55)]`.
- ***Thresholded Fisher Shrinkage***: hanya menarik estimasi $v_j$ menuju 0 pada VM ber-Hessian lemah (`diag_v < 0.02 * median(diag_v)`), mencegah bias pada VM yang teridentifikasi baik.
- **Vectorized 2-PE Backward** (3.5× lebih cepat) + *convergence safety net* untuk *noisy-MIPS* agar Wave-2 selalu tuntas.
- **Annealed $O(1)$ $L_2$ Makespan Plateau Breaker** ($\varepsilon \sum_j C_j^2$ pada SA Fase 1) + *Calibrated Fisher Compliance Ladder* (`6.5 → 3.2 → 1.8`).

**Verifikasi Lokal `gbo_dlns_v4`:**
- **Public 5-seed (30 run)**: **96/100 (A)** — `Q = 98.59`, `S = 100.00`, `E = 94.48`, `K = 82.15`.
- **Konsistensi *Noisy-MIPS* (3-seed)**:
  - `H-G-1000-N-NS25`: `CV` turun dari `2.40% → 0.16%` (gap `+15..22% → +1.4..1.8%`).
  - `r4-assessment-011`: `CV` turun dari `5.05% → 1.13%`.

---

## Pelajaran Utama & Batas Teoretis

1. **Identifikasi Sistem (*Gray-Box*) adalah Pengungkit Terbesar**: beralih dari optimasi *black-box*/nominal ke rekonstruksi analitik $(L, \text{MIPS})$ melompatkan performa dari ~75 ke rentang 92–95.
2. **Desain Probe Menentukan Akurasi di Bawah Pembulatan 4 Digit**: probe yang terlalu ekstrem memicu penalti atau *makespan* raksasa yang menghapus sinyal gradien; sebaliknya, probe yang terlalu sempit (hanya beberapa VM tetap) membuat VM lain buta pada *noisy-MIPS*. Rotasi *mid-contrast* + *extreme-contrast* memecahkan kedua masalah sekaligus.
3. **Stabilitas *Single-Core* Membutuhkan Disiplin RNG & Kompleksitas**: isolasi `rng`, identitas Woodbury ($O(T^3)$), dan pembatasan langkah Newton (`v` clamp) adalah pembeda antara `S = 93–96` dan `S ≈ 100`.
4. **Batas Teoretis (*True-Oracle Pareto Ceiling*)**: pengujian dengan oracle sejati (mengetahui $L_{\text{true}}$ dan $\text{MIPS}_{\text{true}}$ secara eksak) pada 6 instance publik menunjukkan puncak `Q ≈ 99.17` dan `K ≈ 85.00` (batas atas nilai sekitar **96.6/100**), karena jangkar fitness optimal (`A3`) dan kepatuhan SLA optimal (`Rbest`) secara fisik saling bertentangan pada instance dengan deadline ketat.

---

## Berkas Terkait & Cara Menjalankan

- [gbo_dlns_solver.py](gbo_dlns_solver.py) — Solver utama terbaru (`GBO-DLNS v4`, penerus langsung dari `#496` skor 95).
- [gbo_sa_solver.py](gbo_sa_solver.py) — Solver generasi pertama–ketiga (`GBO-SA v1–v3`, skor server 87 → 92).
- [README_GBO_SA.md](README_GBO_SA.md) — Dokumentasi teknis khusus `GBO-SA v2`.
- [solver.py](solver.py) — Baseline QSNS Round 4 (tetap utuh sesuai manifest handoff).

Contoh menjalankan pengujian lokal pada satu instance publik:

```bash
PYTHONDONTWRITEBYTECODE=1 .venv/bin/python soka-kit/judge.py run gbo_dlns_solver.py \
  --sdk soka-kit/soka_sdk.py --instance soka-kit/instances/P-G-T.json --seed 109001
```
