# SOKA Round 4 — hasil dan handoff

**Berkas utama: [solver.py](FINAL_DELIVERY/solver.py), A · QSNS asli.** Kontrol: [control.py](FINAL_DELIVERY/control.py), F · engine.

SHA-256 utama: `8bc70821c3e4c2cae5c7aaade772e64e855c4c1b3d9148edb5fca46564087133`.

Assessment terhadap kontrol: **-0,002% [-0,009; 0,002]**, 1 menang / 10 seri / 1 kalah pada 12 basis. Public: -0,002% [-0,007; 0,000]. Nilai rubrik lokal enam public: **72/100**. BKS hit **0/18 exact, 0/18 rounded**.

Angka positif berarti pengurangan fitness. Interval 95% adalah bootstrap workload deskriptif. Pilihan berkas berasal dari seleksi baru; assessment/public mempertahankan keputusan tersebut.

## Perbandingan utama

| Panel | Metode / parent | Basis | Pengurangan [interval] | M/S/K |
|---|---|---|---|---|
| training | F · engine / A · QSNS asli | 12 | 0,004% [0,000; 0,013] | 1/11/0 |
| training | B · 2-Opt/Or-Opt / F · engine | 12 | 3,602% [-0,392; 9,924] | 8/0/4 |
| training | C · ejection chain / F · engine | 12 | 4,873% [0,266; 13,278] | 11/1/0 |
| training | D · robust screening / F · engine | 12 | 5,165% [-0,784; 15,271] | 6/0/6 |
| training | E · chain + robust / F · engine | 12 | 4,680% [-1,772; 15,037] | 5/0/7 |
| training | E · chain + robust / C · ejection chain | 12 | -0,203% [-2,144; 2,010] | 4/0/8 |
| training | E · chain + robust / D · robust screening | 12 | -0,511% [-1,783; 0,451] | 4/0/8 |
| training | G · critical-task / F · engine | 12 | -7,900% [-25,988; 0,671] | 7/0/5 |
| training | X · compound exchange / F · engine | 12 | 6,271% [0,440; 16,294] | 9/0/3 |
| selection | F · engine / A · QSNS asli | 12 | 0,000% [0,000; 0,000] | 0/12/0 |
| selection | B · 2-Opt/Or-Opt / F · engine | 12 | 0,241% [-2,643; 3,408] | 6/0/6 |
| selection | C · ejection chain / F · engine | 12 | 1,237% [-0,550; 3,581] | 5/1/6 |
| selection | D · robust screening / F · engine | 12 | -1,333% [-3,209; 0,740] | 2/0/10 |
| selection | E · chain + robust / F · engine | 12 | -0,702% [-1,920; 0,646] | 3/0/9 |
| selection | E · chain + robust / C · ejection chain | 12 | -1,963% [-3,855; -0,449] | 2/0/10 |
| selection | E · chain + robust / D · robust screening | 12 | 0,623% [-0,200; 1,496] | 8/2/2 |
| selection | X · compound exchange / F · engine | 12 | 0,546% [-1,313; 2,631] | 7/0/5 |
| assessment | F · engine / A · QSNS asli | 12 | 0,002% [-0,002; 0,009] | 1/10/1 |
| assessment | B · 2-Opt/Or-Opt / F · engine | 12 | -1,885% [-3,529; -0,519] | 3/0/9 |
| assessment | C · ejection chain / F · engine | 12 | 0,619% [-0,026; 1,327] | 8/2/2 |
| assessment | D · robust screening / F · engine | 12 | 0,504% [-1,104; 2,437] | 4/0/8 |
| assessment | E · chain + robust / F · engine | 12 | 1,016% [-1,015; 3,535] | 4/0/8 |
| assessment | E · chain + robust / C · ejection chain | 12 | 0,400% [-1,533; 3,080] | 3/0/9 |
| assessment | E · chain + robust / D · robust screening | 12 | 0,514% [-0,099; 1,262] | 6/2/4 |

