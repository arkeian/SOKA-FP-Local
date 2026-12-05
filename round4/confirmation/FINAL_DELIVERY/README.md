# Konfirmasi independen QSNS + Late Acceptance

**Gerbang konfirmasi: tidak lulus. Source utama: QSNS asli; kontrol source: Engine F.**

Pilot L: 3,061% [0,252; 6,460] pada 12 workload × satu seed. Konfirmasi memakai 12 workload baru × dua seed, dengan QSNS asli A dan engine F sebagai kontrol. History 50 dan seluruh kode peserta tetap sama.

| Kontras validasi | Basis | Pengurangan [interval 95%] | Menang/seri/kalah |
|---|---|---|---|
| L / QSNS asli | 12 | -0,978% [-4,243; 1,461] | 6/0/6 |
| L / Engine F | 12 | -0,978% [-4,243; 1,461] | 6/0/6 |

Gate dipatok sebelum outcome: untuk L/A dan L/F, pengurangan geometrik ≥1%, batas bawah bootstrap workload >0, mayoritas menang, dan nol kegagalan. Keputusan dicatat sebelum run public pertama. Public tidak mengubah pilihan atau parameter. Interval yang ditampilkan bersifat deskriptif.

## Public lengkap

L versus A pada enam public: **1,178% [-0,264; 2,814]**, 3 menang / 0 seri / 3 kalah. Skor rubrik lokal source utama **72/100**; BKS **0/18 exact**, **0/18 rounded**.

| Metode | Q | S | E | K | Nilai |
|---|---|---|---|---|---|
| QSNS asli | 72,37 | 82,30 | 62,89 | 73,00 | 72 |
| QSNS + Late Acceptance | 77,10 | 94,47 | 67,15 | 65,11 | 76 |

| Public source utama | BKS | Median | Best | Worst | Gap median | Hit exact/rounded |
|---|---|---|---|---|---|---|
| P-G-N | 1,095188 | 1,228470 | 1,186499 | 1,231432 | 12,17% | 0/0 |
| P-G-T | 1,069306 | 1,166362 | 1,151472 | 1,175432 | 9,08% | 0/0 |
| P-R-N | 0,880841 | 0,951493 | 0,945148 | 1,002451 | 8,02% | 0/0 |
| P-R-T | 1,402830 | 1,537446 | 1,537295 | 1,562305 | 9,60% | 0/0 |
| P-S-N | 1,431143 | 1,516423 | 1,511359 | 1,524497 | 5,96% | 0/0 |
| P-S-T | 1,429490 | 1,525025 | 1,496150 | 1,545452 | 6,68% | 0/0 |

Public menggunakan anchor penyelenggara yang sama dan sudah pernah dikonsumsi pada putaran sebelumnya. Nilai di atas dihitung dari tiga seed per instance dengan fungsi scoring kit asli.

## Biaya komputasi dan kualitas awal

| Panel | Metode | Run | FE% | CPU anak s | Wall s | Peak RSS KiB |
|---|---|---|---|---|---|---|
| validation | QSNS asli | 24 | 84,7 | 5,52 | 32,97 | 37508 |
| validation | Engine F | 24 | 85,1 | 5,03 | 32,66 | 38336 |
| validation | QSNS + Late Acceptance | 24 | 85,1 | 5,10 | 32,64 | 38688 |
| public | QSNS asli | 18 | 82,5 | 4,50 | 28,86 | 40704 |
| public | QSNS + Late Acceptance | 18 | 83,0 | 4,26 | 28,84 | 40712 |

| Checkpoint FE | L/A pengurangan | Keduanya mencapai checkpoint |
|---|---|---|
| 10% | -4,716% [-11,959; 0,168] | 24/24 |
| 25% | -2,019% [-6,029; 0,586] | 24/24 |
| 50% | -1,157% [-4,401; 1,219] | 20/24 |

Checkpoint yang belum tercapai memakai padding terminasi resmi. CPU anak dipisahkan dari wall; evaluator, komunikasi, dan observer juga memakai wall time.

## Sensitivitas dan kasus rugi

| Keluarga error | Basis | L/A pengurangan | M/S/K |
|---|---|---|---|
| negative | 3 | 2,090% [-2,636; 5,044] | 2/0/1 |
| over_short | 3 | -0,197% [-0,883; 1,066] | 1/0/2 |
| positive | 3 | -6,318% [-16,696; 0,998] | 1/0/2 |
| under | 3 | 0,318% [-2,057; 2,276] | 2/0/1 |

Tiga basis per keluarga; stratifikasi deskriptif karena VM, distribusi dan constraint ikut bervariasi.

| Basis validasi | L/A pengurangan | Pasangan seed |
|---|---|---|
| r4-confirmation-validation-011 | -16,696% | 2 |
| r4-confirmation-validation-000 | -4,020% | 2 |
| r4-confirmation-validation-003 | -2,636% | 2 |

## Bukti dan reproduksi

Konfirmasi menyelesaikan **108 run**, sehingga total Round 4 menjadi **516 run**. Audit sumber/data, limit asli, RAM, first paid rounded archive, power dan Oracle fast/detail lulus. Sembilan sampel CloudSim tambahan lulus; total lintas tahap 24. Dua belas tes kontrak dan enam CLI asli dari tahap sebelumnya tetap berlaku karena seluruh source peserta identik.

Data memakai master 2026120424: size×error seimbang, kedua tier, n=300/600/1.000, m hingga64; dua Weibull dan dua blok SDSC dengan indeks custom berbeda dari riwayat yang dapat direkonstruksi. Raw pool SDSC telah dikonsumsi sebelumnya. Source/data/gate/case fisik dibekukan sebelum outcome konfirmasi.

Sumber dan hash: `experiments/source-freeze.json`; rencana: `validation-plan.json`, `public-plan.json`; raw: `results/*.jsonl`; keputusan: `experiments/release-decision.json`; audit: `results/completion-audit.json`. L menerima langkah current lebih buruk/seri, sementara archive menyimpan first strict rounded best. Parameter tidak diubah dari pilot.

Dari root proyek, setelah membuka arsip:

```bash
python3 -m zipfile -e evidence/study-records.zip .study-archive
python3 -m zipfile -e evidence/round4-study.zip .
python3 -m zipfile -e evidence/round4-confirmation.zip .
```

Deklarasi AI: Codex membantu implementasi, eksperimen, analisis, verifikasi dan dokumentasi.