F memisahkan efek engine. F/C/D/E membentuk ablation 2×2; B, G dan X mengubah proposal secara terpisah. G/X mengikuti gate training yang tersimpan di `experiments/training-advance.json`.

## Interaksi chain dan robust

| Panel | Basis | Interaksi | Interval 95% |
|---|---|---|---|
| training | 12 | -5,660% | [-16,324; -0,154] |
| selection | 12 | -0,622% | [-3,605; 1,682] |
| assessment | 12 | -0,105% | [-1,049; 1,065] |

Interaksi dihitung dari log(E)+log(F)−log(C)−log(D); persentase positif menunjukkan hasil lebih baik dari efek komponen yang dikalikan. Ini estimasi eksploratif, bukan bukti umum hybrid synergy.

## Controller tambahan setelah seleksi core

| Pembanding Late Acceptance | Basis baru | Pengurangan [interval] | M/S/K |
|---|---|---|---|
| A · QSNS asli | 12 | 3,061% [0,252; 6,460] | 7/0/5 |
| F · engine | 12 | 3,061% [0,252; 6,460] | 7/0/5 |

Karena seluruh kandidat gagal gerbang seleksi, prioritas ketujuh diuji pada 12 workload baru × satu seed, tiga metode (36 run). L memakai history 50 batch dengan penerimaan memburuk/seri pada current; archive tetap strict best paid. F mengontrol engine, A mengontrol QSNS asli. Parameter dan data dibekukan sebelum run L. Ini diagnostik terpisah; pilihan utama tetap hasil seleksi core.

| Penerimaan current L | Membaik | Memburuk | Seri |
|---|---|---|---|
| Semua 12 run | 2845 | 817 | 11102 |

Source siap diuji: [candidate_solver.py](FINAL_DELIVERY/candidate_solver.py), identik dengan `round4/solvers/r4_l.py`. Rencana dan freeze terpisah: `round4/experiments/controller-*.json`.

Rancangan konfirmasi: 12 workload baru × dua seed × A/F/L (72 run), ditambah enam public × tiga seed × A/L (36 run). Source dan history 50 tetap; pengujian ini memeriksa apakah gain pilot bertahan pada data independen.

## Public dan BKS

| Public | Seed | BKS | Median | Best | Worst | Gap median | Reduksi perlu | Hit exact/rounded |
|---|---|---|---|---|---|---|---|---|
| P-G-N | 3 | 1,095188 | 1,182480 | 1,171405 | 1,240337 | 7,97% | 7,38% | 0/0 |
| P-G-T | 3 | 1,069306 | 1,176423 | 1,164165 | 1,203398 | 10,02% | 9,11% | 0/0 |
| P-R-N | 3 | 0,880841 | 0,956520 | 0,950613 | 0,967744 | 8,59% | 7,91% | 0/0 |
| P-R-T | 3 | 1,402830 | 1,558418 | 1,531057 | 1,569437 | 11,09% | 9,98% | 0/0 |
| P-S-N | 3 | 1,431143 | 1,510496 | 1,510472 | 1,525441 | 5,54% | 5,25% | 0/0 |
| P-S-T | 3 | 1,429490 | 1,533330 | 1,519241 | 1,576276 | 7,26% | 6,77% | 0/0 |

Gap=(median−BKS)/BKS; reduksi perlu=(median−BKS)/median. Fitness exact berasal dari schedule final; rounded hit memakai paid feedback empat angka penting.

| Metode | Q | S | E | K | Nilai |
|---|---|---|---|---|---|
| A · QSNS asli | 71,97 | 82,36 | 62,23 | 72,55 | 72 |
| F · engine | 71,98 | 82,39 | 62,23 | 72,55 | 72 |

## FE, CPU dan kualitas awal

| Panel | Metode | Run | FE% mean | CPU anak s | Wall s | Peak RSS KiB | Gagal |
|---|---|---|---|---|---|---|---|
| selection | A · QSNS asli | 12 | 83,9 | 5,07 | 32,37 | 36776 | 0 |
| selection | B · 2-Opt/Or-Opt | 12 | 84,2 | 4,65 | 32,15 | 36912 | 0 |
| selection | C · ejection chain | 12 | 84,1 | 4,71 | 32,13 | 37204 | 0 |
| selection | D · robust screening | 12 | 83,4 | 6,10 | 32,98 | 50432 | 0 |
| selection | E · chain + robust | 12 | 83,3 | 6,25 | 32,93 | 50800 | 0 |
| selection | F · engine | 12 | 84,3 | 4,61 | 32,05 | 36804 | 0 |
| selection | X · compound exchange | 12 | 84,3 | 4,50 | 32,09 | 36776 | 0 |
| assessment | A · QSNS asli | 24 | 83,7 | 5,15 | 32,13 | 43456 | 0 |
| assessment | B · 2-Opt/Or-Opt | 24 | 84,1 | 4,66 | 31,88 | 43456 | 0 |
| assessment | C · ejection chain | 24 | 84,0 | 4,77 | 31,93 | 43456 | 0 |
| assessment | D · robust screening | 24 | 83,2 | 6,06 | 32,68 | 52188 | 0 |
| assessment | E · chain + robust | 24 | 83,1 | 6,16 | 32,62 | 52032 | 0 |
| assessment | F · engine | 24 | 84,0 | 4,69 | 31,89 | 43464 | 0 |
| public | A · QSNS asli | 18 | 82,6 | 4,57 | 28,86 | 45692 | 0 |
| public | F · engine | 18 | 83,0 | 4,24 | 28,78 | 45692 | 0 |
| controller | A · QSNS asli | 12 | 83,9 | 5,31 | 31,96 | 37624 | 0 |
| controller | F · engine | 12 | 84,2 | 4,88 | 31,71 | 38392 | 0 |
| controller | L · Late Acceptance | 12 | 84,3 | 4,94 | 31,71 | 38668 | 0 |

| Checkpoint FE | Pengurangan versus kontrol | Kedua metode mencapai checkpoint |
|---|---|---|
| 10% | 0,000% [0,000; 0,000] | 24/24 |
| 25% | 0,000% [0,000; 0,000] | 24/24 |
| 50% | 0,000% [-0,001; 0,000] | 20/24 |

Checkpoint yang belum tercapai memakai padding terminasi resmi. CPU tabel adalah proses anak; evaluator parent, komunikasi dan observer harness juga memakai wall time.

## Engine dan aktivitas fitur

| n | State per repeat | CPU median asli s | CPU median fast s | Speedup nominal |
|---|---|---|---|---|
| 300 | 400 | 0,0290 | 0,0198 | 1,46× |
| 600 | 400 | 0,0331 | 0,0206 | 1,61× |
| 1000 | 400 | 0,0608 | 0,0396 | 1,53× |

Microbenchmark mengukur state/cache/hash pada urutan antrean yang sama, dengan paritas nominal exact. Dampak terhadap kualitas dan FE throughput dilihat pada baris F/A, bukan disimpulkan dari speedup ini saja.

| Metode | Proposal tambahan | Dibuat | Dibayar | Strict improvements |
|---|---|---|---|---|
| B · 2-Opt/Or-Opt | queue | 124424 | 22546 | 527 |
| C · ejection chain | chain | 42536 | 10663 | 66 |
| E · chain + robust | chain | 42680 | 10331 | 55 |

Aktivitas fitur dan detail tiap panel tersimpan pada `reports/diagnostics.json`. Bentuk kedua subtype exchange serta reversal/block-relocation diperiksa oleh tes terpisah.

| Metode | Kandidat dinilai robust | Batch beralih ke nominal saat guard |
|---|---|---|
| D · robust screening | 450853 | 0 |
| E · chain + robust | 453070 | 1 |

## Kasus terburuk tiap tambahan mekanisme

| Panel | Metode / F | Basis | Pengurangan | Pasangan seed |
|---|---|---|---|---|
| assessment | B · 2-Opt/Or-Opt | r4-assessment-008 | -7,668% | 2 |
| assessment | C · ejection chain | r4-assessment-001 | -1,470% | 2 |
| assessment | D · robust screening | r4-assessment-008 | -2,301% | 2 |
| assessment | E · chain + robust | r4-assessment-008 | -3,082% | 2 |
| training | G · critical-task | r4-training-001 | -148,309% | 1 |
| selection | X · compound exchange | r4-selection-007 | -5,889% | 1 |
| controller | L · Late Acceptance | r4-controller-010 | -3,197% | 1 |

Metrik makespan/cost/DI/SLA/penalty per schedule tersedia pada `reports/assessment-components.csv`; komponen BKS tidak tersedia. Panel kausal berbagi dua basis dengan actual jobs/VM/deadline/cap/normalizer tetap; public sudah pernah dipakai pada putaran sebelumnya.

## Diagnostik perubahan estimasi

| Keluarga error assessment | Basis | D/F: robust tanpa chain | E/C: robust dengan chain |
|---|---|---|---|
| negative | 3 | -1,436% [-2,301; -0,149] | -1,487% [-3,335; -0,149] |
| over_short | 3 | -1,156% [-1,636; -0,410] | -1,419% [-1,636; -1,097] |
| positive | 3 | 3,592% [1,143; 7,769] | 4,406% [-1,196; 12,435] |
| under | 3 | 0,935% [-1,504; 5,585] | -0,019% [-2,896; 3,609] |

Setiap keluarga berisi tiga basis dengan dua seed. Stratifikasi ini deskriptif; faktor VM, distribusi dan constraint juga bervariasi. Slope error tercapai dan rasio estimasi/aktual disimpan dalam diagnostics.

| Eksponen error | Basis | Pengurangan pasangan final [interval] | M/S/K |
|---|---|---|---|
| -0,35 | 2 | -0,083% [-0,167; 0,000] | 0/1/1 |
| 0,00 | 2 | -0,052% [-0,104; 0,000] | 0/1/1 |
| 0,35 | 2 | 0,000% [0,000; 0,000] | 0/2/0 |

Diagnostik ini menguji pasangan final, bukan seluruh komponen robust. Dua basis memberi pemeriksaan sensitivitas dengan cakupan terbatas; analisis D/F pada panel utama memakai semua keluarga error.

## Rancangan dan reproduksi

Training 12 basis × 1 seed menguji delapan metode; seleksi 12 basis × 1 seed memilih berkas; assessment 12 basis × 2 seed menguji core dan priority control terpilih. Public enam instance × 3 seed menguji pasangan final. Enam fixture kausal adalah tiga varian estimates pada dua basis, bukan enam workload independen. Semua limit resmi, optimizer serial, mains/performance dan first-environment-valid retention.

Cakupan selesai: **372 run utama + 36 run controller**. Detail attempt, kegagalan, hash, power dan pemeriksaan berada pada `results/completion-audit.json`. Tujuh tes kontrak prarun, dua tes bentuk move dan tiga tes controller lulus; empat CLI utama/kontrol, dua CLI kandidat, serta 15 sampel CloudSim diperiksa.

Dari root proyek:

```bash
PYTHONDONTWRITEBYTECODE=1 .venv/bin/python soka-kit/judge.py run round4/FINAL_DELIVERY/solver.py \
  --sdk soka-kit/soka_sdk.py --instance soka-kit/instances/P-G-T.json --seed 109001 --json
```

Untuk membuka studi lengkap dari paket GitHub:

```bash
python3 -m zipfile -e evidence/study-records.zip .study-archive
python3 -m zipfile -e evidence/round4-study.zip .
```

Sumber/config: `round4/experiments/source-freeze.json`. Data/seed: `round4/experiments/data-manifest.json` dan setiap `*-plan.json`. Raw schedule/trace/attempt: `round4/results/*.jsonl`. Penjelasan mekanisme dan sumber: [METHODS.md](METHODS.md). Rerun optimizer pada host lain dapat berbeda karena batas wall time.

Deklarasi AI: Codex membantu riset, implementasi, pengujian, eksperimen, analisis dan dokumentasi. Metode terpilih mengikuti kode dan sumber beku di atas.
